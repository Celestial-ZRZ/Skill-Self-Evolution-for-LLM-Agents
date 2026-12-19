"""Build the frozen validation/test pools for the no-gate Top-k (K=1,3,5) study.

Selection is deterministic and offline (apart from optional ALFWorld goal probing
when writing manifests). It reuses the course train pool as the learning pool and
chooses 12 validation plus 60 test trials from official ALFWorld ``train`` only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import yaml
from collections import defaultdict
from pathlib import Path

from skillevo.alfworld_pool import probe_task_spec
from skillevo.taskpool import PoolEntry, TaskPool, build_pool

TAG = "s7-topk-v1"
TASKS = (
    "look_at_obj_in_light",
    "pick_and_place_simple",
    "pick_clean_then_place_in_recep",
    "pick_cool_then_place_in_recep",
    "pick_heat_then_place_in_recep",
    "pick_two_obj_and_place",
)
OFFICIAL_ROOT = Path("data/alfworld/full")
TRAIN_ROOT = OFFICIAL_ROOT / "json_2.1.1" / "train"
LEARNING_POOL = Path("data/s7/pool-train-course-48.json")
SMOKE_CONFIG = Path("configs/alfworld-smoke.yaml")


def _digest(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _historical(exclude: Path) -> tuple[set[str], set[str], set[str], set[str]]:
    trials: set[str] = set()
    templates: set[str] = set()
    hashes: set[str] = set()
    rooms: set[str] = set()
    for path in sorted(Path("data/s7").glob("pool-*.json")):
        if path == exclude or path.name.startswith("pool-topk-v1-"):
            continue
        pool = TaskPool.model_validate_json(path.read_text(encoding="utf-8"))
        for entry in pool.entries:
            p = entry.trial_dir
            trials.add(p.name)
            templates.add(p.parent.name)
            rooms.add(p.parent.name.rsplit("-", 1)[-1])
            game = p / "game.tw-pddl"
            if game.is_file():
                hashes.add(_file_digest(game))
    smoke = yaml.safe_load(SMOKE_CONFIG.read_text(encoding="utf-8"))
    smoke_path = Path(smoke["dataset"]["data_path"].replace("${ALFWORLD_DATA}", "data/alfworld"))
    if smoke_path.is_dir():
        trials.add(smoke_path.name)
        templates.add(smoke_path.parent.name)
        game = smoke_path / "game.tw-pddl"
        if game.is_file():
            hashes.add(_file_digest(game))
    return trials, templates, hashes, rooms


def _candidates(train_root: Path, historical: tuple[set[str], set[str], set[str], set[str]],
                learning_rooms: set[str]) -> dict[str, list[tuple[str, str, Path]]]:
    trials, templates, hashes, _ = historical
    per_type: dict[str, dict[str, tuple[bytes, Path]]] = defaultdict(dict)
    seen_hashes: set[str] = set()
    for game in sorted(train_root.glob("*/*/game.tw-pddl")):
        trial = game.parent
        meta = trial.parent.name
        task_type, room = meta.split("-", 1)[0], meta.rsplit("-", 1)[-1]
        if task_type not in TASKS or room in learning_rooms:
            continue
        if trial.name in trials or meta in templates or not (trial / "traj_data.json").is_file():
            continue
        sha = _file_digest(game)
        if sha in hashes or sha in seen_hashes:
            continue
        seen_hashes.add(sha)
        game_id = trial.relative_to(OFFICIAL_ROOT).as_posix()
        key = _digest(TAG + "\n" + game_id)
        old = per_type[task_type].get(room)
        if old is None or (key, game_id) < (old[0], old[1].relative_to(OFFICIAL_ROOT).as_posix()):
            per_type[task_type][room] = (key, trial)
    result = {}
    for task_type in TASKS:
        result[task_type] = sorted(
            [(key.hex(), room, trial) for room, (key, trial) in per_type[task_type].items()],
            key=lambda item: (item[0], item[2].relative_to(OFFICIAL_ROOT).as_posix()),
        )
    return result


def _allocate(candidates: dict[str, list[tuple[str, str, Path]]]) -> tuple[dict[str, list[tuple[str, str, Path]]],
                                                                            dict[str, list[tuple[str, str, Path]]]]:
    all_rooms = {t: {room for _, room, _ in rows} for t, rows in candidates.items()}
    by_type = {t: {room: (key, trial) for key, room, trial in rows} for t, rows in candidates.items()}
    order = sorted(TASKS, key=lambda t: (len(all_rooms[t]), t))
    used_val: set[str] = set()
    validation: dict[str, list[tuple[str, str, Path]]] = {}
    for task_type in order:
        picked: list[tuple[str, str, Path]] = []
        for key, room, trial in candidates[task_type]:
            if room in used_val:
                continue
            trial_val = used_val | {room}
            if any(len(all_rooms[other] - trial_val) < 10 for other in TASKS):
                continue
            used_val = trial_val
            picked.append((key, room, trial))
            if len(picked) == 2:
                break
        if len(picked) != 2:
            raise ValueError(f"Not enough validation rooms for {task_type}")
        validation[task_type] = picked
    test: dict[str, list[tuple[str, str, Path]]] = {}
    for task_type in TASKS:
        picked = [(key, room, trial) for key, room, trial in candidates[task_type]
                  if room not in used_val]
        if len(picked) < 10:
            raise ValueError(f"Not enough test rooms for {task_type}: {len(picked)}")
        test[task_type] = picked[:10]
    return validation, test


def _ordered_blocks(selection: dict[str, list[tuple[str, str, Path]]], blocks: int) -> list[Path]:
    output: list[Path] = []
    for index in range(blocks):
        block = [selection[task_type][index] for task_type in TASKS]
        block.sort(key=lambda item: (item[0], item[2].relative_to(OFFICIAL_ROOT).as_posix()))
        output.extend(trial for _, _, trial in block)
    return output


def _make_pool(trials: list[Path], *, config_path: Path, seed: int) -> TaskPool:
    entries = []
    for trial in trials:
        task = probe_task_spec(config_path, trial, dataset_split="test", seed=seed)
        entries.append(PoolEntry(task=task, trial_dir=trial))
    return build_pool(entries)


def _write_if_unchanged(path: Path, pool: TaskPool) -> None:
    text = pool.model_dump_json(indent=2)
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ValueError(f"Refusing to overwrite differing manifest: {path}")
        print(f"unchanged {path}: {len(pool.entries)} tasks")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    print(f"wrote {path}: {len(pool.entries)} tasks")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/alfworld-pool.yaml"))
    parser.add_argument("--train-pool", type=Path, default=LEARNING_POOL)
    parser.add_argument("--validation-out", type=Path, default=Path("data/s7/pool-topk-v1-validation-12.json"))
    parser.add_argument("--test-out", type=Path, default=Path("data/s7/pool-topk-v1-test-60.json"))
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    learning = TaskPool.model_validate_json(args.train_pool.read_text(encoding="utf-8"))
    if len(learning.entries) != 48:
        raise ValueError("Learning pool must contain 48 tasks")
    learning_rooms = {e.trial_dir.parent.name.rsplit("-", 1)[-1] for e in learning.entries}
    historical_trials, historical_templates, historical_hashes, _ = _historical(args.validation_out)
    candidates = _candidates(TRAIN_ROOT, (historical_trials, historical_templates, historical_hashes, set()), learning_rooms)
    validation, test = _allocate(candidates)
    val_trials = _ordered_blocks(validation, 2)
    test_trials = _ordered_blocks(test, 10)
    summary = {"tag": TAG, "learning": len(learning.entries), "validation": len(val_trials), "test": len(test_trials),
               "type_counts": {t: (len(validation[t]), len(test[t])) for t in TASKS},
               "validation_rooms": sorted({p.parent.name.rsplit("-", 1)[-1] for p in val_trials}),
               "test_rooms": sorted({p.parent.name.rsplit("-", 1)[-1] for p in test_trials}),
               "learning_rooms_disjoint": not (
                   {p.parent.name.rsplit("-", 1)[-1] for p in (*val_trials, *test_trials)} & learning_rooms
               )}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.dry_run:
        return 0
    val_pool = _make_pool(val_trials, config_path=args.config, seed=args.seed)
    test_pool = _make_pool(test_trials, config_path=args.config, seed=args.seed)
    _write_if_unchanged(args.validation_out, val_pool)
    _write_if_unchanged(args.test_out, test_pool)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
