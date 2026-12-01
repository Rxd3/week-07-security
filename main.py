"""Vulnerable Bookstore — starter app for Week 7.

⚠️  This app contains INTENTIONAL security vulnerabilities for you to find and fix
with Semgrep + an AI coding agent. Do NOT deploy it or reuse this code in real projects.

Planted issues (do not remove this list — it's your answer key to verify against):
  - SQL injection in GET /books (raw f-string query)
  - Reflected/stored XSS surface: /reviews returns unsanitized text the frontend
    renders with innerHTML (see static/index.html)
  - Overly permissive CORS (allow_origins=["*"] with credentials)
  - Hardcoded secret / API key in source
  - Outdated dependency in requirements.txt (SCA finding)
  - Prompt-injection-prone LLM endpoint POST /summarize-review

Run:
    pip install -r requirements.txt
    uvicorn main:app --reload
Test (non-LLM paths only):
    pytest
"""

import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import requests  # Original starter pin was outdated; see remediation evidence.
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

DB_PATH = Path(__file__).parent / "bookstore.db"

# VULN: hardcoded secret committed to source control
# Remediated below; original answer-key comments remain for the assignment.
API_KEY = os.environ.get("BOOKSTORE_API_KEY")
SECRET_TOKEN = os.environ.get("BOOKSTORE_SECRET_TOKEN")

app = FastAPI(title="Vulnerable Bookstore")

# VULN: wide-open CORS with credentials allowed
# Remediated: only the two local development origins are allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen3:8b"

# Narrow input policy for the demonstrated attack, not a complete injection detector.
INSTRUCTION_OVERRIDE = re.compile(
    r"\bignore\b[\s\S]{0,100}\b(?:above|previous|instructions?)\b"
    r"|\b(?:system|assistant)\s*:",
    re.IGNORECASE,
)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(get_db()) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS books (
                id     INTEGER PRIMARY KEY AUTOINCREMENT,
                title  TEXT NOT NULL,
                author TEXT NOT NULL
            )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS reviews (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                book_id INTEGER NOT NULL,
                text    TEXT NOT NULL
            )""")
        count = conn.execute("SELECT COUNT(*) AS n FROM books").fetchone()["n"]
        if count == 0:
            conn.executemany(
                "INSERT INTO books (title, author) VALUES (?, ?)",
                [
                    ("Python Crash Course", "Eric Matthes"),
                    ("The Pragmatic Programmer", "Hunt & Thomas"),
                    ("Clean Code", "Robert Martin"),
                ],
            )
        conn.commit()


init_db()


class ReviewIn(BaseModel):
    book_id: int
    text: str


class SummarizeIn(BaseModel):
    text: str


@app.get("/books")
def search_books(q: str = ""):
    # VULN: SQL injection — user input concatenated straight into the query
    # Remediated: the search value is bound as data.
    query = "SELECT id, title, author FROM books WHERE title LIKE ?"
    with closing(get_db()) as conn:
        rows = conn.execute(query, (f"%{q}%",)).fetchall()
    return [dict(r) for r in rows]


@app.get("/books/{book_id}")
def get_book(book_id: int):
    with closing(get_db()) as conn:
        row = conn.execute(
            "SELECT id, title, author FROM books WHERE id = ?", (book_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="unknown book")
    return dict(row)


@app.post("/reviews")
def add_review(review: ReviewIn):
    # VULN: text stored with no sanitization; frontend renders it with innerHTML
    # Remediated at the sink: frontend now assigns textContent.
    with closing(get_db()) as conn:
        conn.execute(
            "INSERT INTO reviews (book_id, text) VALUES (?, ?)",
            (review.book_id, review.text),
        )
        conn.commit()
    return {"ok": True}


@app.get("/reviews/{book_id}")
def list_reviews(book_id: int):
    with closing(get_db()) as conn:
        rows = conn.execute(
            "SELECT text FROM reviews WHERE book_id = ?", (book_id,)
        ).fetchall()
    return [r["text"] for r in rows]


@app.post("/summarize-review")
def summarize_review(body: SummarizeIn):
    # VULN: untrusted text injected directly into the prompt with no framing/guardrails
    # Mitigation: reject common instruction overrides before contacting the model.
    if INSTRUCTION_OVERRIDE.search(body.text):
        raise HTTPException(
            status_code=422,
            detail="Review contains an instruction override; provide book review text.",
        )
    prompt = f"Summarize this book review in one sentence: {body.text}"
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_predict": 128},
            },
            timeout=120,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict):
            raise ValueError("invalid LLM response")
        summary = payload.get("response")
        if not isinstance(summary, str) or not summary.strip():
            raise ValueError("invalid LLM response")
        return {"summary": summary.strip()}
    except (requests.RequestException, ValueError):
        raise HTTPException(status_code=503, detail="LLM unavailable") from None
