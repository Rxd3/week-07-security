"""Local-only SQL injection verification against the actual FastAPI endpoint."""
import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import main

client = TestClient(main.app)
results = []
for query in ["Python", "no-such-title", "no-such-title' OR 1=1 --"]:
    response = client.get("/books", params={"q": query})
    results.append({"query": query, "status_code": response.status_code, "response": response.json()})
Path(sys.argv[1]).write_text(json.dumps({"utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "results": results}, indent=2), encoding="utf-8")
print(json.dumps(results))
