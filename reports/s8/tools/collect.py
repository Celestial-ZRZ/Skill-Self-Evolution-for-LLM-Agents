"""从 S7 固定实验的原始首评、快照和已核验汇总提取图表数据。仅使用标准库。"""
import csv
import json
from collections import Counter
from itertools import combinations
from math import comb
from pathlib import Path
from statistics import mean

__all__ = ["COURSE", "EXPANSIONS", "GROUPS", "REPORT", "TOPK", "TYPES", "collect",
           "load_course_metrics", "load_metrics", "main", "pair"]

REPORT = Path(__file__).resolve().parents[1]
ROOT = REPORT.parents[1]
ARCHIVES = ROOT / "docs/reviews/data"
COURSE = "s7-course-r1"
EXPANSIONS = ("s7-gate-expansion-r1", "s7-gate-expansion-r2")
TOPK = "s7-topk-v1-main"
GROUPS = ("A", "B", "C1", "C2")
TYPES = {
    "pick_and_place_simple": "普通放置",
    "pick_clean_then_place_in_recep": "清洗",
    "pick_cool_then_place_in_recep": "冷却",
    "pick_heat_then_place_in_recep": "加热",
    "pick_two_obj_and_place": "双物体",
    "look_at_obj_in_light": "灯光",
}


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def load_metrics():
    return read(REPORT / "data/metrics.json")


def load_course_metrics():
    return read(ARCHIVES / "s7-course-analysis.json")


def check(ok, what):
    if not ok:
        raise ValueError(f"归档不一致：{what}")


def evaluate(name, group, n):
    """每个清单条目只取一次，路径不递归到 learn 或 retry。"""
    folder = ROOT / "logs" / name / group.replace("C-K", "topk/k")
    tasks = read(folder / "evaluation.json")["tasks"]
    result = read(folder / "result.json")
    order = {t["task_id"]: i for i, t in enumerate(tasks, 1)}
    ordered = {}
    for p in folder.glob("*/run.jsonl"):
        run = read(p)
        task, steps = run["task"], run["steps"]
        i = order[task["task_id"]]
        check(i not in ordered and tasks[i - 1] == task and run["run_id"] == p.parent.name, p)
        if "run_ids" in result:
            check(result["run_ids"][i - 1] == run["run_id"], p)
        won = bool(run["initial_won"] or any(s["won"] is True for s in steps))
        check(won == run["result"]["success"] and len(steps) == run["result"]["step_count"], p)
        known = [s["usage"] for s in steps if s["usage"]]
        ordered[i] = dict(experiment=name, group=group, index=i, task_type=TYPES[task["task_type"]],
                          game_id=task["game_id"], won=int(won), steps=len(steps),
                          end=run["result"]["termination_reason"],
                          known_input=sum(u["input_tokens"] for u in known),
                          known_output=sum(u["output_tokens"] for u in known),
                          unknown_usage=len(steps) - len(known),
                          injected=len(run["execution"]["injected_skill_ids"]),
                          path=p.relative_to(ROOT).as_posix())
    check(len(ordered) == len(order) == len(tasks) == n, folder)
    values = [ordered[i] for i in range(1, n + 1)]
    summary = result.get("summary", result)
    check(summary["n"] == n and summary["success"] == sum(r["won"] for r in values), group)
    check(abs(summary["avg_steps"] - mean(r["steps"] for r in values)) < 1e-8, group)
    for key in ("input", "output"):
        check(summary[key + "_tokens"] == sum(r["known_" + key] for r in values), (name, key))
    return values


def pair(a, b):
    check(len(a) > 0 and [r["game_id"] for r in a] == [r["game_id"] for r in b], "配对任务顺序或空输入")
    check(all(r["won"] in (0, 1) for group in (a, b) for r in group), "配对获胜值必须为 0 或 1")
    counts = Counter((l["won"], r["won"]) for l, r in zip(a, b))
    x, y = counts[1, 0], counts[0, 1]
    d = x + y
    p = min(1.0, 2 * sum(comb(d, i) for i in range(min(x, y) + 1)) / 2**d)
    return dict(counts=[counts[1, 1], x, y, counts[0, 0]], p=p,
                success_delta_pp=100 * (y - x) / len(a))


def _topk_room_sensitivity(a, b):
    room_deltas = Counter()
    for left, right in zip(a, b, strict=True):
        room = left["game_id"].split("/")[-2].rsplit("-", 1)[-1]
        room_deltas[room] += right["won"] - left["won"]
    informative = {room: delta for room, delta in sorted(room_deltas.items()) if delta}
    observed = sum(informative.values())
    distribution = Counter({0: 1})
    for delta in informative.values():
        updated = Counter()
        for total, count in distribution.items():
            updated[total + delta] += count
            updated[total - delta] += count
        distribution = updated
    p = sum(count for value, count in distribution.items() if abs(value) >= abs(observed)) / sum(distribution.values())
    return {"rooms": len(room_deltas), "net_successes": observed, "nonzero_room_deltas": informative,
            "room_sign_flip_two_sided_p": p}


def versions(group):
    base = ROOT / "data" / COURSE / "sessions" / ("s7-" + group.lower())

    def snapshot(path):
        return {s["skill_id"]: s["version"] for s in rows(path / "skills.jsonl") if s["status"] == "active"}

    history = [snapshot(ROOT / "skills/seed-v1")]
    for i, task in enumerate(rows(base / "outcomes.jsonl")):
        current = snapshot(base / "snapshots" / task["active_snapshot_id"])
        check(task["task_index"] == i and current.keys() == history[0].keys(), (group, i))
        change = sum(current.values()) - sum(history[-1].values())
        check(change == int(task["status"] == "UPDATED"), (group, i, change))
        history.append(current)
    check(len(history) == 49 and history[-1] == snapshot(ROOT / "logs" / COURSE / group / "snapshot"), group)
    return {skill: [h[skill] for h in history] for skill in history[0]}


def gates(name):
    stages = rows(ROOT / "data" / name / "sessions/s7-c2/stages.jsonl")
    scored = [s["gate_result"] for s in stages if s.get("gate_result")]
    check({g["gate_mode"] for g in scored} == {"quality_gated"}, name)
    first = Counter(g["decision"] for g in scored if not g["revision_attempt"])
    second = Counter(g["decision"] for g in scored if g["revision_attempt"])
    accepted = [g["l2"] for g in scored if g["decision"] == "ACCEPT" and g["l2"]]
    flags = [[g[f"d{i}"]["status"] != "PASS" for i in range(1, 6)] for g in accepted]
    first_l2 = [g["l2"] for g in scored if not g["revision_attempt"] and g["l2"]]
    histogram = Counter(sum(r[f"d{i}"]["status"] == "PASS" for i in range(1, 6)) for r in first_l2)
    return dict(first=dict(first), second=dict(second), approved_l2=len(flags),
                first_l2_pass_counts={str(i): histogram[i] for i in range(6)},
                any_nonpass=sum(map(any, flags)), nonpass_by_dim=[sum(v) for v in zip(*flags)])


def collect():
    course = load_course_metrics()
    expansion = read(ARCHIVES / "s7-expansion-analysis.json")["rounds"]
    topk = read(ROOT / "logs" / TOPK / "topk_report.json")
    plans = {COURSE: (GROUPS, 60), **{e: (("C1", "C2"), 48) for e in EXPANSIONS},
             TOPK: (("A", "B", "C-K1", "C-K3", "C-K5"), 60)}
    table, overview, paired, cost, gate = [], {}, {}, {}, {}
    failures = Counter()
    room_sensitivity = None
    for name, (groups, n) in plans.items():
        traces = {g: evaluate(name, g, n) for g in groups}
        paired[name] = {a + "/" + b: pair(traces[a], traces[b]) for a, b in combinations(groups, 2)}
        overview[name] = {}
        for g, values in traces.items():
            table.extend(values)
            by_type = {kind: sum(r["won"] for r in values if r["task_type"] == kind) for kind in TYPES.values()}
            summary = dict(n=n, wins=sum(by_type.values()), by_type=by_type,
                           steps=mean(t["steps"] for t in values),
                           inputs=sum(t["known_input"] for t in values),
                           outputs=sum(t["known_output"] for t in values),
                           unknown=sum(t["unknown_usage"] for t in values),
                           injected=mean(t["injected"] for t in values),
                           ends=dict(Counter(t["end"] for t in values)),
                           by_step=[sum(t["won"] and t["steps"] <= s for t in values) for s in range(21)])
            overview[name][g] = summary
            if name == TOPK:
                ref = topk["groups"][g]
                check(ref["success"] == summary["wins"] and ref["avg_injected"] == summary["injected"], g)
                check(ref["avg_cum_tokens"] == (summary["inputs"] + summary["outputs"]) / n, g)
            else:
                reference = course if name == COURSE else expansion[name]
                for r, task in zip(values, reference["tasks"]):
                    check(r["index"] == task["index"] and task[g]["run_id"] == Path(r["path"]).parent.name
                          and task[g]["success"] == r["won"], (name, g, r["index"]))
                if name in EXPANSIONS:
                    failures.update(reference["comparison"]["all"][g]["failure_stages"])
        if name == TOPK:
            room_sensitivity = _topk_room_sensitivity(traces["C-K1"], traces["C-K5"])
            continue
        gate[name] = gates(name)
        roles = course["phase_roles"] if name == COURSE else expansion[name]["ledger"]["roles"]
        keys = ("input", "output") if name == COURSE else ("input_tokens", "output_tokens")
        cost[name] = {}
        for g in ("C1", "C2"):
            learn = roles[g + "-learn"]
            test = roles[g if name == COURSE else g + "-test"]["action"]
            components = {role: sum(learn.get(role, {}).get(key, 0) for key in keys)
                          for role in ("action", "generator", "reviewer")}
            components["evaluation"] = sum(test[k] for k in keys)
            check(components["evaluation"] == overview[name][g]["inputs"] + overview[name][g]["outputs"], g)
            components["total"] = sum(components.values())
            cost[name][g] = components
        if name != COURSE:
            check(paired[name]["C1/C2"]["counts"] == expansion[name]["comparison"]["counts"], name)
    check(len(table) == 732 and sum(failures.values()) == 74, "首评数或失败数")
    check(paired[COURSE]["C1/C2"]["counts"] == [32, 5, 5, 18], "课程首评配对")
    check(paired[TOPK]["C-K1/C-K5"]["p"] == topk["paired"]["C-K1_vs_C-K5"]["mcnemar_exact_p"], TOPK)
    check(len({r["game_id"] for r in table if r["experiment"] in EXPANSIONS}) == 48, "扩样重复池")
    metrics = dict(groups=overview, paired=paired, costs=cost, gates=gate,
                   versions={g: versions(g) for g in ("C1", "C2")}, failures=dict(failures),
                   common_wins=course["pairs"]["both_won"]["group"], topk_room_sensitivity=room_sensitivity)
    return metrics, table


def main():
    metrics, table = collect()
    out = REPORT / "data"
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
                                     encoding="utf-8", newline="\n")
    with (out / "first-evaluations.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=table[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    print(f"{len(table)} first evaluations verified")


if __name__ == "__main__":
    main()
