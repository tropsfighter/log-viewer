"""Read a text log file, optionally filter by substring, return last max_lines with 1-based line numbers."""

from typing import Optional


def read_log_tail(file_path: str, max_lines: int, query: Optional[str] = None) -> dict:
    with open(file_path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    lines = raw.splitlines()

    total_lines = len(lines)
    indexed = [{"n": i + 1, "text": text} for i, text in enumerate(lines)]

    if query and query.strip():
        q = query.strip().lower()
        indexed = [row for row in indexed if q in row["text"].lower()]

    tail = indexed[-max_lines:]
    return {
        "totalLines": total_lines,
        "returned": len(tail),
        "lines": tail,
    }
