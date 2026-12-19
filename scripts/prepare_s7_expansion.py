"""Freeze and verify the preregistered S7 gate-expansion pools offline."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path

import yaml

from skillevo.alfworld_pool import probe_task_spec

__all__ = ["main"]

_DATA = Path("data/alfworld/full/json_2.1.1")
_ENV = Path("configs/alfworld-pool.yaml")
_OUT = Path("data/s7")
_TYPES = (
    "look_at_obj_in_light", "pick_heat_then_place_in_recep", "pick_cool_then_place_in_recep",
    "pick_clean_then_place_in_recep", "pick_two_obj_and_place", "pick_and_place_simple",
)
_PRIOR = (
    "test-12", "test-48", "test-completion-paired-20", "test-course-60", "test-l1-paired-12", "test-tiny", "test",
    "train-12", "train-36", "train-completion-paired-16", "train-course-48", "train-tiny", "train",
)


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scenario(trial):
    return trial.parent.name


def _type(trial):
    return _scenario(trial).split("-", 1)[0]


def _room(trial):
    return _scenario(trial).rsplit("-", 1)[-1]


def _rank(scope, item):
    return hashlib.sha256(f"s7-gate-expansion-v1\n{scope}\n{item}".encode()).digest()


def _previous():
    trials = [Path(row["trial_dir"]) for name in _PRIOR for row in json.loads(
        (_OUT / f"pool-{name}.json").read_text(encoding="utf-8"))["entries"]]
    smoke = yaml.safe_load(Path("configs/alfworld-smoke.yaml").read_text(encoding="utf-8"))
    smoke_path = Path("data/alfworld") / smoke["dataset"]["data_path"].removeprefix("${ALFWORLD_DATA}/")
    return {*trials, smoke_path}


def _options(split):
    return [p.parent for p in (_DATA / split).glob("*/*/game.tw-pddl")
            if (p.parent / "traj_data.json").is_file() and _type(p.parent) in _TYPES]


def _select(candidates, scope, limit, *, hashes, excluded, forbidden_rooms=frozenset()):
    used_rooms = set()
    chosen = []
    for p in sorted(candidates, key=lambda p: (_rank(scope, p.as_posix()), p.as_posix())):
        room = _room(p)
        if room in forbidden_rooms or room in used_rooms or _scenario(p) in excluded:
            continue
        digest = _digest(p / "game.tw-pddl")
        if digest in hashes:
            continue
        chosen.append(p)
        hashes.add(digest)
        excluded.add(_scenario(p))
        used_rooms.add(room)
        if len(chosen) == limit:
            break
    return chosen


def _select_pools():
    prior = _previous()
    hashes = {_digest(p / "game.tw-pddl") for p in prior}
    excluded = {_scenario(p) for p in prior}
    official_train = _options("train")
    seen = _options("valid_seen")
    pools = {"test-gate-expansion-48": defaultdict(list),
             "train-gate-expansion-r1-36": defaultdict(list), "train-gate-expansion-r2-36": defaultdict(list)}
    test, train1, train2 = pools.values()
    for t in _TYPES:
        test[t] = _select([p for p in seen if _type(p) == t], f"seen/{t}", 8,
                          hashes=hashes, excluded=excluded)
        if len(test[t]) < 8:
            test[t].extend(_select([p for p in official_train if _type(p) == t], f"holdout/{t}", 8 - len(test[t]),
                                   hashes=hashes, excluded=excluded, forbidden_rooms={_room(p) for p in test[t]}))
    forbidden = {_room(p) for paths in test.values() for p in paths}
    for n, train in enumerate((train1, train2), 1):
        for t in _TYPES:
            train[t] = _select([p for p in official_train if _type(p) == t], f"learn/{n}/{t}", 6,
                               hashes=hashes, excluded=excluded, forbidden_rooms=forbidden)
    for name, pools_by_type in pools.items():
        blocks = 8 if name.startswith("test") else 6
        if any(len(pools_by_type[t]) != blocks for t in _TYPES):
            raise ValueError(f"Too few distinct candidates for {name}")
        yield name, [pools_by_type[t][i] for i in range(blocks)
                     for t in sorted(_TYPES, key=lambda t: _rank(f"order/{name}/{i}", t))]


def _files():
    file_table = StringIO()
    table = csv.writer(file_table, delimiter="\t", lineterminator="\n")
    table.writerow(("pool", "path", "sha256"))
    for name, trials in _select_pools():
        entries = []
        role = "test" if name.startswith("test") else "train"
        for trial in trials:
            task = probe_task_spec(_ENV, trial, dataset_split=role, seed=7)
            entries.append({"task": task.model_dump(mode="json"), "trial_dir": trial.as_posix()})
            for filename in ("game.tw-pddl", "traj_data.json"):
                p = trial / filename
                table.writerow((name, p.as_posix(), _digest(p)))
        yield _OUT / f"pool-{name}.json", json.dumps({"entries": entries}, ensure_ascii=False, indent=2) + "\n"
    yield Path("docs/reviews/S7-GATE-EXPANSION-FILES.tsv"), file_table.getvalue()


def main() -> None:
    """Generate missing preregistration files and reject any content drift."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="require existing matching files")
    args = parser.parse_args()
    for path, text in _files():
        if args.check or path.exists():
            if path.read_text(encoding="utf-8") != text:
                raise ValueError(f"Frozen preregistration file differs: {path}")
        else:
            with path.open("x", encoding="utf-8", newline="\n") as file:
                file.write(text)
        print(f"Verified {path}")


if __name__ == "__main__":
    main()
