# engines/content_engine/smoke_test.py
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from typing import Optional

from .entry import run_content_engine


@dataclass
class MockProfile:
    project_type: str = "content"
    label: str = "Marketing Strategy"
    language: str = "markdown"
    framework: str = "content"
    package_name: str = "smoke_test_content"
    model_name: str = "mistral:7b"
    output_format: Optional[str] = "excel_ready_table"


def main() -> None:
    request = (
        "Full-year marketing plan for Me Trang Coffee with GT and MT strategy, "
        "budget allocation and KPIs in Excel-ready table format"
    )

    profile = MockProfile()

    with tempfile.TemporaryDirectory() as tmpdir:
        result = run_content_engine(
            request=request,
            mode="new",
            output_dir=tmpdir,
            profile=profile,
            pipeline="content_engine",
        )

        print("\n=== RESULT ===")
        print(json.dumps(result, indent=2, ensure_ascii=False))

        output_md = os.path.join(tmpdir, "content_output.md")
        output_meta = os.path.join(tmpdir, "content_meta.json")

        print("\n=== FILE CHECK ===")
        print("content_output.md exists:", os.path.exists(output_md))
        print("content_meta.json exists:", os.path.exists(output_meta))

        if os.path.exists(output_md):
            with open(output_md, "r", encoding="utf-8") as f:
                preview = f.read(1000)
            print("\n=== MARKDOWN PREVIEW ===")
            print(preview)

        if os.path.exists(output_meta):
            with open(output_meta, "r", encoding="utf-8") as f:
                meta = json.load(f)
            print("\n=== META PREVIEW ===")
            print(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
