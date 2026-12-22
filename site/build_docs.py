"""Build unified static /docs/ pages from the four Tag Ontology repositories."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape, unescape
import json
from pathlib import Path
import posixpath
import re
from urllib.error import HTTPError
from urllib.request import Request, urlopen

SITE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = SITE_ROOT.parent
WORKSPACE_ROOT = REPO_ROOT.parent
MANIFEST_PATH = SITE_ROOT / "docs-manifest.json"


def slugify(text: str, seen: dict[str, int]) -> str:
    plain = re.sub(r"`([^`]*)`", r"\1", text)
    plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain)
    plain = re.sub(r"[*_~]", "", plain)
    slug = re.sub(r"[^a-z0-9가-힣]+", "-", plain.lower()).strip("-") or "section"
    count = seen.get(slug, 0)
    seen[slug] = count + 1
    return slug if count == 0 else f"{slug}-{count}"


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    current: list[str] = []
    in_code = False
    i = 0
    while i < len(stripped):
        ch = stripped[i]
        if ch == "\\" and i + 1 < len(stripped) and stripped[i + 1] == "|":
            current.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
            current.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    cells.append("".join(current).strip())
    return cells


def _is_table_divider(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = _split_table_row(stripped)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def rewrite_url(
    url: str,
    *,
    owner: str,
    repo: str,
    branch: str,
    source_path: str,
    current_slug: str,
    doc_routes: dict[tuple[str, str], str],
    is_image: bool = False,
) -> tuple[str, bool]:
    """Rewrite relative and cross-repo GitHub links to internal /docs/ routes when possible."""
    url = url.strip()
    if not url or url.startswith("#") or url.startswith("mailto:"):
        return url, False

    anchor = ""
    base_url = url
    if "#" in base_url:
        base_url, frag = base_url.split("#", 1)
        anchor = f"#{frag}"

    depth_to_docs = "../" * (current_slug.count("/") + 1)

    # Rewrite cross-repo GitHub blob links pointing at a known unified doc page
    gh_match = re.match(
        rf"^https://github\.com/{re.escape(owner)}/([^/]+)/blob/[^/]+/(.+)$",
        base_url,
    )
    if gh_match and not is_image:
        target_repo, target_path = gh_match.group(1), gh_match.group(2)
        target_slug = doc_routes.get((target_repo, target_path))
        if target_slug:
            return f"{depth_to_docs}{target_slug}/{anchor}", True

    if re.match(r"^https?://", url):
        return url, False

    # Resolve relative path inside the source repository
    source_dir = posixpath.dirname(source_path)
    resolved = posixpath.normpath(posixpath.join(source_dir, base_url))
    if resolved.startswith(".."):
        return f"https://github.com/{owner}/{repo}/blob/{branch}/{base_url}{anchor}", False

    if is_image:
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{resolved}", False

    target_slug = doc_routes.get((repo, resolved))
    if not target_slug:
        canonical = re.sub(r"^docs/[a-z]{2}(?:-[A-Za-z]{2})?/", "docs/", resolved)
        target_slug = doc_routes.get((repo, canonical))
    if target_slug:
        return f"{depth_to_docs}{target_slug}/{anchor}", True

    return f"https://github.com/{owner}/{repo}/blob/{branch}/{resolved}{anchor}", False


def render_inline(text: str, link_resolver) -> str:
    tokens: list[str] = []

    def stash(html: str) -> str:
        idx = len(tokens)
        tokens.append(html)
        return f"\x00T{idx}\x00"

    # Inline code first so formatting inside backticks is preserved
    def replace_code(match: re.Match[str]) -> str:
        return stash(f"<code>{escape(match.group(1))}</code>")

    text = re.sub(r"`([^`]+)`", replace_code, text)

    # Images ![alt](url)
    def replace_image(match: re.Match[str]) -> str:
        alt, raw_url = match.group(1), match.group(2)
        href, _ = link_resolver(raw_url, is_image=True)
        return stash(f'<img src="{escape(href, quote=True)}" alt="{escape(alt, quote=True)}" loading="lazy">')

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", replace_image, text)

    # Links [label](url)
    def replace_link(match: re.Match[str]) -> str:
        label, raw_url = match.group(1), match.group(2)
        href, is_local = link_resolver(raw_url, is_image=False)
        inner = render_inline_formatting(escape(label), tokens)
        local_attr = " data-local-link" if is_local else ""
        return stash(f'<a href="{escape(href, quote=True)}"{local_attr}>{inner}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", replace_link, text)

    escaped = escape(text)
    formatted = render_inline_formatting(escaped, tokens)
    return formatted


def render_inline_formatting(escaped: str, tokens: list[str]) -> str:
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\w)\*([^*]+)\*(?!\w)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", escaped)

    def restore(match: re.Match[str]) -> str:
        return tokens[int(match.group(1))]

    # Unwind nested placeholders
    while "\x00T" in escaped:
        escaped = re.sub(r"\x00T(\d+)\x00", restore, escaped)
    return escaped


def render_markdown(
    markdown: str,
    link_resolver,
    *,
    id_prefix: str = "",
) -> tuple[str, str, list[tuple[int, str, str]]]:
    """Convert GFM Markdown to HTML. Returns (h1_title, body_html, toc_headings)."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    toc: list[tuple[int, str, str]] = []
    seen_ids: dict[str, int] = {}
    h1_title = ""
    i = 0
    n = len(lines)

    def is_block_start(idx: int) -> bool:
        if idx >= n:
            return True
        ln = lines[idx]
        s = ln.strip()
        if not s:
            return True
        if re.match(r"^(```|~~~)", s):
            return True
        if re.match(r"^#{1,6}\s+", s):
            return True
        if s.startswith(">"):
            return True
        if re.match(r"^(\s*)([-*+]|\d+\.)\s+", ln):
            return True
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            return True
        if "|" in s and idx + 1 < n and _is_table_divider(lines[idx + 1]):
            return True
        return False

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue

        # Fenced code block
        fence = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if fence:
            marker = fence.group(1)
            lang = fence.group(2).strip().split()[0] if fence.group(2).strip() else ""
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith(marker[0] * len(marker)):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            lang_attr = f' data-lang="{escape(lang, quote=True)}"' if lang else ""
            out.append(f"<pre{lang_attr}><code>{escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # Horizontal rule
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("<hr>")
            i += 1
            continue

        # Heading
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            raw_text = heading.group(2).strip().rstrip("#").strip()
            if level == 1 and not h1_title:
                h1_title = re.sub(r"`([^`]*)`", r"\1", raw_text)
                i += 1
                continue
            hid = f"{id_prefix}{slugify(raw_text, seen_ids)}"
            rendered = render_inline(raw_text, link_resolver)
            if level in (2, 3):
                plain = unescape(re.sub(r"<[^>]+>", "", rendered))
                toc.append((level, hid, plain))
            out.append(f'<h{level} id="{hid}">{rendered}</h{level}>')
            i += 1
            continue

        # GFM Table
        if "|" in stripped and i + 1 < n and _is_table_divider(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            body_rows: list[list[str]] = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                body_rows.append(_split_table_row(lines[i]))
                i += 1
            th_html = "".join(f"<th>{render_inline(cell, link_resolver)}</th>" for cell in headers)
            tr_html = "".join(
                "<tr>" + "".join(f"<td>{render_inline(cell, link_resolver)}</td>" for cell in row) + "</tr>"
                for row in body_rows
            )
            out.append(
                f'<div class="docs-table-wrap"><table class="docs-table">'
                f"<thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table></div>"
            )
            continue

        # Blockquote (supports GitHub alerts [!NOTE], [!TIP], [!IMPORTANT], [!WARNING])
        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            alert_cls = ""
            if q_lines:
                alert = re.match(r"^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]$", q_lines[0].strip())
                if alert:
                    alert_cls = f' class="docs-alert docs-alert-{alert.group(1).lower()}"'
                    q_lines = q_lines[1:]
            inner_html = "<p>" + "</p><p>".join(
                render_inline(" ".join(chunk), link_resolver)
                for chunk in _split_paragraphs(q_lines)
            ) + "</p>"
            out.append(f"<blockquote{alert_cls}>{inner_html}</blockquote>")
            continue

        # Lists (with simple nested list support)
        list_match = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", line)
        if list_match:
            list_html, i = _parse_list(lines, i, len(list_match.group(1)), link_resolver)
            out.append(list_html)
            continue

        # HTML-only block (e.g. centered <p align="center"> in package READMEs) — skip raw badge/icon wrappers cleanly
        if stripped.startswith("<p ") or stripped.startswith("<details") or stripped.startswith("<!--"):
            while i < n and lines[i].strip():
                i += 1
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n and not is_block_start(i):
            para_lines.append(lines[i].strip())
            i += 1
        if para_lines:
            out.append(f'<p>{render_inline(" ".join(para_lines), link_resolver)}</p>')
        else:
            i += 1

    return h1_title, "\n".join(out), toc


def _split_paragraphs(lines: list[str]) -> list[list[str]]:
    chunks: list[list[str]] = []
    cur: list[str] = []
    for line in lines:
        if line.strip():
            cur.append(line.strip())
        elif cur:
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks or [[""]]


def _parse_list(lines: list[str], start: int, base_indent: int, link_resolver) -> tuple[str, int]:
    first = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", lines[start])
    assert first is not None
    ordered = first.group(2).endswith(".")
    tag = "ol" if ordered else "ul"
    items: list[str] = []
    i = start
    n = len(lines)

    while i < n:
        m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", lines[i])
        if not m:
            break
        indent = len(m.group(1))
        if indent < base_indent:
            break
        if indent > base_indent:
            nested_html, i = _parse_list(lines, i, indent, link_resolver)
            if items:
                items[-1] += nested_html
            continue
        is_ord = m.group(2).endswith(".")
        if is_ord != ordered:
            break
        item_parts = [m.group(3).strip()]
        i += 1
        while i < n:
            nxt = lines[i]
            if not nxt.strip():
                i += 1
                break
            nxt_m = re.match(r"^(\s*)([-*+]|\d+\.)\s+(.*)$", nxt)
            if nxt_m:
                if len(nxt_m.group(1)) > base_indent:
                    nested_html, i = _parse_list(lines, i, len(nxt_m.group(1)), link_resolver)
                    item_parts.append("\x00HTML\x00" + nested_html)
                break
            if nxt.startswith(" " * (base_indent + 2)):
                item_parts.append(nxt.strip())
                i += 1
            else:
                break
        rendered_parts: list[str] = []
        text_buf: list[str] = []
        for part in item_parts:
            if part.startswith("\x00HTML\x00"):
                if text_buf:
                    rendered_parts.append(render_inline(" ".join(text_buf), link_resolver))
                    text_buf = []
                rendered_parts.append(part[len("\x00HTML\x00"):])
            else:
                text_buf.append(part)
        if text_buf:
            rendered_parts.append(render_inline(" ".join(text_buf), link_resolver))
        items.append("".join(rendered_parts))

    li_html = "".join(f"<li>{item}</li>" for item in items)
    return f"<{tag}>{li_html}</{tag}>", i


def localized_doc_path(rel_path: str, lang: str) -> str | None:
    """Map docs/<path> to docs/<lang>/<path> for optional translated editions."""
    if rel_path.startswith("docs/") and not rel_path.startswith(f"docs/{lang}/"):
        return f"docs/{lang}/{rel_path[len('docs/'):]}"
    return None


def load_source_markdown(owner: str, repo: str, branch: str, rel_path: str) -> str:
    local_candidate = (WORKSPACE_ROOT / repo) / rel_path
    if local_candidate.is_file():
        return local_candidate.read_text(encoding="utf-8")
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{rel_path}"
    req = Request(raw_url, headers={"User-Agent": "TagOntology-Docs-Builder"})
    with urlopen(req, timeout=20) as response:
        return response.read().decode("utf-8")


def load_optional_markdown(owner: str, repo: str, branch: str, rel_path: str | None) -> str | None:
    """Return translated Markdown if present locally or on GitHub; otherwise None."""
    if not rel_path:
        return None
    repo_dir = WORKSPACE_ROOT / repo
    if repo_dir.is_dir():
        local_candidate = repo_dir / rel_path
        return local_candidate.read_text(encoding="utf-8") if local_candidate.is_file() else None
    raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{rel_path}"
    req = Request(raw_url, headers={"User-Agent": "TagOntology-Docs-Builder"})
    try:
        with urlopen(req, timeout=20) as response:
            return response.read().decode("utf-8")
    except HTTPError as err:
        if err.code == 404:
            return None
        raise


def render_sidebar_html(manifest: dict, current_slug: str, depth_to_docs: str) -> str:
    overview_items = [
        ("", "docsNavDictionary", "Tag dictionary"),
        ("philosophy", "docsNavPhilosophy", "Philosophy"),
    ]
    blocks: list[str] = []

    ov_links = []
    for slug, key, fallback in overview_items:
        href = f"{depth_to_docs}{slug}/" if slug else depth_to_docs or "./"
        current = ' aria-current="page"' if current_slug == slug else ""
        ov_links.append(
            f'<li><a href="{href}" data-local-link{current} data-text="{key}">{escape(fallback)}</a></li>'
        )
    blocks.append(
        '<div class="docs-group docs-group-overview">'
        '<div class="docs-group-title" data-text="docsSideOverview">Overview</div>'
        f'<ul class="docs-nav">{"".join(ov_links)}</ul>'
        "</div>"
    )

    chevron_svg = (
        '<svg class="docs-chevron" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
        '<path d="M6 3.5L10.5 8L6 12.5" stroke="currentColor" stroke-width="1.75" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )

    for group in manifest["groups"]:
        links = []
        is_active = False
        for page in group["pages"]:
            slug = page["slug"]
            href = f"{depth_to_docs}{slug}/"
            if current_slug == slug:
                is_active = True
                current = ' aria-current="page"'
            else:
                current = ""
            title_attr = f' data-text="{page["titleKey"]}"' if page.get("titleKey") else ""
            links.append(
                f'<li><a href="{href}" data-local-link{current}{title_attr}>{escape(page["title"])}</a></li>'
            )
        cls = "docs-group docs-disclosure is-active" if is_active else "docs-group docs-disclosure"
        open_attr = " open" if is_active else ""
        blocks.append(
            f'<details class="{cls}" data-group="{escape(group["id"], quote=True)}"{open_attr}>'
            '<summary class="docs-group-summary">'
            f"{chevron_svg}"
            f'<span data-text="{group["titleKey"]}">{escape(group["id"])}</span>'
            "</summary>"
            f'<ul class="docs-nav docs-nav-tree">{"".join(links)}</ul>'
            "</details>"
        )
    return "\n".join(blocks)


def render_doc_page(
    *,
    manifest: dict,
    group: dict,
    page: dict,
    prev_page: dict | None,
    next_page: dict | None,
    markdown: str,
    doc_routes: dict[tuple[str, str], str],
    ko_markdown: str | None = None,
    ko_source_path: str | None = None,
) -> str:
    owner = manifest["owner"]
    repo = group["repo"]
    branch = group["branch"]
    slug = page["slug"]
    depth = slug.count("/") + 1  # relative to /docs/
    depth_to_docs = "../" * depth
    depth_to_root = "../" * (depth + 1)

    def make_resolver(source_path: str):
        def _resolve(url: str, is_image: bool = False) -> tuple[str, bool]:
            return rewrite_url(
                url,
                owner=owner,
                repo=repo,
                branch=branch,
                source_path=source_path,
                current_slug=slug,
                doc_routes=doc_routes,
                is_image=is_image,
            )

        return _resolve

    h1_title, body_html, toc = render_markdown(markdown, make_resolver(page["path"]))
    heading = h1_title or page["title"]
    github_url = f"https://github.com/{owner}/{repo}/blob/{branch}/{page['path']}"
    sidebar_html = render_sidebar_html(manifest, slug, depth_to_docs)

    has_ko = bool(ko_markdown and ko_source_path)
    ko_heading = ""
    ko_body_html = ""
    ko_toc: list[tuple[int, str, str]] = []
    ko_github_url = ""
    if has_ko:
        assert ko_markdown is not None and ko_source_path is not None
        ko_h1, ko_body_html, ko_toc = render_markdown(
            ko_markdown,
            make_resolver(ko_source_path),
            id_prefix="ko-",
        )
        ko_heading = ko_h1 or heading
        ko_github_url = f"https://github.com/{owner}/{repo}/blob/{branch}/{ko_source_path}"

    def _toc_ul(entries: list[tuple[int, str, str]], cls: str = "") -> str:
        if not entries:
            return ""
        items = "".join(
            f'<li class="toc-l{lvl}"><a href="#{hid}">{escape(text)}</a></li>'
            for lvl, hid, text in entries
        )
        cls_attr = f' class="{cls}"' if cls else ""
        return f"<ul{cls_attr}>{items}</ul>"

    toc_html = ""
    if toc or ko_toc:
        toc_lists = (
            _toc_ul(toc, "docs-lang-en") + _toc_ul(ko_toc or toc, "docs-lang-ko")
            if has_ko
            else _toc_ul(toc)
        )
        toc_html = (
            '<aside class="docs-toc" aria-label="On this page">'
            '<div class="docs-toc-title" data-text="docsOnThisPage">On this page</div>'
            f"{toc_lists}"
            "</aside>"
        )

    if has_ko:
        assert ko_source_path is not None
        heading_html = (
            f'<h1 class="docs-lang-en">{escape(heading)}</h1>\n'
            f'        <h1 class="docs-lang-ko">{escape(ko_heading)}</h1>'
        )
        meta_html = (
            '<div class="docs-source-meta docs-lang-en">\n'
            f'          <code>{escape(repo)}/{escape(page["path"])}</code>\n'
            f'          <a href="{escape(github_url, quote=True)}" data-text="docsEditGithub">Edit on GitHub ↗</a>\n'
            "        </div>\n"
            '        <div class="docs-source-meta docs-lang-ko">\n'
            f'          <code>{escape(repo)}/{escape(ko_source_path)}</code>\n'
            f'          <a href="{escape(ko_github_url, quote=True)}" data-text="docsEditGithub">Edit on GitHub ↗</a>\n'
            "        </div>"
        )
        content_html = (
            f'<div class="docs-content docs-lang-en">\n        {body_html}\n      </div>\n'
            f'      <div class="docs-content docs-lang-ko">\n        {ko_body_html}\n      </div>'
        )
    else:
        heading_html = f"<h1>{escape(heading)}</h1>"
        meta_html = (
            '<div class="docs-source-meta">\n'
            f'          <code>{escape(repo)}/{escape(page["path"])}</code>\n'
            f'          <a href="{escape(github_url, quote=True)}" data-text="docsEditGithub">Edit on GitHub ↗</a>\n'
            "        </div>"
        )
        content_html = f'<div class="docs-content">\n        {body_html}\n      </div>'

    prev_html = ""
    if prev_page:
        prev_href = f"{depth_to_docs}{prev_page['slug']}/" if prev_page["slug"] else depth_to_docs
        prev_html = (
            f'<a class="docs-pager-link" href="{prev_href}" data-local-link>'
            '<span class="docs-pager-dir" data-text="docsPrev">← Previous</span>'
            f'<strong data-text="{prev_page["titleKey"]}">{escape(prev_page["title"])}</strong>'
            "</a>"
        )
    next_html = ""
    if next_page:
        next_href = f"{depth_to_docs}{next_page['slug']}/"
        next_html = (
            f'<a class="docs-pager-link docs-pager-next" href="{next_href}" data-local-link>'
            '<span class="docs-pager-dir" data-text="docsNext">Next →</span>'
            f'<strong data-text="{next_page["titleKey"]}">{escape(next_page["title"])}</strong>'
            "</a>"
        )

    pager_html = f'<nav class="docs-pager" aria-label="Pagination">{prev_html}{next_html}</nav>' if (prev_html or next_html) else ""
    layout_cls = "wrap docs-layout docs-layout-3col" if toc_html else "wrap docs-layout"
    body_cls = "docs-page has-ko" if has_ko else "docs-page"

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{escape(heading, quote=True)} — Tag Ontology documentation.">
  <title>{escape(heading)} · Tag Ontology Docs</title>
  <link rel="icon" type="image/png" href="{depth_to_root}assets/icon.png">
  <link rel="stylesheet" href="{depth_to_root}style.css">
  <link rel="stylesheet" href="{depth_to_root}docs.css">
  <script src="{depth_to_root}locales.js" defer></script>
  <script src="{depth_to_root}locale-ui.js" defer></script>
</head>
<body class="{body_cls}">
  <header class="top">
    <nav class="wrap" aria-label="Main navigation" data-label="nav">
      <a class="wordmark" href="{depth_to_root}" data-local-link>
        <img src="{depth_to_root}assets/icon.png" alt="" width="26" height="26">
        Tag Ontology
      </a>
      <div class="nav-links">
        <a href="{depth_to_root}#tools" data-local-link data-text="toolsLink">Tools</a>
        <a href="{depth_to_root}#philosophy" data-local-link data-text="philosophyLink">Philosophy</a>
        <a href="{depth_to_docs}" data-local-link data-text="docsLink" aria-current="page">Docs</a>
        <a href="{depth_to_root}stats/" data-local-link data-text="statsLink">Stats</a>
        <a href="https://github.com/tag-ontology/">GitHub</a>
        <select id="language" aria-label="Language" data-label="language">
          <option value="en">English</option>
        </select>
      </div>
    </nav>
  </header>

  <main class="{layout_cls}">
    <aside class="docs-sidebar" aria-label="Documentation navigation">
      {sidebar_html}
    </aside>

    <article class="docs-main docs-prose">
      <header class="docs-hero">
        <div class="docs-breadcrumb">
          <a href="{depth_to_docs}" data-local-link data-text="docsLink">Docs</a>
          <span aria-hidden="true">/</span>
          <span data-text="{group['titleKey']}">{escape(group['id'])}</span>
        </div>
        {heading_html}
        {meta_html}
        <p class="docs-lang-note" data-text="docsEnglishNote">This guide is maintained in English in its source repository.</p>
      </header>

      {content_html}

      {pager_html}
    </article>

    {toc_html}
  </main>

  <footer class="wrap">
    <div class="footer-brand">
      <img src="{depth_to_root}assets/icon.png" alt="" width="20" height="20">
      <span>Tag Ontology</span>
      <span class="footer-meta" data-text="footerLicense">Apache-2.0 · Open Source</span>
    </div>
    <div class="footer-links">
      <a href="{depth_to_root}" data-local-link>Home</a>
      <a href="{depth_to_docs}" data-local-link data-text="docsLink">Docs</a>
      <a href="https://github.com/{owner}/{repo}">{escape(repo)}</a>
    </div>
  </footer>
</body>
</html>
"""


def build_docs(output_docs_dir: Path, manifest_path: Path = MANIFEST_PATH) -> list[str]:
    """Generate all multi-repo docs pages under output_docs_dir."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    owner = manifest["owner"]

    doc_routes: dict[tuple[str, str], str] = {
        ("tag-ontology", "docs/philosophy.md"): "philosophy",
    }
    flat_pages: list[tuple[dict, dict]] = []
    for group in manifest["groups"]:
        for page in group["pages"]:
            doc_routes[(group["repo"], page["path"])] = page["slug"]
            flat_pages.append((group, page))

    # Fetch / read all Markdown sources (+ optional docs/ko/ translations) in parallel
    def fetch_item(item: tuple[dict, dict]) -> tuple[dict, dict, str, str | None, str | None]:
        grp, pg = item
        md = load_source_markdown(owner, grp["repo"], grp["branch"], pg["path"])
        ko_path = localized_doc_path(pg["path"], "ko")
        ko_md = load_optional_markdown(owner, grp["repo"], grp["branch"], ko_path)
        return grp, pg, md, ko_md, ko_path

    with ThreadPoolExecutor() as pool:
        loaded = list(pool.map(fetch_item, flat_pages))

    ordered_meta = [
        {"slug": "philosophy", "title": "Philosophy", "titleKey": "docsNavPhilosophy"},
        *(pg for _, pg in flat_pages),
    ]

    built: list[str] = []
    for idx, (group, page, md, ko_md, ko_path) in enumerate(loaded):
        prev_meta = ordered_meta[idx]  # philosophy precedes first repo page
        next_meta = ordered_meta[idx + 2] if idx + 2 < len(ordered_meta) else None
        html = render_doc_page(
            manifest=manifest,
            group=group,
            page=page,
            prev_page=prev_meta,
            next_page=next_meta,
            markdown=md,
            doc_routes=doc_routes,
            ko_markdown=ko_md,
            ko_source_path=ko_path,
        )
        dest = output_docs_dir / page["slug"] / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html, encoding="utf-8")
        built.append(page["slug"])

    # Inject the exact same sidebar into /docs/index.html and /docs/philosophy/index.html
    for rel_file, slug, depth_to_docs in (
        ("index.html", "", "./"),
        ("philosophy/index.html", "philosophy", "../"),
    ):
        target = output_docs_dir / rel_file
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            sidebar = render_sidebar_html(manifest, slug, depth_to_docs)
            updated = re.sub(
                r'(<aside class="docs-sidebar"[^>]*>).*?(</aside>)',
                lambda m: f"{m.group(1)}\n      {sidebar}\n    {m.group(2)}",
                content,
                count=1,
                flags=re.DOTALL,
            )
            target.write_text(updated, encoding="utf-8")

    return built


if __name__ == "__main__":
    pages = build_docs(SITE_ROOT / "dist" / "docs")
    print(f"Built {len(pages)} docs pages: {', '.join(pages)}")
