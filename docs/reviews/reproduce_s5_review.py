"""S5 @ 7d771af 的离线审查复现；从仓库根目录在项目容器内运行。

仅使用临时合成数据，不调用 API、不改原始日志/快照。
输出是诊断观测值，退出码 0 只表示诊断执行结束，不表示 S5 验收通过。
审查结论与修复后应满足的断言见 S5-2026-11-09.md。
"""

import contextlib, importlib.util, io, json, sys, tempfile, uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

# 直接执行文档内脚本时，Python 默认只把 docs/reviews 放到搜索路径。
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from skillevo.experience import build_experience
from skillevo.experience_store import ExperienceStore, CorruptExperienceError
from skillevo.evidence import build_summary, export_evidence
from skillevo.skill import build_snapshot
from skillevo.skill_store import load_snapshot, save_snapshot
from skillevo.retrieval import RetrievalHit, render_context
from tests.test_s5_skill_store import make_skill
from tests.s5_helpers import T0, make_run, make_task
results = {}
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    frozen = build_snapshot([make_skill('alpha')], snapshot_id='review-v1', source='review', created_at=T0)
    directory = save_snapshot(frozen, root/'snapshot')
    path = directory/'manifest.json'
    manifest = json.loads(path.read_text())
    manifest['skills'][0]['version'] = 999
    path.write_text(json.dumps(manifest))
    loaded = load_snapshot(directory)
    results['manifest_version_mismatch'] = {'accepted': True, 'manifest_version':999, 'loaded_version':loaded.skills[0].version}
    foreign = make_skill('alpha', version=2, procedure=('A changed procedure absent from the frozen snapshot.',))
    context = render_context([RetrievalHit(skill=foreign, score=1)], frozen)
    results['foreign_skill_version'] = {'claimed_snapshot':context.skill_snapshot_id, 'frozen_version':1, 'rendered_foreign_version':'alpha@v2' in context.content}
    original = build_experience(make_run(), created_at=T0)
    store = ExperienceStore(root/'experiences')
    store.root.mkdir()
    store.path.write_text(original.model_dump_json(), encoding='utf-8')
    before = len(store.read_all())
    store.append(build_experience(make_run(run_id=uuid.uuid4()), created_at=T0))
    try:
        store.read_all()
        after = 'readable'
    except CorruptExperienceError:
        after = 'CorruptExperienceError'
    results['append_missing_final_newline'] = {'readable_before_append':before, 'after_append':after}
    run = make_run()
    dup = build_summary([run, run], generated_at=T0)
    results['duplicate_runs_in_summary'] = {'total_runs':dup.total_runs, 'unique_ids':len(set(dup.run_ids))}
    test_exp = build_experience(make_run(run_id=uuid.uuid4(), dataset_split='test'), created_at=T0)
    summary = build_summary([run], experiences=[test_exp], snapshot=frozen, generated_at=T0)
    results['orphan_test_experience'] = {'accepted':True, 'experience_split':test_exp.dataset_split, 'summary_splits':summary.splits, 'uses_test_split':summary.uses_test_split}
    output = root/'export'
    export_evidence(output, [run], experiences=[original], snapshot=frozen, generated_at=T0)
    export_evidence(output, [], generated_at=T0)
    current = json.loads((output/'summary.json').read_text())
    results['stale_export'] = {'summary_runs':current['total_runs'], 'summary_experiences':current['experience_count'], 'summary_snapshot':current['snapshot_id'], 'old_experiences_remain':(output/'experiences.jsonl').exists(), 'old_snapshot_remains':(output/'snapshot/manifest.json').exists()}
    module_spec = importlib.util.spec_from_file_location('s5_cli_review', 'scripts/run_static_skill.py')
    cli = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(cli)
    settings = root/'static.yaml'
    settings.write_text('experiment_id: s5-review-config\nsnapshot_dir: skills/seed-v1\nmax_steps: 1\n', encoding='utf-8')
    env = MagicMock()
    env.task_spec.return_value = make_task()
    with patch.object(cli,'AlfworldEnvironment',return_value=env), patch.object(cli,'AgentLoop') as loop_factory, patch.object(cli,'run_static_task',return_value=run), contextlib.redirect_stdout(io.StringIO()):
        status = cli.main(['--config',str(settings)])
    results['cli_config_precedence'] = {'requested_max_steps':1, 'actual_max_steps':loop_factory.call_args.kwargs['max_steps'], 'requested_experiment':'s5-review-config', 'actual_experiment':loop_factory.call_args.kwargs['experiment_id'], 'exit':status}
    failed = make_run(success=False, termination_reason='model_error')
    with patch.object(cli,'AlfworldEnvironment',return_value=env), patch.object(cli,'AgentLoop'), patch.object(cli,'run_static_task',return_value=failed), contextlib.redirect_stdout(io.StringIO()):
        status = cli.main(['--config',str(settings)])
    results['cli_model_failure_exit'] = {'reason':failed.result.termination_reason, 'exit':status}
destination=Path('artifacts/s5-review/review-probes.json')
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps(results, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps(results, ensure_ascii=False, indent=2))
