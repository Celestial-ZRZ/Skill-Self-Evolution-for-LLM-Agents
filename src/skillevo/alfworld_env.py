"""Single training trial adapter for the pinned ALFWorld text backend."""

import os
from pathlib import Path

import yaml
from alfworld.agents.environment import get_environment

from skillevo.contracts import DatasetSplit, TaskSpec
from skillevo.environment import Observation

# TaskSpec.split → (ALFWorld train_eval, config 中的 data 路径键)。
# validation 用分布内（valid_seen），test 用分布外（valid_unseen）以检验泛化。
_SPLIT_MAP: dict[str, tuple[str, str]] = {
    "train": ("train", "data_path"),
    "validation": ("eval_in_distribution", "eval_id_data_path"),
    "test": ("eval_out_of_distribution", "eval_ood_data_path"),
}


# 开源来源：ALFWorld（https://github.com/alfworld/alfworld）基于
# TextWorld（https://github.com/microsoft/TextWorld）提供文本环境与状态反馈。
# 本项目在此适配关卡选择、合法动作和任务结果，供自研 Agent Loop 调用。
class AlfworldEnvironment:
    def __init__(self, config_path: Path, *, trial: Path | str | None = None,
                 dataset_split: DatasetSplit = "train"):
        if dataset_split not in _SPLIT_MAP:
            raise ValueError(f"dataset_split 必须是 {sorted(_SPLIT_MAP)} 之一")
        self._config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        self._dataset_split = dataset_split
        self._train_eval, data_key = _SPLIT_MAP[dataset_split]
        if trial is not None:
            self._trial = Path(trial).resolve()
            self._config.setdefault("dataset", {})[data_key] = str(self._trial)
            if dataset_split != "train":
                self._config["dataset"].setdefault("num_eval_games", 1)
        else:
            self._trial = Path(os.path.expandvars(self._config["dataset"]["data_path"])).resolve()
        pool = self._trial.parent.parent
        if not self._trial.name.startswith("trial_"):
            raise ValueError("ALFWorld trial 目录必须以 trial_ 开头")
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
            dataset_split=self._dataset_split,
            seed=seed,
            game_id=self._game_id,
            task_type=self._trial.parent.name.split("-", 1)[0],
        )

    def _reset_backend(self, seed: int | None) -> tuple[str, Observation]:
        """创建该 trial 的 backend 并 reset；返回 (目标文本, 观察)。失败时关闭环境。"""
        self.close()
        backend = get_environment("AlfredTWEnv")(self._config, train_eval=self._train_eval)
        game = self._trial / "game.tw-pddl"
        if [Path(p).resolve() for p in backend.game_files] != [game]:
            raise ValueError("Prepare the configured training trial before running")
        self._env = backend.init_env(batch_size=1)
        try:
            if seed is not None:
                self._env.seed(seed)
            observations, infos = self._env.reset()
            if Path(infos["extra.gamefile"][0]).resolve() != game:
                raise ValueError("Unexpected ALFWorld game after reset")
            _, marker, goal = observations[0].rpartition("Your task is to:")
            if not marker or not goal.strip():
                raise ValueError("Initial observation does not contain a task goal")
            state = Observation(
                text=observations[0], admissible_actions=tuple(infos["admissible_commands"][0]),
                done=infos["won"][0], won=infos["won"][0],
            )
            return goal.strip(), state
        except Exception:
            self.close()
            raise

    def reset(self, task: TaskSpec) -> Observation:
        if task != self.task_spec(task.task_text, task.seed):
            raise ValueError("TaskSpec does not match the configured training trial")
        goal, state = self._reset_backend(task.seed)
        if goal != task.task_text:
            self.close()
            raise ValueError("TaskSpec goal differs from the environment's initial observation")
        self._state = state
        return state

    def probe_goal(self, seed: int | None = 0) -> str:
        """只探测该 trial 的目标文本（'Your task is to:' 之后的内容），不校验 TaskSpec。"""
        goal, _ = self._reset_backend(seed)
        self.close()
        return goal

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
