"""S8 录屏用离线复现。动作、提案和评语来自 S7，判定、快照和轨迹在本机重算。"""

import argparse
import json
import re
from pathlib import Path

from skillevo.agent import AgentLoop
from skillevo.alfworld_pool import PooledAlfworldEnvironment
from skillevo.dynamic_skill import build_dynamic_context
from skillevo.evolution_loop import SkillUpdater, StageRecord, gate_proposal
from skillevo.evolution_store import SessionStore
from skillevo.experiment import load_s7_settings
from skillevo.llm import MockClient
from skillevo.runlog import run_logged_task
from skillevo.skill_store import load_snapshot, save_snapshot
from skillevo.taskpool import TaskPool

OUTPUT = Path("artifacts/s8-live")
SOURCE = Path("data/s7-course-r1/sessions/s7-c2")
TARGET = "alfworld-two-objects"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def target(snapshot):
    return next(s for s in snapshot.skills if s.skill_id == TARGET)


def trace(steps):
    return [(s.action, s.observation_after, s.done, s.won, s.score) for s in steps]


def archive():
    """只取两关训练输入和截至第 15 关的可引用证据，关号从 1 开始。"""
    evidence, gates = {}, []
    with (SOURCE / "stages.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            number = item["task_index"] + 1
            if item["stage"] == "EVIDENCE" and (number <= 15 or number == 21):
                evidence[number] = StageRecord.model_validate_json(line)
            if number == 15 and item["stage"] in ("GATE", "REVISION_GATE"):
                gates.append(StageRecord.model_validate_json(line))
    require([g.stage for g in gates] == ["GATE", "REVISION_GATE"], "缺少两轮门控记录")
    return evidence, gates


def execute(settings, store, original, limit, revision):
    pool = TaskPool.model_validate_json(settings.train_pool.read_bytes())
    task = original.task
    entry = pool.entry_for(task.task_id)
    require(task.dataset_split == "train" and entry.task == task, "不是归档中的训练关")
    require((entry.trial_dir / "game.tw-pddl").is_file(), f"缺少关卡 {entry.trial_dir}")
    snapshot = store.load_active_snapshot()
    context = build_dynamic_context(task, snapshot, session_id=store.session_id, config=settings.retrieval)
    require(TARGET in context.skill_ids, "本次检索未命中双物体技能")
    print(f"TRAIN | {task.task_text} | max_steps={limit}")
    actions = [json.dumps({"action": step.action}) for step in original.steps]
    loop = AgentLoop(
        PooledAlfworldEnvironment(settings.environment_config, pool), MockClient(actions),
        max_steps=limit, experiment_id="s8-offline-replay", code_revision=revision,
        action_prompt_version=settings.action_prompt_version,
    )
    run = run_logged_task(loop, task, store.session_dir / "runs", context)
    print(f"LOG | {store.session_dir}/runs/{run.run_id}/run.jsonl")
    require(not run.result.error and not run.cleanup_error, "运行出错，请检查本次日志")
    require(run.execution.skill_snapshot_id == snapshot.snapshot_id
            and TARGET in run.execution.injected_skill_ids, "运行记录未确认技能注入")
    print(f"INJECT | {TARGET} v{target(snapshot).version} | {snapshot.snapshot_id[:14]}")
    # 日志保留新 ID。历史提案引用原始 ID，在重新核对轨迹后才可复用归档证据。
    require(trace(run.steps) == trace(original.steps[:limit]), "动作或真实环境反馈与归档不符")
    if limit < len(original.steps):
        require(run.result.termination_reason == "step_limit", "截短轨迹的终止原因不符")
    else:
        require(run.result == original.result, "完整运行结果不一致")
    for i, step in enumerate(run.steps, 1):
        if step.action.startswith(("take ", "move ")) or i == len(run.steps):
            print(f"{i:2} | {step.action:<38} won={step.won}")
    print(f"RESULT | steps={run.result.step_count} | {run.result.termination_reason}")


def review_input(review):
    """只回送五维评语和引用。去掉历史决策及程序计算的 issue，由门控重新核验。"""
    payload = review.model_dump(mode="json", include={"d1", "d2", "d3", "d4", "d5"})
    payload["completion_claims"] = [
        c.model_dump(mode="json", include={"procedure_index", "evidence"})
        for c in review.completion_checks
    ]
    return MockClient([json.dumps(payload)])


def revise(settings, store, evidence, gates):
    prior = [event for n, event in evidence.items() if n <= 15]
    source = SessionStore(SOURCE.parent, SOURCE.name)
    base = store.load_active_snapshot()
    print(f"GATE | archived proposals + review inputs | threshold={settings.l2_pass_threshold}/5")
    for event in gates:
        proposal, recorded = event.proposal, event.gate_result
        gate = gate_proposal(
            proposal, session_id=SOURCE.name, current_experience_id=evidence[15].experience.experience_id,
            snapshot=base, experiences=[e.experience for e in prior], runs=[e.run for e in prior],
            gate_mode=settings.gate_mode, l2_client=review_input(recorded.l2),
            l2_prompt_version=settings.reviewer_prompt_version, l2_pass_threshold=settings.l2_pass_threshold,
            blocking_dimensions=settings.blocking_dimensions, forbid_instance_commands=settings.forbid_instance_commands,
            load_run_snapshot=source.load_run_snapshot,
        )
        with (store.session_dir / "gates.jsonl").open("a", encoding="utf-8") as out:
            print(gate.model_dump_json(), file=out)
        require(gate.l2 is not None and gate.l0 == recorded.l0 and gate.l1 == recorded.l1
                and gate.l2.completion_checks == recorded.l2.completion_checks
                and gate.decision == recorded.decision, "重算与归档不一致，未发布快照")
        for check in gate.l2.completion_checks:
            if check.issue:
                action = check.evidence.action if check.evidence else "missing evidence"
                print(f"CITATION | {action} | {check.issue}")
        passes = sum(d.status == "PASS" for d in gate.l2.dimensions)
        print(f"{event.stage} | {proposal.operation} | {passes}/5 | {gate.decision}")
    require(gate.decision == "ACCEPT", "修订未通过")
    update = SkillUpdater(store).apply(proposal, gate)
    latest = store.load_active_snapshot()
    require(latest.digest == source.load_run_snapshot(latest.snapshot_id).digest, "快照与归档不一致")
    archived = source.load_run_snapshot(evidence[21].run.execution.skill_snapshot_id)
    require(target(latest) == target(archived), "与第 21 关归档中的目标技能不符")
    print(f"{update.status} | {TARGET} v{target(base).version} -> v{target(latest).version}")
    print(f"SNAPSHOT | {latest.snapshot_id[:14]} | {store.session_dir}/active.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--take", required=True, help="每次录制用不同的英文或数字编号")
    parser.add_argument("--revision", required=True, help="git rev-parse HEAD")
    parser.add_argument("mode", choices=["learn", "play"])
    parser.add_argument("--max-steps", type=int)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", args.take):
        parser.error("录制编号无效")
    if not re.fullmatch(r"[a-f0-9]{7,64}", args.revision):
        parser.error("请传入当前 Git 版本")
    settings = load_s7_settings("configs/s7-course-r1.example.yaml")
    folder = OUTPUT / args.take
    evidence, gates = archive()
    print("OFFLINE | real ALFWorld | archived actions via MockClient | no API")
    if args.mode == "learn":
        if args.max_steps is not None or folder.exists():
            parser.error("learn 使用原始步数上限且只接受全新编号")
        base_dir = SOURCE / "snapshots" / evidence[15].run.execution.skill_snapshot_id
        # 只复制冻结的 Skill 内容。历史会话的发布元数据不能用作新会话的初始指针。
        folder.mkdir(parents=True, exist_ok=False)
        save_snapshot(load_snapshot(base_dir), folder / "before")
        store = SessionStore.create(folder, "demo", library_mode="seed", seed_snapshot_dir=folder / "before")
        execute(settings, store, evidence[15].run, settings.max_steps, args.revision)
        revise(settings, store, evidence, gates)
    else:
        original = evidence[21].run
        if args.max_steps is None or not 1 <= args.max_steps <= len(original.steps):
            parser.error(f"play 的 --max-steps 范围为 1 至 {len(original.steps)}")
        store = SessionStore.open(folder, "demo")
        # 演示省略中间五关，复用刚生成的库。只比较目标技能，不假设两个整库相同。
        archived = load_snapshot(SOURCE / "snapshots" / original.execution.skill_snapshot_id)
        require(target(store.load_active_snapshot()) == target(archived), "请先完成 learn")
        execute(settings, store, original, args.max_steps, args.revision)


if __name__ == "__main__":
    main()
