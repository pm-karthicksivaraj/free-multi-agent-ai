#!/usr/bin/env python
"""
patch_lessons_semantic_all.py

Does TWO things in one run:

1) In all relevant *_node.py files (and core nodes) it replaces:

    from lessons_manager import load_lessons
    lessons = load_lessons(domain)

   with:

    from memory.vector_store import load_lessons_semantic
    lessons = load_lessons_semantic(domain=domain, request=request, top_k=6)

   It is conservative:
   - Only touches files that import load_lessons
   - Only rewrites simple load_lessons(...) calls where the only
     argument is a domain-like expression.

2) In main.py it inserts a one-time lessons vector sync:

    try:
        from memory.vector_store import get_store
        for _domain in ["flutter", "backend", "devops", "data_engineering"]:
            get_store().sync_from_file(_domain)
    except Exception:
        pass

   This block goes inside main(), immediately after:

       if not startup_check():
           sys.exit(1)
"""

from __future__ import annotations

import os
import re
from typing import Dict, Optional

ROOT   = "."
TARGET_MAIN = os.path.join(ROOT, "main.py")

# Files to scan: all *_node.py plus key pipeline nodes by name
NODE_NAME_HINTS = {
    "coder_node.py",
    "planner_node.py",
    "architect_node.py",
    "review_node.py",
}

# Regexes for lesson patch
IMPORT_PATTERN = re.compile(
    r"from\s+lessons_manager\s+import\s+load_lessons"
)
CALL_PATTERN = re.compile(
    r"load_lessons\s*\(([^)]*)\)"
)

# Sync block for main.py
SYNC_BLOCK = """
    # One-time semantic lessons sync (ChromaDB) at startup
    try:
        from memory.vector_store import get_store
        # Adjust domains if you have others
        for _domain in ["flutter", "backend", "devops", "data_engineering"]:
            get_store().sync_from_file(_domain)
    except Exception:
        pass

""".rstrip("\n")


def should_consider_node(path: str) -> bool:
    fname = os.path.basename(path)
    if fname in NODE_NAME_HINTS:
        return True
    if fname.endswith("_node.py"):
        return True
    return False


def patch_node_file(path: str) -> str | None:
    """
    Patch a single node file:
      - Import swap
      - load_lessons(...) call swap
    Return new text if changed, else None.
    """
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return None

    if "load_lessons" not in text:
        return None

    original = text
    changed = False

    # 1) Import swap
    if IMPORT_PATTERN.search(text):
        text = IMPORT_PATTERN.sub(
            "from memory.vector_store import load_lessons_semantic", text
        )
        changed = True

    # 2) Call swap: load_lessons(domain) → load_lessons_semantic(...)
    def repl(m: re.Match) -> str:
        args = m.group(1).strip()
        # Very conservative: only replace if it's a simple domain expression
        simple_args = {
            "domain",
            "state.get(\"domain\")",
            "state.get('domain')",
            "state.get(\"project_type\")",
            "state.get('project_type')",
        }
        if args in simple_args:
            return f"load_lessons_semantic(domain={args}, request=request, top_k=6)"
        return m.group(0)

    text2, n_calls = CALL_PATTERN.subn(repl, text)
    if n_calls:
        changed = True
        text = text2

    return text if changed and text != original else None


def patch_main_text(text: str) -> Optional[str]:
    """
    Insert SYNC_BLOCK into main.py after:

        if not startup_check():
            sys.exit(1)
    """
    marker = "    if not startup_check():\n        sys.exit(1)\n"
    idx = text.find(marker)
    if idx == -1:
        return None

    # Avoid double-insert
    if "get_store().sync_from_file(" in text:
        return None

    insert_pos = idx + len(marker)
    patched = text[:insert_pos] + "\n" + SYNC_BLOCK + "\n" + text[insert_pos:]
    return patched


def main() -> None:
    patches: Dict[str, str] = {}

    # 1) Patch node files
    for root, dirs, files in os.walk(ROOT):
        if any(x in root for x in (".venv", "venv", "__pycache__", ".git")):
            continue
        for fname in files:
            if not fname.endswith(".py"):
                continue
            path = os.path.join(root, fname)
            if not should_consider_node(path):
                continue
            patched = patch_node_file(path)
            if patched is not None:
                patches[path] = patched

    # 2) Patch main.py
    if os.path.exists(TARGET_MAIN):
        with open(TARGET_MAIN, encoding="utf-8") as f:
            main_text = f.read()
        patched_main = patch_main_text(main_text)
        if patched_main is not None:
            patches[TARGET_MAIN] = patched_main
    else:
        print(f"[INFO] main.py not found at {TARGET_MAIN} — skipping main sync patch.")

    if not patches:
        print("No files needed patching (either nothing to change or already patched).")
        return

    print("\nThe following files will be updated:")
    for p in sorted(patches.keys()):
        print(f"  - {p}")

    print("\nPreview of the sync block added to main.py (if applicable):")
    print("---- SYNC BLOCK START ----")
    print(SYNC_BLOCK)
    print("---- SYNC BLOCK END ----\n")

    confirm = input("Apply ALL these changes? [y/N]: ").strip().lower() or "n"
    if confirm != "y":
        print("Aborted. No files were modified.")
        return

    for path, new_text in patches.items():
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
        print(f"Patched: {path}")

    print("\nDone. Next steps:")
    print("  1) git diff  # review changes")
    print("  2) Restart your pipeline")
    print("  3) Ensure Ollama embeddings + ChromaDB are running (optional, it will fallback if not).")


if __name__ == "__main__":
    main()
