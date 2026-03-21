# engines/content_engine/reviewer.py
from __future__ import annotations

import re
from typing import Any


def _normalize_line_endings(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _collapse_excess_blank_lines(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def _strip_trailing_spaces(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.splitlines())


def _dedupe_adjacent_lines(text: str) -> str:
    out = []
    prev = None
    for line in text.splitlines():
        key = line.strip()
        if key and prev == key:
            continue
        out.append(line)
        prev = key if key else None
    return "\n".join(out)


def _fix_heading_spacing(text: str) -> str:
    lines = text.splitlines()
    out = []

    for i, line in enumerate(lines):
        if re.match(r"^#{1,6}\S", line):
            line = re.sub(r"^(#{1,6})(\S)", r"\1 \2", line)

        if out and re.match(r"^#{1,6} ", line) and out[-1].strip():
            out.append("")
        out.append(line)

    return "\n".join(out)


def _dedupe_adjacent_sections(text: str) -> str:
    lines = text.splitlines()
    out = []
    prev_heading = None

    for line in lines:
        if re.match(r"^#{1,6} ", line.strip()):
            heading = line.strip().lower()
            if heading == prev_heading:
                continue
            prev_heading = heading
        out.append(line)

    return "\n".join(out)


def _standardize_bullets(text: str) -> str:
    fixed = []
    for line in text.splitlines():
        s = line.lstrip()
        indent = line[: len(line) - len(s)]
        if re.match(r"^[*•]\s+", s):
            s = re.sub(r"^[*•]\s+", "- ", s)
        fixed.append(indent + s)
    return "\n".join(fixed)


def _remove_placeholder_lines(text: str) -> tuple[str, list[str]]:
    removed = []
    kept = []

    bad_markers = (
        "tbd",
        "todo",
        "lorem ipsum",
        "to be finalized",
        "coming soon",
        "insert here",
    )

    for line in text.splitlines():
        low = line.strip().lower()
        if low and any(marker in low for marker in bad_markers):
            removed.append(line)
            continue
        kept.append(line)

    return "\n".join(kept), removed


def _ensure_title(text: str, request: str) -> tuple[str, bool]:
    stripped = text.lstrip()
    if stripped.startswith("# "):
        return text, False

    title = request.strip() or "Generated Content"
    title = re.sub(r"\s+", " ", title).strip()
    if len(title) > 80:
        title = title[:77].rstrip() + "..."
    return f"# {title}\n\n{text.lstrip()}", True


def _score_content(text: str) -> int:
    score = 5

    if "# " in text:
        score += 1
    if text.count("\n## ") >= 2:
        score += 1
    if "|" in text and "---|" in text:
        score += 1
    if len(text.split()) >= 120:
        score += 1
    if "TODO" not in text and "TBD" not in text:
        score += 1

    return max(1, min(score, 10))


def review_content(content: str, request: str, profile: Any | None = None) -> dict:
    original = content or ""
    text = original

    applied = []

    text = _normalize_line_endings(text)
    text = _strip_trailing_spaces(text)

    new_text = _fix_heading_spacing(text)
    if new_text != text:
        applied.append("fixed_heading_spacing")
    text = new_text

    new_text = _standardize_bullets(text)
    if new_text != text:
        applied.append("standardized_bullets")
    text = new_text

    new_text, removed = _remove_placeholder_lines(text)
    if new_text != text:
        applied.append("removed_placeholders")
    text = new_text

    new_text = _dedupe_adjacent_lines(text)
    if new_text != text:
        applied.append("deduped_adjacent_lines")
    text = new_text

    new_text = _dedupe_adjacent_sections(text)
    if new_text != text:
        applied.append("deduped_adjacent_headings")
    text = new_text

    new_text, title_added = _ensure_title(text, request)
    if title_added:
        applied.append("added_title")
    text = new_text

    new_text = _collapse_excess_blank_lines(text)
    if new_text != text:
        applied.append("collapsed_blank_lines")
    text = new_text

    score = _score_content(text)

    review_notes = []
    if applied:
        review_notes.append("Applied: " + ", ".join(applied))
    if removed:
        review_notes.append(f"Removed {len(removed)} placeholder line(s).")
    if not review_notes:
        review_notes.append("No structural cleanup needed.")

    return {
        "content": text,
        "quality_score": score,
        "applied_fixes": applied,
        "removed_lines": removed,
        "review_notes": " ".join(review_notes),
    }
