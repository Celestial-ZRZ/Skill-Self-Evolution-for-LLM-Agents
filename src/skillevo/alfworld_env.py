"""Single training trial adapter for the pinned ALFWorld text backend."""

import os
from pathlib import Path

import yaml
from alfworld.agents.environment import get_environment

from skillevo.contracts import TaskSpec
from skillevo.environment import Observation


class AlfworldEnvironment:
    def __init__(self, config_path: Path):
        self._config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        self._trial = Path(os.path.expandvars(self._config["dataset"]["data_path"])).resolve()
        pool = self._trial.parent.parent
        if pool.name != "train" or not self._trial.name.startswith("trial_"):
            raise ValueError("S4 requires a single official ALFWorld training trial")
        if self._config["env"]["type"] != "AlfredTWEnv" or self._config["general"]["training_method"] != "dqn":
            raise ValueError("Use the S3 text configuration without an expert wrapper")
        self._game_id = self._trial.relative_to(pool.parent.parent).as_posix()
        self._limit = self._config["rl"]["training"]["max_nb_steps_per_episode"]
        if type(self._limit) is not int or self._limit < 1:
            raise ValueError("The native episode limit must be a positive integer")
        self._env = None
        self._steps = 0
        self._state: Observation | None = None

    def task_spec(self, task_text: str, seed: int | None = 0) -> TaskSpec:
        return TaskSpec(
            task_id=f"alfworld:{self._game_id}",
            task_text=task_text,
            environment="alfworld-text",
            dataset_split="train",
            seed=seed,
            game_id=self._game_id,
            task_type=self._trial.parent.name.split("-", 1)[0],
        )

    def reset(self, task: TaskSpec) -> Observation:
        self.close()
        if task != self.task_spec(task.task_text, task.seed):
            raise ValueError("TaskSpec does not match the configured training trial")
        backend = get_environment("AlfredTWEnv")(self._config, train_eval="train")
        game = self._trial / "game.tw-pddl"
        if [Path(p).resolve() for p in backend.game_files] != [game]:
            raise ValueError("Prepare the configured training trial before running")
        self._env = backend.init_env(batch_size=1)
        try:
            if task.seed is not None:
                self._env.seed(task.seed)
            observations, infos = self._env.reset()
            if Path(infos["extra.gamefile"][0]).resolve() != game:
                raise ValueError("Unexpected ALFWorld game after reset")
            _, marker, goal = observations[0].rpartition("Your task is to:")
            if not marker or goal.strip() != task.task_text:
                raise ValueError("TaskSpec goal differs from the environment's initial observation")
            self._state = Observation(
                text=observations[0], admissible_actions=tuple(infos["admissible_commands"][0]),
                done=infos["won"][0], won=infos["won"][0],
            )
            return self._state
        except Exception:
            self.close()
            raise

    def step(self, action: str) -> Observation:
        if self._state is None or self._state.done:
            raise RuntimeError("Reset the trial before taking another action")
        if action not in self._state.admissible_actions:
            raise ValueError("Action is not admissible in the current observation")
        # A native error may occur after the backend advanced. Require reset on failure.
        self._state = None
        observations, scores, dones, infos = self._env.step([action])
        self._steps += 1
        self._state = Observation(
            text=observations[0], admissible_actions=tuple(infos["admissible_commands"][0]),
            done=dones[0], won=infos["won"][0], score=scores[0],
            truncated=dones[0] and not infos["won"][0] and self._steps >= self._limit,
        )
        return self._state

    def close(self) -> None:
        env, self._env = self._env, None
        self._state = None
        self._steps = 0
        if env is not None:
            env.close()
