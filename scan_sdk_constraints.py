#!/usr/bin/env python3
"""
scan_sdk_constraints.py
Searches all files under the current project for sdk: '>=3.3.0 <4.0.0'.
Run: python scan_sdk_constraints.py
"""

import os
import re

ROOT = os.path.dirname(os.path.abspath(__file__))
pattern = re.compile(r"sdk:\s*['\"]>=3\.3\.0\s*<4\.0\.0['\"]")

hits = []

for dirpath, dirnames, filenames in os.walk(ROOT):
    # Skip virtualenvs and build dirs
    if any(skip in dirpath for skip in ["/venv", "/.venv", "/build", "/.dart_tool", "/.git"]):
        continue
    for fname in filenames:
        if not fname.endswith((".yaml", ".yml", ".py", ".txt", ".md")):
            continue
        fpath = os.path.join(dirpath, fname)
        try:
            with open(fpath, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception:
            continue
        for m in pattern.finditer(text):
            line_no = text[:m.start()].count("\n") + 1
            hits.append((fpath, line_no, m.group(0)))

if not hits:
    print("No occurrences of sdk: '>=3.3.0 <4.0.0' found anywhere.")
else:
    print("Found sdk: '>=3.3.0 <4.0.0' in:\n")
    for path, line, snippet in hits:
        print(f"- {path} : line {line} : {snippet}")