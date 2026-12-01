"""选择并探测 ALFWorld 任务池，输出可复现的池 manifest（JSON）。

用法（容器内运行，需 ALFWorld）：
    python scripts/build_pool.py \
        --pool-dir data/alfworld/full/json_2.1.1/train \
        --split train --num-per-type 3 --out data/s7/pool-train.json
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from skillevo.alfworld_pool import discover_trials, probe_task_spec
from skillevo.taskpool import PoolEntry, TaskPool, build_pool


def _task_type_of(trial: Path) -> str:
    return trial.parent.name.split("-", 1)[0]


def select_trials(pool_dir: Path, num_per_type: int, seed: int) -> tuple[Path, ...]:
    trials = discover_trials(pool_dir)
    by_type: dict[str, list[Path]] = {}
    for trial in trials:
        by_type.setdefault(_task_type_of(trial), []).append(trial)

    rng = random.Random(seed)
    selected: list[Path] = []
    for task_type in sorted(by_type):
        group = by_type[task_type]
        chosen = rng.sample(group, min(num_per_type, len(group)))
        selected.extend(chosen)
    return tuple(sorted(selected))


def build_manifest(
    config_path: Path,
    pool_dir: Path,
    *,
    split: str,
    num_per_type: int,
    seed: int,
    out: Path,
) -> TaskPool:
    trials = select_trials(pool_dir, num_per_type, seed)
    if not trials:
        raise SystemExit(f"没有发现任何 trial：{pool_dir}")
    entries: list[PoolEntry] = []
    for trial in trials:
        task = probe_task_spec(config_path, trial, dataset_split=split, seed=seed)
        entries.append(PoolEntry(task=task, trial_dir=trial))
    pool = build_pool(entries)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pool.model_dump_json(indent=2), encoding="utf-8")
    return pool


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/alfworld-pool.yaml"))
    parser.add_argument("--pool-dir", type=Path, required=True)
    parser.add_argument("--split", required=True, choices=["train", "validation", "test"])
    parser.add_argument("--num-per-type", type=int, default=3)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.num_per_type < 1:
        parser.error("--num-per-type 必须 >= 1")
    pool = build_manifest(
        args.config, args.pool_dir, split=args.split,
        num_per_type=args.num_per_type, seed=args.seed, out=args.out,
    )
    print(f"已写入 {args.out}：{len(pool.entries)} 个任务")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
