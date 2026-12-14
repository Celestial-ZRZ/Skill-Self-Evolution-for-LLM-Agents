"""Replay frozen S7 decisions offline, optionally including local TextWorld trials."""

import json
import unittest
from pathlib import Path

from skillevo.agent import GUIDED_PROMPT_VERSION, AgentLoop, decision_messages
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.contracts import InjectedContext, RunTrace, TaskRun
from skillevo.environment import Observation
from skillevo.execution_guidance import execution_guidance
from skillevo.experiment_retry import evaluation_context
from skillevo.experiment_runtime import read_json, seeded_pool
from skillevo.llm import Completion
from skillevo.runlog import read_task_runs
from skillevo.skill_store import load_snapshot
from tests.s5_helpers import RecordingClient


_C2 = Path(__file__).resolve().parents[1] / "logs/s7-completion-paired-r1/C2"


class PrefixClient:
    """Replay a fixed prefix, then take the live suggestion without supplying a destination."""

    description = RecordingClient.description

    def __init__(self, prefix):
        self.actions = iter(step.action for step in prefix)

    def complete(self, messages):
        action = next(self.actions, None)
        if action is None:
            action = json.loads(messages[1].content)["execution_guidance"]["suggested_action"]
        return Completion(content=json.dumps({"action": action}), model_id="mock", finish_reason="stop")


class ExecutionGuidanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = load_snapshot(_C2 / "snapshot")
        cls.contract = read_json(_C2 / "evaluation.json")
        cls.pencil = next(read_task_runs(_C2 / "99cdd993-3656-44da-9e88-8a0e7f038492"))
        cls.alarmclock = next(read_task_runs(_C2 / "a31832a3-ffcb-4568-a068-eaa005b259db"))
        cls.wrong_object = next(read_task_runs(_C2 / "5f193806-ab9e-4677-8dd8-a45fb825ac06"))
        cls.cleaning = next(read_task_runs(_C2 / "f49e209e-2b76-4cf1-be9f-e1ffd5afd438"))

    def context_for(self, run: TaskRun) -> InjectedContext:
        self.assertEqual(self.snapshot.snapshot_id, run.execution.skill_snapshot_id)
        context = evaluation_context(self.contract, self.snapshot, run.task)
        self.assertEqual(context.skill_ids, run.execution.injected_skill_ids)
        return context

    def before(self, run: TaskRun, index: int) -> tuple[RunTrace, Observation, InjectedContext]:
        step = run.steps[index]
        trace = RunTrace.model_validate(run.model_dump(include=set(RunTrace.model_fields)))
        trace = trace.model_copy(update={"steps": trace.steps[:index]})
        state = Observation(
            text=step.observation_before, admissible_actions=step.admissible_actions, done=False, won=False,
        )
        return trace, state, self.context_for(run)

    def test_return_with_the_held_pencil_at_both_original_drop_points(self):
        for index in (14, 18):
            with self.subTest(index=index):
                self.assertEqual(self.pencil.steps[index].action, "move pencil 3 to desk 2")
                trace, state, context = self.before(self.pencil, index)
                hint = execution_guidance(trace, state, context)
                self.assertEqual(hint["suggested_action"], "go to desk 1")
                self.assertIn("pencil 3", hint["reason"])
                self.assertIn("move pencil 3 to desk 2", state.admissible_actions)

    def test_recommend_the_same_route_that_later_won_the_alarmclock_task(self):
        terminal = self.alarmclock.steps[13]
        self.assertTrue(terminal.won)
        self.assertEqual(terminal.action, "go to desk 1")
        for index in (7, 10, 13):
            with self.subTest(index=index):
                hint = execution_guidance(*self.before(self.alarmclock, index))
                self.assertEqual(hint["suggested_action"], terminal.action)
                self.assertIn("alarmclock 1", hint["reason"])

    def test_pickup_uses_the_exact_object_available_in_the_legal_list(self):
        hint = execution_guidance(*self.before(self.pencil, 13))
        self.assertEqual(hint["suggested_action"], "take pencil 3 from desk 2")
        trace, state, context = self.before(self.wrong_object, 4)
        self.assertIn("take pen 2 from desk 1", state.admissible_actions)
        hint = execution_guidance(trace, state, context)
        self.assertNotIn("suggested_action", hint)
        self.assertIn("requires pencil", hint["reason"])

    def test_repetition_needs_the_same_feedback_and_an_unvisited_alternative(self):
        trace, state, context = self.before(self.pencil, 6)
        hint = execution_guidance(trace, state, context)
        self.assertIn("repeated the same observation", hint["reason"])
        self.assertNotIn("suggested_action", hint)
        one_exit = state.model_copy(update={"admissible_actions": ("examine desk 1", "go to desk 2")})
        self.assertEqual(execution_guidance(trace, one_exit, context)["suggested_action"], "go to desk 2")
        no_exit = one_exit.model_copy(update={"admissible_actions": ("examine desk 1",)})
        self.assertEqual(execution_guidance(trace, no_exit, context), {})
        changed_view = one_exit.model_copy(update={"text": "The observation has changed."})
        self.assertEqual(execution_guidance(trace, changed_view, context), {})

    def test_alternating_checks_are_only_compared_without_intervening_progress(self):
        trace, state, context = self.before(self.pencil, 6)
        earlier = trace.steps[-1]
        look = trace.steps[3]
        self.assertEqual(look.action, "look")
        alternate = trace.model_copy(update={"steps": (*trace.steps[:-1], look, earlier)})
        self.assertIn("repeated", execution_guidance(alternate, state, context)["reason"])
        changed = trace.model_copy(update={"steps": (*trace.steps[:-1], trace.steps[1], earlier)})
        self.assertEqual(execution_guidance(changed, state, context), {})

    def test_destination_comes_from_the_observed_lamp_location(self):
        trace, state, context = self.before(self.pencil, 14)
        arrival = trace.steps[0].model_copy(update={
            "action": "go to sidetable 7", "observation_after": "You arrive at sidetable 7.",
        })
        moved = trace.model_copy(update={"steps": (arrival, *trace.steps[1:])})
        actions = (*state.admissible_actions, "go to sidetable 7")
        hint = execution_guidance(moved, state.model_copy(update={"admissible_actions": actions}), context)
        self.assertEqual(hint["suggested_action"], "go to sidetable 7")

    def test_do_not_continue_as_if_still_holding_an_object_after_placing_it(self):
        trace, state, context = self.before(self.pencil, 15)
        self.assertIn("go to desk 1", state.admissible_actions)
        hint = execution_guidance(trace, state, context)
        self.assertNotEqual(hint.get("suggested_action"), "go to desk 1")

    def test_does_not_recommend_a_route_missing_from_current_legal_actions(self):
        trace, state, context = self.before(self.pencil, 14)
        allowed = tuple(action for action in state.admissible_actions if action != "go to desk 1")
        self.assertEqual(execution_guidance(trace, state.model_copy(update={"admissible_actions": allowed}), context), {})

    def test_unconfirmed_or_later_switched_off_lamp_cannot_support_a_return(self):
        trace, state, context = self.before(self.pencil, 14)
        unconfirmed = trace.steps[1].model_copy(update={"observation_after": "Nothing happens."})
        uncertain = trace.model_copy(update={"steps": (trace.steps[0], unconfirmed, *trace.steps[2:])})
        self.assertEqual(execution_guidance(uncertain, state, context), {})
        later = trace.steps[4]
        self.assertIn("use desklamp 1", later.admissible_actions)
        turned_off = later.model_copy(update={
            "action": "use desklamp 1", "observation_after": "You turn off the desklamp 1.",
        })
        dark = trace.model_copy(update={"steps": (*trace.steps[:4], turned_off, *trace.steps[5:])})
        self.assertEqual(execution_guidance(dark, state, context), {})

    def test_unconfirmed_pickup_does_not_imply_a_held_target(self):
        trace, state, context = self.before(self.pencil, 14)
        failed_pickup = trace.steps[-1].model_copy(update={"observation_after": "Nothing happens."})
        trace = trace.model_copy(update={"steps": (*trace.steps[:-1], failed_pickup)})
        state = state.model_copy(update={"text": failed_pickup.observation_after})
        self.assertNotIn("suggested_action", execution_guidance(trace, state, context))

    def test_remains_silent_without_a_matching_skill_or_current_environment(self):
        trace, state, context = self.before(self.pencil, 14)
        unrelated = context.model_copy(update={"matched_task_types": ("pick_and_place_simple",)})
        for alternative in (None, unrelated):
            self.assertEqual(execution_guidance(trace, state, alternative), {})
        unrelated_task = trace.task.model_copy(update={"environment": "other"})
        self.assertEqual(execution_guidance(trace.model_copy(update={"task": unrelated_task}), state, context), {})
        terminal = state.model_copy(update={"done": True, "won": True})
        self.assertEqual(execution_guidance(trace, terminal, context), {})

    def test_cleaning_is_unchanged_even_when_the_record_picks_the_wrong_object(self):
        self.assertEqual(self.cleaning.task.task_text, "put a clean mug in coffeemachine.")
        self.assertEqual(self.cleaning.steps[10].action, "take cup 1 from cabinet 6")
        for index in (10, 13):
            self.assertEqual(execution_guidance(*self.before(self.cleaning, index)), {})

    def test_prompt_is_opt_in_and_preserves_every_legal_alternative(self):
        for run, index in ((self.pencil, 14), (self.cleaning, 10)):
            trace, state, context = self.before(run, index)
            model = trace.model.model_copy(update={"prompt_version": GUIDED_PROMPT_VERSION})
            legacy = decision_messages(trace, state, context)
            guided = decision_messages(trace.model_copy(update={"model": model}), state, context)
            self.assertNotIn("execution_guidance", json.loads(legacy[1].content))
            if run is self.cleaning:
                self.assertEqual(legacy, guided)
            else:
                payload = json.loads(guided[1].content)
                self.assertEqual(payload["execution_guidance"]["suggested_action"], "go to desk 1")
                self.assertEqual(tuple(payload["admissible_actions"]), state.admissible_actions)
                self.assertEqual(payload["additional_context"], context.content)

    def test_real_environment_replay_with_and_without_following_hint(self):
        pool = seeded_pool(Path("data/s7/pool-test-completion-paired-20.json"), 7)
        cases = ((self.pencil, 20), (self.pencil, 14), (self.pencil, 18), (self.alarmclock, 7))
        for run, _ in cases:
            entry = pool.entry_for(run.task.task_id)
            if not all((entry.trial_dir / name).is_file() for name in ("game.tw-pddl", "traj_data.json")):
                self.skipTest("Local ALFWorld paired trial files are unavailable")
        for run, length in cases:
            with self.subTest(run=run.run_id, prefix=length):
                env = PooledAlfworldEnvironment(Path("configs/alfworld-pool.yaml"), pool)
                loop = AgentLoop(env, PrefixClient(run.steps[:length]), max_steps=20,
                                 action_prompt_version=GUIDED_PROMPT_VERSION)
                replay = loop.run_task(run.task, context=self.context_for(run))
                self.assertEqual(replay.model.prompt_version, GUIDED_PROMPT_VERSION)
                self.assertEqual(
                    [(s.action, s.observation_before, s.observation_after) for s in replay.steps[:length]],
                    [(s.action, s.observation_before, s.observation_after) for s in run.steps[:length]],
                )
                if length == 20:
                    self.assertEqual(replay.result.termination_reason, "step_limit")
                else:
                    self.assertEqual(len(replay.steps), length + 1)
                    self.assertEqual(replay.steps[-1].action, "go to desk 1")
                    self.assertTrue(replay.steps[-1].won)
                    self.assertTrue(replay.result.success)
