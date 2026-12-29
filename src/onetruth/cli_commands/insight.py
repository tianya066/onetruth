"""洞察与效率：预测、日志、数据构造、评审、智能回归、SkillOpt。

由 cli.py 拆分而来，行为与拆分前一致。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ..store import read_json, write_json
from ..trace import load_cases


def cmd_predict(args) -> int:
    from ..insight.predict import load_history, predict
    from ..insight.predict import render as render_predict
    from ..store import find_project

    root = find_project()
    if root is None:
        print(
            "当前目录不在 OTT 项目内：缺陷预测需要历史运行记录。"
            "先 ott init demo 并至少跑一次。",
            file=sys.stderr,
        )
        return 2
    history = load_history(root)
    items = predict(history, load_cases(root))
    if args.json:
        print(json.dumps([i.as_dict() for i in items], ensure_ascii=False, indent=2))
        return 0
    print(render_predict(items, top=args.top))
    return 0

def cmd_logs(args) -> int:
    from ..insight.logs import analyse_file
    from ..insight.logs import render as render_logs

    path = Path(args.file)
    if not path.is_file():
        print(f"日志文件不存在：{path}", file=sys.stderr)
        return 2
    baseline = Path(args.baseline) if args.baseline else None
    result = analyse_file(path, baseline)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_logs(result))
    high = [a for a in result["anomalies"] if a["severity"] == "high"]
    if args.strict and high:
        return 1
    return 0

def cmd_data(args) -> int:
    from ..data_factory import FieldSpec, generate
    from ..data_factory import render as render_data

    if args.spec:
        spec_path = Path(args.spec)
        if not spec_path.is_file():
            print(f"字段定义不存在：{spec_path}", file=sys.stderr)
            return 2
        raw = read_json(spec_path, {"fields": []}).get("fields", [])
    else:
        raw = [
            {"name": "email", "type": "email"},
            {"name": "phone", "type": "phone"},
            {"name": "nickname", "type": "string", "min_length": 1, "max_length": 20},
        ]

    specs = [FieldSpec.from_dict(item) for item in raw]
    result = generate(specs, count=args.count, seed=args.seed)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render_data(result))
    if args.out:
        write_json(Path(args.out), result)
        if not args.json:
            print(f"\n已写入：{args.out}")
    return 0

def cmd_review(args) -> int:
    from ..review import enrich_with_ai, review_file
    from ..review import render as render_review

    path = Path(args.file)
    if not path.is_file():
        print(f"文件不存在：{path}", file=sys.stderr)
        return 2
    result = review_file(path, args.kind)
    if args.ai:
        from ..llm import LLM

        text = path.read_text(encoding="utf-8", errors="replace")
        result = enrich_with_ai(result, text, LLM())
    if args.json:
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_review(result))
    high = [f for f in result.findings if f.severity == "high"]
    if args.strict and high:
        return 1
    return 0

def cmd_regress(args) -> int:
    from ..insight.predict import load_history
    from ..regression import load_cases as load_regression_cases
    from ..regression import recommend
    from ..regression import render as render_regress
    from ..store import find_project

    root = find_project()
    if root is None:
        print("当前目录不在 OTT 项目内：先 ott init demo 或用 --path 指定项目。", file=sys.stderr)
        return 2
    changed = [c for c in (args.changed or []) if c]
    if not changed:
        print("缺少 --changed（逗号分隔的变更文件路径）。", file=sys.stderr)
        return 2
    plan = recommend(
        load_regression_cases(root),
        changed,
        load_history(root),
        top_risk=args.top_risk,
    )
    if args.json:
        print(json.dumps(plan.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(render_regress(plan))
    return 0

def cmd_skillopt(args) -> int:
    from ..llm import LLM
    from ..skillopt import optimize
    from ..skillopt import render as render_skillopt

    llm = None if args.no_ai else LLM()
    report = optimize(args.name, llm=llm, apply=args.apply)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(render_skillopt(report))
    if not report.get("accepted") and report.get("reason", "").startswith("找不到"):
        return 2
    return 0
