"""Advisory ALFWorld actions derived solely from observations within one run."""

# 创新点 6（见 reports/s8/技术创新报告.md 第 4.6 节）：可选的执行提示辅助。
# 仅依据同一次运行中已确认的观察与合法动作给出 ADVISORY 建议，不强制执行、不替代模型决策。

import re

from skillevo.contracts import InjectedContext, RunTrace
from skillevo.environment import Observation


_LIGHT_TASK = "look_at_obj_in_light"
_LIGHT_GOAL = re.compile(
    r"(?:examine|look at) (?:the )?([a-z]+) (?:with|under) (?:the )?((?:desk|floor)lamp)\.?",
)


def execution_guidance(
    trace: RunTrace, state: Observation, context: InjectedContext | None,
) -> dict[str, str]:
    """Suggest a listed action when the skill type and live evidence warrant it."""
    if (
        state.done or trace.task.environment != "alfworld-text" or trace.task.task_type != _LIGHT_TASK
        or context is None or not context.skill_ids or _LIGHT_TASK not in context.matched_task_types
    ):
        return {}
    goal = _LIGHT_GOAL.fullmatch(trace.task.task_text.strip().lower())
    if goal is None:
        return {}
    target, lamp_kind = goal.groups()

    location: str | None = None
    visited: set[str] = set()
    lit_lamps: dict[str, str] = {}
    held_targets: set[str] = set()
    for step in trace.steps:
        action = step.action or ""
        feedback = step.observation_after or ""
        if action.startswith("go to "):
            place = action.removeprefix("go to ")
            location = place if feedback.startswith(f"You arrive at {place}.") else None
            if location is not None:
                visited.add(location)
        elif action.startswith(f"use {lamp_kind} "):
            lamp = action.removeprefix("use ")
            if location is not None and feedback.startswith(f"You turn on the {lamp}."):
                lit_lamps[lamp] = location
            else:
                lit_lamps.pop(lamp, None)
        elif action.startswith(f"take {target} "):
            item, _, source = action.removeprefix("take ").partition(" from ")
            if feedback.startswith(f"You pick up the {item} from the {source}."):
                held_targets.add(item)
        elif action.startswith(f"move {target} "):
            item = action.removeprefix("move ").partition(" to ")[0]
            # A move can end possession. Require another verified pickup before advising transport.
            held_targets.discard(item)

    if held_targets:
        if len(held_targets) == 1 and len(lit_lamps) == 1:
            item = next(iter(held_targets))
            lamp, destination = next(iter(lit_lamps.items()))
            action = f"go to {destination}"
            if location is not None and location != destination and action in state.admissible_actions:
                return {
                    "suggested_action": action,
                    "reason": f"You are holding {item} and turned on {lamp} at {destination}. Carry it there first.",
                }
        return {}

    pickups = [action for action in state.admissible_actions if action.startswith("take ")]
    target_pickups = [action for action in pickups if action.startswith(f"take {target} ")]
    if target_pickups:
        result = {"reason": f"The task requires {target}; a matching pickup is currently available."}
        if len(target_pickups) == 1:
            result["suggested_action"] = target_pickups[0]
        return result

    if len(trace.steps) >= 2:
        latest = trace.steps[-1]
        repeated = False
        # Also catch alternating look/examine. Any intervening state-changing
        # action invalidates the comparison, even at the same location.
        for previous in reversed(trace.steps[-3:-1]):
            if previous.action != "look" and not (previous.action or "").startswith("examine "):
                break
            if previous.action == latest.action and previous.observation_after == state.text == latest.observation_after:
                repeated = True
                break
        if repeated:
            unexplored = [
                action for action in state.admissible_actions
                if action.startswith("go to ") and action.removeprefix("go to ") not in visited
            ]
            if unexplored:
                result = {
                    "reason": f"{latest.action} repeated the same observation. Search an unvisited location for {target}.",
                }
                if len(unexplored) == 1:
                    result["suggested_action"] = unexplored[0]
                return result

    # Avoid adding reminders to every observation containing unrelated objects.
    for action in pickups:
        name = action.removeprefix("take ").partition(" ")[0]
        if name and name != target and (name.startswith(target) or target.startswith(name)):
            return {"reason": f"The task requires {target}. The listed {name} is a different object."}
    return {}
