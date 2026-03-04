#!/usr/bin/env python3
"""Build a single JSON code-block index from curated WWDC25 source files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PACK_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = PACK_ROOT / "dataset" / "wwdc25"

SWIFT_EXT = ".swift"
OBJC_EXTS = {".m", ".mm"}
TARGET_EXTS = {SWIFT_EXT, ".m", ".mm"}

SWIFT_TYPE_RE = re.compile(
    r"^\s*(?:@\w+(?:\([^)]*\))?\s*)*"
    r"(?:(?:public|internal|private|fileprivate|open|final|indirect|"
    r"convenience|required|override|static|class|mutating|nonmutating|"
    r"distributed|prefix|postfix|infix|isolated)\s+)*"
    r"(class|struct|enum|protocol|extension|actor)\s+([A-Za-z_]\w*)"
)
SWIFT_FUNC_RE = re.compile(
    r"^\s*(?:@\w+(?:\([^)]*\))?\s*)*"
    r"(?:(?:public|internal|private|fileprivate|open|final|static|class|"
    r"mutating|nonmutating|override|convenience|required|distributed|"
    r"async|throws|rethrows)\s+)*func\s+([A-Za-z_]\w*)"
)
SWIFT_INIT_RE = re.compile(
    r"^\s*(?:@\w+(?:\([^)]*\))?\s*)*"
    r"(?:(?:public|internal|private|fileprivate|required|convenience|override)\s+)*"
    r"init(?:\?|!)?\s*\("
)

OBJC_INTERFACE_RE = re.compile(r"^\s*@interface\s+([A-Za-z_]\w*)")
OBJC_IMPLEMENTATION_RE = re.compile(r"^\s*@implementation\s+([A-Za-z_]\w*)")
OBJC_PROTOCOL_RE = re.compile(r"^\s*@protocol\s+([A-Za-z_]\w*)")
OBJC_METHOD_RE = re.compile(r"^\s*[-+]\s*\([^)]*\)\s*([A-Za-z_]\w*)")


@dataclass(frozen=True)
class ProjectRef:
    index: int
    title: str
    project_url: str


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Scan curated projects for .swift/.m/.mm files and build a "
            "single code blocks index JSON for LLM workflows."
        )
    )
    parser.add_argument(
        "--project-map",
        default=str(DATASET_ROOT / "project_to_source_map.json"),
        help="Path to project mapping JSON (sourceDir or extractDir).",
    )
    parser.add_argument(
        "--output",
        default=str(DATASET_ROOT / "code_blocks_index.json"),
        help="Output JSON path.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=max(4, os.cpu_count() or 4),
        help="Concurrent worker count for file parsing.",
    )
    parser.add_argument(
        "--max-preview-chars",
        type=int,
        default=180,
        help="Max chars kept for block signature preview.",
    )
    return parser.parse_args()


def normalize_spaces(text: str) -> str:
    return " ".join(text.strip().split())


def detect_language(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == SWIFT_EXT:
        return "swift"
    if ext in OBJC_EXTS:
        return "objective-c"
    return "unknown"


def read_project_map(path: Path) -> tuple[dict[Path, list[ProjectRef]], list[dict[str, Any]]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    by_root_dir: dict[Path, list[ProjectRef]] = {}
    cleaned_project_rows: list[dict[str, Any]] = []
    for item in payload:
        root_dir = item.get("sourceDir") or item.get("extractDir")
        if not root_dir:
            continue
        root_path = Path(root_dir).resolve()
        pref = ProjectRef(
            index=int(item.get("index")),
            title=str(item.get("title", "")),
            project_url=str(item.get("projectUrl", "")),
        )
        by_root_dir.setdefault(root_path, []).append(pref)
        cleaned_project_rows.append(
            {
                "index": pref.index,
                "title": pref.title,
                "projectUrl": pref.project_url,
                "sourceDir": str(root_path),
            }
        )
    return by_root_dir, cleaned_project_rows


def list_code_files(root_dirs: list[Path]) -> list[Path]:
    files: list[Path] = []
    for root in root_dirs:
        for dirpath, dirnames, filenames in os.walk(root):
            # Keep scan quick and clean.
            dirnames[:] = [d for d in dirnames if d not in {".git", ".svn", "node_modules", "Pods"}]
            for filename in filenames:
                ext = Path(filename).suffix.lower()
                if ext in TARGET_EXTS:
                    files.append(Path(dirpath) / filename)
    return files


def extract_swift_blocks(lines: list[str], max_preview_chars: int) -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        m_type = SWIFT_TYPE_RE.match(line)
        if m_type:
            decls.append(
                {
                    "kind": m_type.group(1),
                    "name": m_type.group(2),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
            continue
        m_func = SWIFT_FUNC_RE.match(line)
        if m_func:
            decls.append(
                {
                    "kind": "func",
                    "name": m_func.group(1),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
            continue
        if SWIFT_INIT_RE.match(line):
            decls.append(
                {
                    "kind": "init",
                    "name": "init",
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
    return decls


def extract_objc_blocks(lines: list[str], max_preview_chars: int) -> list[dict[str, Any]]:
    decls: list[dict[str, Any]] = []
    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        m_iface = OBJC_INTERFACE_RE.match(line)
        if m_iface:
            decls.append(
                {
                    "kind": "interface",
                    "name": m_iface.group(1),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
            continue
        m_impl = OBJC_IMPLEMENTATION_RE.match(line)
        if m_impl:
            decls.append(
                {
                    "kind": "implementation",
                    "name": m_impl.group(1),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
            continue
        m_proto = OBJC_PROTOCOL_RE.match(line)
        if m_proto:
            decls.append(
                {
                    "kind": "protocol",
                    "name": m_proto.group(1),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
            continue
        m_method = OBJC_METHOD_RE.match(line)
        if m_method:
            decls.append(
                {
                    "kind": "method",
                    "name": m_method.group(1),
                    "startLine": i,
                    "signature": normalize_spaces(line)[:max_preview_chars],
                }
            )
    return decls


def build_blocks(
    lines: list[str], language: str, max_preview_chars: int
) -> list[dict[str, Any]]:
    if language == "swift":
        decls = extract_swift_blocks(lines, max_preview_chars)
    elif language == "objective-c":
        decls = extract_objc_blocks(lines, max_preview_chars)
    else:
        decls = []

    if not decls:
        if not lines:
            return []
        return [
            {
                "kind": "file",
                "name": "",
                "startLine": 1,
                "endLine": len(lines),
                "lineSpan": len(lines),
                "signature": "",
            }
        ]

    for idx, decl in enumerate(decls):
        end_line = len(lines) if idx == len(decls) - 1 else decls[idx + 1]["startLine"] - 1
        if end_line < decl["startLine"]:
            end_line = decl["startLine"]
        decl["endLine"] = end_line
        decl["lineSpan"] = end_line - decl["startLine"] + 1
    return decls


def parse_file(
    file_path: Path,
    repo_root: Path,
    root_to_projects: dict[Path, list[ProjectRef]],
    max_preview_chars: int,
) -> dict[str, Any]:
    file_bytes = file_path.read_bytes()
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = file_bytes.decode("utf-8", errors="ignore")
    lines = text.splitlines()

    language = detect_language(file_path)
    blocks = build_blocks(lines, language, max_preview_chars)

    source_dir = None
    project_refs: list[ProjectRef] = []
    for maybe_root, refs in root_to_projects.items():
        try:
            file_path.relative_to(maybe_root)
            source_dir = maybe_root
            project_refs = refs
            break
        except ValueError:
            continue

    rel_path = str(file_path.relative_to(repo_root))
    rel_source = str(source_dir.relative_to(repo_root)) if source_dir else None
    sha256 = hashlib.sha256(file_bytes).hexdigest()

    return {
        "path": rel_path,
        "sourceDir": rel_source,
        "language": language,
        "bytes": len(file_bytes),
        "lineCount": len(lines),
        "sha256": sha256,
        "projectRefs": [
            {"index": ref.index, "title": ref.title, "projectUrl": ref.project_url}
            for ref in sorted(project_refs, key=lambda r: r.index)
        ],
        "blockCount": len(blocks),
        "blocks": blocks,
    }


def main() -> int:
    args = parse_args()
    repo_root = Path.cwd().resolve()
    project_map_path = Path(args.project_map).resolve()
    output_path = Path(args.output).resolve()

    if not project_map_path.exists():
        raise SystemExit(f"project map not found: {project_map_path}")

    root_to_projects, project_rows = read_project_map(project_map_path)
    if not root_to_projects:
        raise SystemExit("no source/extract directories found in project map")

    root_dirs = sorted(root_to_projects.keys())
    code_files = sorted(list_code_files(root_dirs))

    files: list[dict[str, Any]] = []
    workers = max(1, args.workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(
                parse_file, path, repo_root, root_to_projects, args.max_preview_chars
            )
            for path in code_files
        ]
        for fut in as_completed(futures):
            files.append(fut.result())

    files.sort(key=lambda item: item["path"])

    total_lines = sum(item["lineCount"] for item in files)
    language_counts: dict[str, int] = {}
    for item in files:
        language_counts[item["language"]] = language_counts.get(item["language"], 0) + 1

    result = {
        "generatedAtUTC": now_utc_iso(),
        "projectMapPath": str(project_map_path.relative_to(repo_root)),
        "summary": {
            "projectCount": len(project_rows),
            "uniqueSourceDirCount": len(root_dirs),
            "fileCount": len(files),
            "totalLineCount": total_lines,
            "languageFileCounts": language_counts,
        },
        "projects": sorted(project_rows, key=lambda x: x["index"]),
        "files": files,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, ensure_ascii=True), encoding="utf-8")

    print(f"project_count: {len(project_rows)}")
    print(f"unique_source_dirs: {len(root_dirs)}")
    print(f"file_count: {len(files)}")
    print(f"total_line_count: {total_lines}")
    print(f"output: {output_path.relative_to(repo_root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
