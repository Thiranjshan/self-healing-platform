"""One synthetic advisory invocation; never prints credentials or mutates services."""
import argparse
import json
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default="shp-deployer")
    parser.add_argument("--list-models", action="store_true")
    args = parser.parse_args()
    cli = ["aws", "--profile", args.profile, "--region", "ap-southeast-2", "--no-cli-pager"]
    identity = json.loads(subprocess.check_output(cli + ["sts", "get-caller-identity"], text=True))
    if identity["Account"] != "211902758103":
        raise SystemExit("Wrong AWS account; no invocation sent.")
    payload = {"cause": "unknown", "evidence": {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "services": {"api": {"running": 2, "desired": 2, "rollout": "COMPLETED"},
                     "worker": {"running": 1, "desired": 1, "rollout": "COMPLETED"}},
        "queues": {"orders": {"visible": 2, "in_flight": 1}, "dlq": {"visible": 0, "in_flight": 0}},
        "api_errors": [], "worker_errors": []}}
    if args.list_models:
        payload = {"mode": "list_models"}
    with tempfile.TemporaryDirectory(prefix="shp-investigator-") as directory:
        source = Path(directory) / "input.json"
        target = Path(directory) / "output.json"
        source.write_text(json.dumps(payload), encoding="utf-8")
        metadata = json.loads(subprocess.check_output(cli + ["lambda", "invoke",
            "--function-name", "shp-dev-investigator", "--payload", "fileb://" + str(source),
            str(target)], text=True))
        if metadata.get("FunctionError"):
            raise SystemExit("Lambda execution failed; review function configuration.")
        report = json.loads(target.read_text(encoding="utf-8"))
    print(json.dumps(report, indent=2))
    if args.list_models:
        if report.get("status") != "models":
            raise SystemExit("Model discovery failed.")
        return
    if report.get("status") != "advisory" or report.get("action") != "escalate" or not report.get("human_review_required"):
        raise SystemExit("No validated advice returned. Check model access, key, quota and permissions.")
    print("PASS: Gemini advisory returned; no AWS service changes requested.")


if __name__ == "__main__":
    main()
