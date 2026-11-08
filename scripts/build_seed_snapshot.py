"""构建 S5 静态种子快照 ``skills/seed-v1``。

来源：按 ALFWorld 文本任务的公开任务类型手工整理的操作原则，不是自动演化产物。
运行：``python scripts/build_seed_snapshot.py``（从仓库根目录）。
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from skillevo.skill import Skill, build_snapshot  # noqa: E402
from skillevo.skill_store import save_snapshot  # noqa: E402

TASK_TYPES = (
    "pick_and_place_simple",
    "pick_two_obj_and_place",
    "look_at_obj_in_light",
    "pick_clean_then_place_in_recep",
    "pick_heat_then_place_in_recep",
    "pick_cool_then_place_in_recep",
)

SKILLS = (
    Skill(
        skill_id="alfworld-locate-object",
        skill_name="Locate the target object",
        description="Search rooms and receptacles systematically until the named object is visible.",
        applicable_conditions=(
            "The task names an object that is not visible in the current observation.",
            "You do not yet know which receptacle holds the object.",
        ),
        procedure=(
            "Read the task and keep the exact object name in mind.",
            "Look around the current room before moving elsewhere.",
            "Visit receptacles one by one and open closed containers before inspecting them.",
            "Remember which receptacle held the object for the later placement step.",
        ),
        pitfalls=(
            "Do not repeat a move that produced no new observation.",
            "Do not assume a closed container is empty without opening it.",
        ),
        keywords=("find", "locate", "search", "look", "object", "room", "receptacle"),
        task_types=TASK_TYPES,
        version=1,
    ),
    Skill(
        skill_id="alfworld-take-object",
        skill_name="Take the target object",
        description="Pick up the identified object with the take action using its exact printed name.",
        applicable_conditions=(
            "The target object is visible in the current observation.",
            "The object is not already being held.",
        ),
        procedure=(
            "Use the take action with the object name exactly as printed in the observation.",
            "Confirm the observation shows the object is held before moving on.",
        ),
        pitfalls=(
            "The take action fails when the object is not at the current location.",
            "Renaming or abbreviating the object can make the action invalid.",
        ),
        keywords=("take", "pick", "hold", "grab", "inventory"),
        task_types=TASK_TYPES,
        version=1,
    ),
    Skill(
        skill_id="alfworld-place-object",
        skill_name="Place a held object at the destination",
        description="Move to the destination receptacle and put the held object there.",
        applicable_conditions=(
            "You are holding the object required by the task.",
            "The destination receptacle is named in the task.",
        ),
        procedure=(
            "Move to the destination receptacle before trying to place anything.",
            "Use the placement action with the held object and the receptacle name.",
            "Check that the final observation reports success.",
        ),
        pitfalls=(
            "Placing before reaching the receptacle fails.",
            "For look-at tasks, move to the light source before using it.",
        ),
        keywords=("put", "place", "move", "destination", "desk", "shelf"),
        task_types=TASK_TYPES,
        version=1,
    ),
    Skill(
        skill_id="alfworld-transform-object",
        skill_name="Apply heat, cool or clean before placing",
        description="Satisfy the required state change before carrying the object to its destination.",
        applicable_conditions=(
            "The task requires an object to be hot, cold or clean.",
            "You know which appliance provides the required state.",
        ),
        procedure=(
            "Move to the appliance that provides the required state.",
            "Use the transformation action on the held object.",
            "Verify the observation confirms the new state.",
            "Then move to the destination receptacle and place the object.",
        ),
        pitfalls=(
            "Placing the object before the state change fails the task.",
            "Some appliances must be opened before they can be used.",
        ),
        keywords=("heat", "cool", "clean", "wash", "microwave", "fridge", "sink"),
        task_types=(
            "pick_clean_then_place_in_recep",
            "pick_heat_then_place_in_recep",
            "pick_cool_then_place_in_recep",
        ),
        version=1,
    ),
    Skill(
        skill_id="alfworld-two-objects",
        skill_name="Deliver two objects to one destination",
        description="Complete pick-two tasks by moving each required object to the destination in turn.",
        applicable_conditions=("The task asks for two objects at the same receptacle.",),
        procedure=(
            "Locate and take the first requested object.",
            "Place it at the destination.",
            "Locate and take the second requested object.",
            "Place it at the same destination and verify success.",
        ),
        pitfalls=(
            "Do not pick up the second object before placing the first when separate placement is required.",
            "Both objects must end at the destination named in the task.",
        ),
        keywords=("two", "both", "and", "second", "another"),
        task_types=("pick_two_obj_and_place",),
        version=1,
    ),
)


def main() -> int:
    snapshot = build_snapshot(
        SKILLS,
        snapshot_id="seed-v1",
        source="manual-curated:ALFWorld task-type principles for S5 static baseline",
        created_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )
    target = Path(__file__).resolve().parents[1] / "skills" / "seed-v1"
    save_snapshot(snapshot, target, overwrite=True)
    print(f"{target} {snapshot.snapshot_id} skills={snapshot.skill_count} digest={snapshot.digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
