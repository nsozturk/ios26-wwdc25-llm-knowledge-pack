#!/usr/bin/env python3
"""Convert WWDC25 HTML entries into LLM-friendly JSON and Markdown outputs.

Note: Apple docs HTML snapshots are JavaScript shells. This converter uses the
paired project JSON payloads as authoritative content and emits per-project:
- llm_json/<slug>.json
- markdown/<slug>.md
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DOCS_BASE = "https://developer.apple.com"
PACK_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = PACK_ROOT / "dataset" / "wwdc25"


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def normalize_spaces(text: str) -> str:
    return " ".join(text.split()).strip()


def abs_url(url: str | None) -> str | None:
    if not url:
        return None
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if url.startswith("/"):
        return f"{DOCS_BASE}{url}"
    return url


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Generate LLM-friendly JSON and Markdown from project_html + "
            "project_json pairs."
        )
    )
    parser.add_argument("--html-dir", default=str(DATASET_ROOT / "project_html"), help="Input HTML directory.")
    parser.add_argument("--json-dir", default=str(DATASET_ROOT / "project_json"), help="Input project JSON directory.")
    parser.add_argument("--out-json-dir", default=str(DATASET_ROOT / "llm_json"), help="Output JSON directory.")
    parser.add_argument("--out-md-dir", default=str(DATASET_ROOT / "markdown"), help="Output Markdown directory.")
    parser.add_argument(
        "--manifest",
        default=str(DATASET_ROOT / "llm_conversion_manifest.json"),
        help="Output manifest JSON path.",
    )
    return parser.parse_args()


def ref_label(token: dict[str, Any], references: dict[str, Any]) -> str:
    if token.get("overridingTitle"):
        return str(token["overridingTitle"])
    ident = token.get("identifier")
    ref = references.get(ident or "", {})
    if ref.get("title"):
        return str(ref["title"])
    if isinstance(ident, str):
        tail = ident.rstrip("/").split("/")[-1]
        return tail or ident
    return ""


def ref_url(token: dict[str, Any], references: dict[str, Any]) -> str | None:
    ident = token.get("identifier")
    if isinstance(ident, str) and ident.startswith("http"):
        return ident
    ref = references.get(ident or "", {})
    return abs_url(ref.get("url"))


def render_inline(inline: list[dict[str, Any]], references: dict[str, Any], markdown: bool) -> tuple[str, list[str]]:
    parts: list[str] = []
    links: list[str] = []
    for token in inline:
        ttype = token.get("type")
        if ttype == "text":
            parts.append(str(token.get("text", "")))
            continue
        if ttype == "reference":
            label = ref_label(token, references)
            url = ref_url(token, references)
            if url:
                links.append(url)
            if markdown and url and label:
                parts.append(f"[{label}]({url})")
            else:
                parts.append(label)
            continue
        if ttype == "codeVoice":
            code_text = str(token.get("code", token.get("text", "")))
            parts.append(f"`{code_text}`" if markdown else code_text)
            continue
        # Generic fallback for unknown inline token shapes.
        if "text" in token:
            parts.append(str(token.get("text", "")))
    text = normalize_spaces("".join(parts))
    return text, links


def item_to_text(item: dict[str, Any], references: dict[str, Any], markdown: bool) -> tuple[str, list[str]]:
    item_blocks = item.get("content") or []
    chunks: list[str] = []
    links: list[str] = []
    for block in item_blocks:
        btype = block.get("type")
        if btype == "paragraph":
            text, lks = render_inline(block.get("inlineContent") or [], references, markdown)
            if text:
                chunks.append(text)
            links.extend(lks)
            continue
        if btype == "codeListing":
            code = code_text(block)
            if code:
                chunks.append(f"```{block.get('syntax','')}\n{code}\n```" if markdown else code)
            continue
        if "inlineContent" in block:
            text, lks = render_inline(block.get("inlineContent") or [], references, markdown)
            if text:
                chunks.append(text)
            links.extend(lks)
            continue
        fallback = normalize_spaces(str(block.get("text", "")))
        if fallback:
            chunks.append(fallback)
    return normalize_spaces(" ".join(chunks)), links


def code_text(block: dict[str, Any]) -> str:
    raw = block.get("code", "")
    if isinstance(raw, list):
        return "\n".join(str(x) for x in raw).rstrip()
    return str(raw).rstrip()


def content_to_blocks(content: list[dict[str, Any]], references: dict[str, Any]) -> tuple[list[dict[str, Any]], str, list[str]]:
    blocks: list[dict[str, Any]] = []
    md_lines: list[str] = []
    links: list[str] = []

    for raw in content:
        btype = raw.get("type")
        if btype == "heading":
            level = int(raw.get("level", 2))
            text = normalize_spaces(str(raw.get("text", "")))
            if not text:
                continue
            blocks.append({"type": "heading", "level": level, "text": text})
            md_lines.append(f"{'#' * max(1, min(level, 6))} {text}")
            md_lines.append("")
            continue

        if btype == "paragraph":
            text, lks = render_inline(raw.get("inlineContent") or [], references, markdown=False)
            md_text, _ = render_inline(raw.get("inlineContent") or [], references, markdown=True)
            if text:
                blocks.append({"type": "paragraph", "text": text})
                md_lines.append(md_text or text)
                md_lines.append("")
            links.extend(lks)
            continue

        if btype in {"orderedList", "unorderedList"}:
            ordered = btype == "orderedList"
            items_raw = raw.get("items") or []
            items_text: list[str] = []
            for idx, item in enumerate(items_raw, start=1):
                text, lks = item_to_text(item, references, markdown=False)
                md_text, _ = item_to_text(item, references, markdown=True)
                if not text:
                    continue
                items_text.append(text)
                bullet = f"{idx}. " if ordered else "- "
                md_lines.append(f"{bullet}{md_text or text}")
                links.extend(lks)
            if items_text:
                blocks.append({"type": "list", "ordered": ordered, "items": items_text})
                md_lines.append("")
            continue

        if btype == "aside":
            aside_name = normalize_spaces(str(raw.get("name", raw.get("style", "Note"))))
            aside_chunks: list[str] = []
            for sub in raw.get("content") or []:
                if sub.get("type") == "paragraph":
                    text, lks = render_inline(sub.get("inlineContent") or [], references, markdown=False)
                    md_text, _ = render_inline(sub.get("inlineContent") or [], references, markdown=True)
                    if text:
                        aside_chunks.append(text)
                        md_lines.append(f"> **{aside_name}:** {md_text or text}")
                        links.extend(lks)
                elif "text" in sub:
                    text = normalize_spaces(str(sub.get("text", "")))
                    if text:
                        aside_chunks.append(text)
                        md_lines.append(f"> **{aside_name}:** {text}")
            if aside_chunks:
                blocks.append({"type": "aside", "style": aside_name, "text": " ".join(aside_chunks)})
                md_lines.append("")
            continue

        if btype == "codeListing":
            code = code_text(raw)
            if code:
                syntax = str(raw.get("syntax", ""))
                blocks.append({"type": "code", "syntax": syntax, "code": code})
                md_lines.append(f"```{syntax}".rstrip())
                md_lines.append(code)
                md_lines.append("```")
                md_lines.append("")
            continue

        # Generic fallback.
        fallback_text = normalize_spaces(str(raw.get("text", "")))
        if fallback_text:
            blocks.append({"type": btype or "text", "text": fallback_text})
            md_lines.append(fallback_text)
            md_lines.append("")

    markdown_text = "\n".join(md_lines).strip() + "\n"
    uniq_links = sorted({link for link in links if link})
    return blocks, markdown_text, uniq_links


def project_url_from_json(doc: dict[str, Any]) -> str | None:
    variants = doc.get("variants") or []
    for v in variants:
        paths = v.get("paths") or []
        if paths:
            return abs_url(paths[0])
    ident = doc.get("identifier", {}).get("url")
    if isinstance(ident, str) and ident.startswith("doc://"):
        return None
    return abs_url(ident)


def convert_one(html_path: Path, json_path: Path, out_json: Path, out_md: Path) -> dict[str, Any]:
    doc = json.loads(json_path.read_text(encoding="utf-8"))
    references = doc.get("references") or {}

    title = doc.get("metadata", {}).get("title") or html_path.stem
    abstract_inline = doc.get("abstract") or []
    abstract_text, abs_links = render_inline(abstract_inline, references, markdown=False)
    abstract_md, _ = render_inline(abstract_inline, references, markdown=True)

    content_blocks: list[dict[str, Any]] = []
    for section in doc.get("primaryContentSections") or []:
        content_blocks.extend(section.get("content") or [])
    blocks, body_md, links = content_to_blocks(content_blocks, references)
    all_links = sorted(set(links + abs_links))

    project_url = project_url_from_json(doc)
    role = doc.get("metadata", {}).get("role")
    platforms = [p.get("name") for p in doc.get("metadata", {}).get("platforms", []) if p.get("name")]

    llm_doc = {
        "id": html_path.stem,
        "title": title,
        "projectUrl": project_url,
        "role": role,
        "platforms": platforms,
        "abstract": abstract_text,
        "source": {
            "htmlPath": str(html_path),
            "projectJsonPath": str(json_path),
            "htmlNote": "HTML file is JavaScript shell; content derived from project_json.",
        },
        "blocks": blocks,
        "links": all_links,
    }

    # Markdown output
    md_parts: list[str] = [f"# {title}", ""]
    if abstract_md:
        md_parts.extend([abstract_md, ""])
    if project_url:
        md_parts.extend([f"Source: {project_url}", ""])
    md_parts.extend([body_md.strip(), ""])
    md_text = "\n".join(md_parts).strip() + "\n"

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(llm_doc, indent=2, ensure_ascii=True), encoding="utf-8")
    out_md.write_text(md_text, encoding="utf-8")

    return {
        "id": html_path.stem,
        "title": title,
        "htmlPath": str(html_path),
        "projectJsonPath": str(json_path),
        "llmJsonPath": str(out_json),
        "markdownPath": str(out_md),
        "blockCount": len(blocks),
        "linkCount": len(all_links),
    }


def main() -> int:
    args = parse_args()

    html_dir = Path(args.html_dir)
    json_dir = Path(args.json_dir)
    out_json_dir = Path(args.out_json_dir)
    out_md_dir = Path(args.out_md_dir)
    manifest_path = Path(args.manifest)

    html_files = sorted(html_dir.glob("*.html"))
    if not html_files:
        raise SystemExit(f"No html files found in: {html_dir}")

    results: list[dict[str, Any]] = []
    missing_json: list[str] = []
    for html_file in html_files:
        json_file = json_dir / f"{html_file.stem}.json"
        if not json_file.exists():
            missing_json.append(html_file.name)
            continue
        out_json = out_json_dir / f"{html_file.stem}.json"
        out_md = out_md_dir / f"{html_file.stem}.md"
        results.append(convert_one(html_file, json_file, out_json, out_md))

    manifest = {
        "generatedAtUTC": now_utc_iso(),
        "summary": {
            "htmlCount": len(html_files),
            "convertedCount": len(results),
            "missingJsonCount": len(missing_json),
        },
        "missingJson": missing_json,
        "results": results,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True), encoding="utf-8")

    print(f"html_count: {len(html_files)}")
    print(f"converted_count: {len(results)}")
    print(f"missing_json_count: {len(missing_json)}")
    print(f"out_json_dir: {out_json_dir}")
    print(f"out_md_dir: {out_md_dir}")
    print(f"manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
