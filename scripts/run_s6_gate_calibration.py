"""运行 S6 可选的真实 API 门控校准。

这是加法工具：不改变 T6.8 Done/交付条件，也不影响 S7 计划。
默认 dry-run；真实调用必须同时提供 ``--allow-paid-api`` 与
``DEEPSEEK_API_KEY``。密钥不会写入仓库或报告。
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from skillevo.gate_calibration import load_calibration_settings, run_calibration
from skillevo.llm import DeepSeekClient


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/s6-gate-calibration.example.yaml"),
    )
    parser.add_argument("--cases", help="逗号分隔的案例，例如 G01,G02,G03,G04,G07")
    parser.add_argument("--max-requests", type=int)
    parser.add_argument("--max-requests-per-case", type=int)
    parser.add_argument("--generator-model")
    parser.add_argument("--reviewer-model")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--code-revision")
    parser.add_argument("--dry-run", action="store_true", help="使用内置脚本响应，不调用真实 API")
    parser.add_argument(
        "--allow-paid-api", action="store_true",
        help="仅在项目负责人明确授权预算后使用",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        settings = load_calibration_settings(args.config)
    except (OSError, ValueError) as error:
        parser.error(f"无法读取有效校准配置：{error}")
    if args.code_revision is not None and not re.fullmatch(r"[0-9a-f]{7,64}", args.code_revision):
        parser.error("--code-revision 需要 Git Hash")
    if args.max_requests is not None and args.max_requests < 1:
        parser.error("--max-requests 必须 >= 1")
    if args.max_requests_per_case is not None and args.max_requests_per_case < 1:
        parser.error("--max-requests-per-case 必须 >= 1")

    updates: dict[str, object] = {}
    if args.cases:
        updates["cases"] = tuple(item.strip() for item in args.cases.split(",") if item.strip())
    budget_updates = {}
    if args.max_requests is not None:
        budget_updates["max_requests"] = args.max_requests
    if args.max_requests_per_case is not None:
        budget_updates["max_requests_per_case"] = args.max_requests_per_case
    if budget_updates:
        updates["budget"] = settings.budget.model_copy(update=budget_updates)
    if args.generator_model:
        updates["generator"] = settings.generator.model_copy(update={"model_id": args.generator_model})
    if args.reviewer_model:
        updates["reviewer"] = settings.reviewer.model_copy(update={"model_id": args.reviewer_model})
    if args.output_dir:
        updates["output_dir"] = args.output_dir
    if updates:
        settings = settings.model_copy(update=updates)

    try:
        if args.dry_run:
            report = run_calibration(
                settings, dry_run=True, code_revision=args.code_revision,
            )
        else:
            if not args.allow_paid_api:
                parser.error("真实调用需要项目负责人授权并显式传入 --allow-paid-api")
            if not os.environ.get("DEEPSEEK_API_KEY"):
                parser.error("缺少 DEEPSEEK_API_KEY")
            generator = DeepSeekClient(
                settings.generator.model_id, settings.generator.parameters, allow_paid_api=True,
            )
            reviewer = DeepSeekClient(
                settings.reviewer.model_id, settings.reviewer.parameters, allow_paid_api=True,
            )
            try:
                report = run_calibration(
                    settings,
                    generator_client=generator,
                    reviewer_client=reviewer,
                    code_revision=args.code_revision,
                )
            finally:
                generator.close()
                reviewer.close()
    except ValueError as error:
        parser.error(f"校准运行失败：{error}")

    print(json.dumps({
        "run_id": report.run_id,
        "output_dir": report.output_dir.as_posix(),
        "summary": (report.output_dir / "summary.md").as_posix(),
        "dry_run": report.dry_run,
        "cases": [result.case_id for result in report.results],
        "requests": report.requests,
        "matched": report.matched,
        "mismatched": report.mismatched,
        "technical_errors": report.technical_errors,
        "stopped_reason": report.stopped_reason,
    }, ensure_ascii=False))
    return 1 if report.technical_errors or report.stopped_reason else 0


if __name__ == "__main__":
    raise SystemExit(main())
