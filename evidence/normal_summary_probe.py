"""Verify that the mitigated endpoint still calls the installed local model."""
import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import main

text = "This book explains Python clearly and has useful exercises for beginners."
response = TestClient(main.app).post("/summarize-review", json={"text": text})
record = {"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "model": main.OLLAMA_MODEL, "text": text, "status_code": response.status_code, "response": response.json()}
Path(sys.argv[1]).write_text(json.dumps(record, indent=2), encoding="utf-8")
print(json.dumps(record))
