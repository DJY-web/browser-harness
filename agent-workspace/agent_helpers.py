"""Lightweight research cards; browser primitives are imported only when needed."""

import json as _json
from pathlib import Path as _Path
from urllib.parse import urlsplit as _urlsplit


def collect_research_tabs(target_ids=None, max_chars=16000):
    """Read HTTP(S) tabs without navigation. Return source text, never AI summaries.

    Pass explicit target IDs to limit collection; None selects all available web
    tabs. Closed, changed, or inaccessible pages are reported individually.
    """
    from browser_harness import helpers as bh

    if not isinstance(max_chars, int) or not 1 <= max_chars <= 100000:
        raise ValueError("max_chars must be between 1 and 100000")
    selected = None if target_ids is None else set(target_ids)
    tabs = bh.list_tabs(include_chrome=False)
    pages, errors, skipped = [], [], []
    seen = set()
    expression = """(() => {
        const root = document.querySelector('article') ||
                     document.querySelector('main') || document.body;
        return {title: document.title, url: location.href,
                text: (root?.innerText || '').slice(0, LIMIT),
                truncated: (root?.innerText || '').length > LIMIT};
    })()""".replace("LIMIT", str(max_chars))
    for tab in tabs:
        tid = tab["targetId"]
        if selected is not None and tid not in selected:
            continue
        seen.add(tid)
        if tab.get("owner") == "taken" or _urlsplit(tab.get("url", "")).scheme not in {"http", "https"}:
            skipped.append({"target_id": tid, "reason": "unavailable or non-web tab"})
            continue
        try:
            # Check the snapshot URL before taking a tab; do not change visible focus.
            bh.switch_tab(tab)
            data = bh.js(expression)
            if _urlsplit(data.get("url", "")).scheme not in {"http", "https"}:
                raise ValueError("page moved to a non-web URL")
            if not data.get("text", "").strip():
                raise ValueError("no readable page text")
            pages.append({"target_id": tid, **data})
        except Exception as exc:
            errors.append({"target_id": tid, "url": tab.get("url", ""), "error": str(exc)})
    for tid in sorted((selected or set()) - seen):
        errors.append({"target_id": tid, "error": "tab not found"})
    return {"pages": pages, "errors": errors, "skipped": skipped}


def export_research_cards(cards, path, errors=()):
    """Write agent-authored cards as UTF-8 Markdown; refuse to overwrite files.

    Each card needs title, HTTP(S) url, nonempty points (list), and angle.
    Generation is the calling agent's job, requiring no extra API key.
    """
    def line(value):
        return " ".join(str(value).splitlines()).strip().replace("#", r"\#")

    sections = ["# 选题素材卡", ""]
    for number, card in enumerate(cards, 1):
        title, url, angle = (str(card.get(k, "")).strip() for k in ("title", "url", "angle"))
        points = card.get("points")
        if (not title or not angle or _urlsplit(url).scheme not in {"http", "https"}
                or not _urlsplit(url).netloc or not isinstance(points, list)
                or not points or any(not isinstance(p, str) or not p.strip() for p in points)):
            raise ValueError(f"Invalid card {number}: title, HTTP(S) url, points, angle required")
        # Percent-encode Markdown delimiters while retaining the original destination.
        safe_url = url.replace("<", "%3C").replace(">", "%3E").replace("\n", "%0A").replace("\r", "%0D")
        sections.extend([f"## {number}. {line(title)}", "", f"来源：<{safe_url}>", "", "内容要点：", ""])
        sections.extend(f"- {line(point)}" for point in points)
        sections.extend(["", f"可写角度：{line(angle)}", ""])
        if card.get("truncated"):
            sections.extend(["备注：仅依据截取正文整理，未覆盖全文。", ""])
    failures = list(errors)
    if failures:
        sections.extend(["## 未能读取的页面", ""])
        sections.extend(f"- {line(_json.dumps(error, ensure_ascii=False))}" for error in failures)
        sections.append("")
    destination = _Path(path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as handle:
        handle.write("\n".join(sections))
    return str(destination)
