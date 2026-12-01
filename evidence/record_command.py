"""Run a real command and retain its output, time, and exit status."""
import argparse
import datetime
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument("--cwd", required=True)
parser.add_argument("--out", required=True)
parser.add_argument("command", nargs=argparse.REMAINDER)
args = parser.parse_args()
command = args.command[1:] if args.command[:1] == ["--"] else args.command
started = datetime.datetime.now(datetime.timezone.utc).isoformat()
result = subprocess.run(command, cwd=args.cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
record = {"command": command, "cwd": str(Path(args.cwd).resolve()), "started_utc": started,
          "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
          "exit_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
destination = Path(args.out)
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(record, indent=2, ensure_ascii=False))
sys.exit(result.returncode)
