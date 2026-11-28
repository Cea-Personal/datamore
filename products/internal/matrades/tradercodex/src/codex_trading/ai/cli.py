import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from codex_trading.ai.server import configured_adapter
from codex_trading.ai.workflows import WorkflowSchedule, build_report, write_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only market/portfolio research reports")
    parser.add_argument("--config", type=Path, default=Path("config/read-bridge.example.json"))
    parser.add_argument("--schedules", type=Path, default=Path("config/research-workflows.json"))
    parser.add_argument("--workflow")
    parser.add_argument("--next-runs", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("research/output/ai-reports"))
    args = parser.parse_args()
    try:
        now = datetime.now(UTC)
        jobs = tuple(
            WorkflowSchedule.model_validate(v) for v in json.loads(args.schedules.read_text())
        )
        if args.next_runs:
            print(
                json.dumps(
                    [
                        {
                            "workflow": j.workflow_id,
                            "timezone": j.timezone,
                            "enabled": j.enabled,
                            "next_utc": j.next_run(now).isoformat(),
                        }
                        for j in jobs
                    ]
                )
            )
        else:
            job = next(j for j in jobs if j.workflow_id == args.workflow)
            report = build_report(configured_adapter(args.config), job.workflow_id, now)
            if "research" not in args.output.resolve().parts:
                raise ValueError("AI reports must stay in research output")
            directory = write_report(report, args.output)
            print(json.dumps({"status": report.status, "report": str(directory)}))
        return 0
    except Exception:
        print('{"error":"RESEARCH_INPUT_OR_WORKFLOW_UNAVAILABLE"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
