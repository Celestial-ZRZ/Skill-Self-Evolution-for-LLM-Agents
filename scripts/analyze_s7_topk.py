"""Offline audit of the frozen S7 Top-k pilot and main archives. No environment or API."""

# 创新点 7（见 reports/s8/技术创新报告.md 第 4.6 节）：S7 Top-k 专项离线复算脚本。
# 从原始轨迹与冻结快照重新计算验证门槛与五组首评，不调用环境或模型。

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from decimal import Decimal
from math import comb
from pathlib import Path
from statistics import mean, median

from skillevo.contracts import TaskRun
from skillevo.retrieval import KeywordRetriever, RetrievalConfig, render_context
from skillevo.skill_store import load_snapshot

__all__ = ["analyze_topk"]

_PILOT = "s7-topk-v1-pilot"
_MAIN = "s7-topk-v1-main"
_IDENTITIES = {
    _PILOT: "b60432d2237751b2146756fcaa16bb8255816249da110e6afc4b92a50687745f",
    _MAIN: "5a0303cc5b8623e32e54a8153c6ebf5f09cef8936073acc0396b9288c4a27a34",
}
_PAIRS = (("C-K1", "C-K5"), ("C-K1", "C-K3"), ("C-K3", "C-K5"), ("A", "C-K1"),
          ("A", "C-K5"), ("A", "B"), ("B", "C-K1"), ("B", "C-K5"))


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _read(path):
    return json.loads(path.read_bytes())


def _ledger(path, manifest):
    directory = path / "_runtime/s7-budget"
    requests, responses = ([json.loads(line) for line in (directory / name).read_bytes().splitlines()]
                           for name in ("api_budget.jsonl", "api_usage.jsonl"))
    ids = {r["request_id"] for r in requests}
    _require(len(ids) == len(requests) == len(responses) and ids == {r["request_id"] for r in responses},
             f"Incomplete or duplicate request ledger: {path}")
    roles = Counter(r["role"] for r in requests)
    _require(set(roles) == ({"action", "generator"} if path.name == _PILOT else {"action"}),
             f"Unexpected request roles: {roles}")
    _require(all(r["error_code"] is None and r["usage"] for r in responses), "Unknown usage or API error")
    reserved = sum(r["input_tokens"] + r["output_tokens"] for r in requests)
    budget = manifest["settings"]["global_api_budget"]
    cost = sum(Decimal(r["reserved_cost"]) for r in requests)
    _require(reserved <= budget["max_tokens"] and len(requests) <= budget["max_requests"]
             and cost <= Decimal(budget["max_cost"]), "Budget exceeded")
    return {"requests": len(ids), "roles": dict(roles), "reserved_tokens": reserved, "reserved_usd": str(cost),
            **{k: sum(r["usage"][k] for r in responses) for k in ("input_tokens", "output_tokens")}}


def _group(path, manifest, snapshot, k, mode):
    """Validate each TaskRun against the actual tasks, retrieval and frozen library."""
    evaluation = _read(path / "evaluation.json")
    settings = manifest["settings"]
    tasks = [e["task"] for e in manifest["pools"]["test"]["entries"]]
    exp = settings["experiment_id"]
    config = dict(settings["retrieval"], top_k=k)
    identity = None if snapshot is None else {"snapshot_id": snapshot.snapshot_id, "digest": snapshot.digest}
    _require(evaluation["tasks"] == tasks and evaluation["identity_digest"] == _IDENTITIES[exp]
             and evaluation["experiment_id"] == exp + ("-topk" if path.parent.name == "topk" else "")
             and evaluation["mode"] == mode and evaluation["snapshot"] == identity
             and evaluation["retrieval"] == config, f"Evaluation contract differs: {path}")
    retrieval = RetrievalConfig.model_validate(config)
    retriever = KeywordRetriever(retrieval)
    if snapshot is not None:
        local = load_snapshot(path / "snapshot")
        _require((local.snapshot_id, local.digest) == (snapshot.snapshot_id, snapshot.digest),
                 f"Snapshot changed: {path}")
    model = dict(settings["action_model"], requested_model_id=settings["action_model"]["model_id"],
                 prompt_version=settings["action_prompt_version"])
    expected = {t["task_id"]: t for t in tasks}
    result = {}
    for file in path.glob("*/run.jsonl"):
        run = TaskRun.model_validate_json(file.read_bytes())
        tid = run.task.task_id
        _require(tid not in result and expected.get(tid) == run.task.model_dump(mode="json")
                 and str(run.run_id) == file.parent.name and run.experiment_id == evaluation["experiment_id"]
                 and run.code_revision == manifest["code_revision"] and run.model.model_dump(mode="json") == model
                 and run.environment_version == manifest["environment_version"] and run.execution.mode == mode
                 and run.execution.max_steps == settings["max_steps"], f"Unexpected or duplicate trace: {file}")
        ids, chars = (), 0
        if snapshot is not None:
            hits = retriever.retrieve(run.task, snapshot)
            context = render_context(hits, snapshot, retrieval)
            ids, chars = context.skill_ids, len(context.content) if hits else 0
        _require(ids == run.execution.injected_skill_ids and
                 run.execution.skill_snapshot_id == (snapshot.snapshot_id if snapshot else None),
                 f"Skill injection differs: {file}")
        _require(run.steps and all(s.usage and s.usage.input_tokens is not None and s.usage.output_tokens is not None
                                   for s in run.steps), f"Incomplete usage: {file}")
        won = bool(run.initial_won or any(step.won is True for step in run.steps))
        _require(run.result.success == won, f"Success differs from environment: {file}")
        result[tid] = dict(task_type=run.task.task_type, initial=run.initial_observation, won=won,
                           end=run.result.termination_reason, steps=len(run.steps), ids=ids, chars=chars,
                           first=run.steps[0].usage.input_tokens, inputs=run.usage.input_tokens,
                           total=run.usage.input_tokens + run.usage.output_tokens)
    _require(len(result) == len(tasks) == len(expected), f"Missing or repeated tasks: {path}")
    return result


def _summary(group):
    rows = list(group.values())
    n = len(rows)
    wins = sum(r["won"] for r in rows)
    counts = Counter(r["end"] for r in rows)
    by_type = {}
    for kind in sorted({r["task_type"] for r in rows}):
        successes = [r["won"] for r in rows if r["task_type"] == kind]
        by_type[kind] = dict(n=len(successes), success=sum(successes), rate=mean(successes))
    chars = [r["chars"] for r in rows]
    first = [r["first"] for r in rows]
    total = [r["total"] for r in rows]
    return dict(n=n, success=wins, success_rate=wins/n, termination=dict(counts),
                technical_failures=sum(counts[k] for k in ("environment_error", "model_error", "interrupted")),
                avg_steps=mean(r["steps"] for r in rows), avg_injected=mean(len(r["ids"]) for r in rows),
                avg_skill_chars=mean(chars) if any(chars) else None,
                median_skill_chars=median(chars) if any(chars) else None,
                avg_first_step_input_tokens=mean(first), median_first_step_input_tokens=median(first),
                avg_cum_input_tokens=mean(r["inputs"] for r in rows),
                avg_cum_tokens=mean(total), median_cum_tokens=median(total), by_task_type=by_type)


def _pair(a, b):
    _require(a.keys() == b.keys() and all(a[k]["initial"] == b[k]["initial"] for k in a),
             "Mismatched tasks or initial observations")
    pairs = Counter((a[k]["won"], b[k]["won"]) for k in a)
    x, y = pairs[True, False], pairs[False, True]
    n = x + y
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(x, y) + 1)) / 2**n)
    return dict(common=len(a), both_success=pairs[True, True], only_a=x, only_b=y,
                both_fail=pairs[False, False], discordant=n, mcnemar_exact_p=p)


def _validation(one, five):
    _pair(one, five)
    rows = []
    for tid in sorted(one):
        a, b = one[tid], five[tid]
        _require(a["chars"] > 0 and a["ids"] == b["ids"][:1], f"Invalid K=1 baseline: {tid}")
        rows.append(dict(task_id=tid, task_type=a["task_type"], injected_k1=len(a["ids"]), injected_k5=len(b["ids"]),
                         k5_more_injected=len(b["ids"]) > len(a["ids"]), skill_chars_k1=a["chars"],
                         skill_chars_k5=b["chars"], char_ratio_k5_over_k1=b["chars"] / a["chars"],
                         success_k1=a["won"], success_k5=b["won"], first_input_k1=a["first"], first_input_k5=b["first"]))
    count = sum(r["k5_more_injected"] for r in rows)
    ratio = median(r["char_ratio_k5_over_k1"] for r in rows)
    return dict(tasks=len(rows), k5_more_injected_tasks=count, gate_injected_ge_9=count >= 9,
                median_char_ratio=ratio, gate_char_ratio_ge_1_5=ratio >= 1.5,
                gate_passed=count >= 9 and ratio >= 1.5, per_task=rows)


def analyze_topk(root: Path) -> dict:
    """Recompute the pilot gate, the complete main report and both ledgers without reading report files."""
    pilot, main = root / "logs" / _PILOT, root / "logs" / _MAIN
    library = load_snapshot(pilot / "C1/snapshot")
    ledgers, results = {}, {}
    for directory in (pilot, main):
        manifest = _read(directory / "experiment.json")
        digest = hashlib.sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        _require(digest == _IDENTITIES[directory.name], f"Unexpected frozen experiment: {directory}")
        ledgers[directory.name] = _ledger(directory, manifest)
        groups = results[directory.name] = {}
        if directory == main:
            groups["A"] = _group(main / "A", manifest, None, 3, "no_skill")
            groups["B"] = _group(main / "B", manifest, load_snapshot(root / "skills/seed-v1"), 3, "static_skill")
        for k in (1, 3, 5):
            baseline = directory == pilot and k == 3
            path = directory / "C1" if baseline else directory / "topk" / f"k{k}"
            groups[f"C-K{k}"] = _group(path, manifest, library, k, "dynamic_skill" if baseline else "static_skill")
    validation = results[_PILOT]
    _pair(validation["C-K1"], validation["C-K3"])
    gate = _validation(validation["C-K1"], validation["C-K5"])
    groups = results[_MAIN]
    report = {"main_dir": main.relative_to(root).as_posix(),
              "groups": {key: _summary(group) for key, group in groups.items()},
              "paired": {f"{a}_vs_{b}": _pair(groups[a], groups[b]) for a, b in _PAIRS}}
    same = sum(r["ids"] == groups["C-K5"][t]["ids"] for t, r in groups["C-K3"].items())
    return {"validation_gate": gate, "topk_report": report, "budget": ledgers, "same_k3_k5_injection": same}


def _markdown(result):
    gate, report = result["validation_gate"], result["topk_report"]
    rows = ["# Top-k 验证门槛复算", "", f"任务数 {gate['tasks']}，K=5 注入更多的任务数 {gate['k5_more_injected_tasks']}（至少 9）",
            f"字符比值中位数 {gate['median_char_ratio']}（至少 1.5），结论 {'PASS' if gate['gate_passed'] else 'FAIL'}",
            "", "| 关卡 | 类型 | 注入 K1/K5 | 字符 K1/K5 | 比值 | 成功 K1/K5 | 首步输入 K1/K5 |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for r in gate["per_task"]:
        rows.append(f"| {r['task_id'].split('/')[-1]} | {r['task_type']} | {r['injected_k1']}/{r['injected_k5']} | "
                    f"{r['skill_chars_k1']}/{r['skill_chars_k5']} | {r['char_ratio_k5_over_k1']:.2f} | "
                    f"{int(r['success_k1'])}/{int(r['success_k5'])} | {r['first_input_k1']}/{r['first_input_k5']} |")
    main = ["# Top-k 正式首评复算", "", "| 组别 | 成功 | 成功率 | 平均步数 | 技术失败 | 平均注入 | 平均字符 | 首步输入均值/中位 | 累计均值/中位 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, g in report["groups"].items():
        chars = "—" if g["avg_skill_chars"] is None else f"{g['avg_skill_chars']:.1f}"
        main.append(f"| {name} | {g['success']}/{g['n']} | {g['success_rate']:.1%} | {g['avg_steps']:.2f} | "
                    f"{g['technical_failures']} | {g['avg_injected']:.2f} | {chars} | "
                    f"{g['avg_first_step_input_tokens']:.1f}/{g['median_first_step_input_tokens']:.1f} | "
                    f"{g['avg_cum_tokens']:.1f}/{g['median_cum_tokens']:.1f} |")
    main.extend(["", "| 配对 | 同赢 | 仅左 | 仅右 | 同败 | 双侧精确 McNemar p |", "|---|---:|---:|---:|---:|---:|"])
    for name, p in report["paired"].items():
        main.append(f"| {name} | {p['both_success']} | {p['only_a']} | {p['only_b']} | {p['both_fail']} | "
                    f"{p['mcnemar_exact_p']:.5g} |")
    main.extend(["", "| 类型 | A | B | C-K1 | C-K3 | C-K5 |", "|---|---:|---:|---:|---:|---:|"])
    for kind in report["groups"]["A"]["by_task_type"]:
        values = [g["by_task_type"][kind] for g in report["groups"].values()]
        main.append(f"| {kind} | " + " | ".join(f"{v['success']}/{v['n']}" for v in values) + " |")
    main.extend(["", f"K=3 和 K=5 注入相同 Skill 序列的关卡数为 {result['same_k3_k5_injection']}。"])
    return {"validation_gate": "\n".join(rows), "topk_report": "\n".join(main)}


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--out", type=Path, help="Write JSON and Markdown to a new directory only")
    args = parser.parse_args()
    result = analyze_topk(args.root)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        for name, value in result.items():
            if isinstance(value, dict):
                (args.out / f"{name}.json").write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n",
                                                       encoding="utf-8")
        for name, content in _markdown(result).items():
            (args.out / f"{name}.md").write_text(content + "\n", encoding="utf-8")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _main()
