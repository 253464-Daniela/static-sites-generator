import html
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from src.core.entities import SourceBundle

_SAFE_SCHEMES = {"", "http", "https", "mailto"}
_SAFE_DATA_IMAGE = re.compile(
    r"^data:image/(?:png|jpeg|jpg|gif|webp|avif);base64,[a-zA-Z0-9+/=]+$",
    re.IGNORECASE,
)
_GA4_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]+$")
NON_CSS_KEYS = {"theme", "class", "classes", "variant"}


def sanitize_url(raw_url: Any) -> str:
    """Validates URLs and strips dangerous schemes such as javascript: or vbscript:."""
    if raw_url is None:
        return ""
    cleaned = str(raw_url).strip()
    if not cleaned:
        return ""
    normalized = re.sub(r"[\x00-\x20]+", "", cleaned)
    if normalized.lower().startswith("data:"):
        return cleaned if _SAFE_DATA_IMAGE.match(normalized) else ""
    parsed = urlparse(normalized)
    if parsed.scheme.lower() not in _SAFE_SCHEMES:
        return ""
    return cleaned


def slugify_anchor(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def build_inline_style(style_config: Optional[Dict[str, Any]]) -> str:
    if not isinstance(style_config, dict) or not style_config:
        return ""
    parts = []
    for k, v in style_config.items():
        if k.lower() in NON_CSS_KEYS or v is None:
            continue
        prop = k.strip().replace("_", "-").lower()
        if re.match(r"^[a-z-]+$", prop):
            clean_val = (
                str(v)
                .replace(";", "")
                .replace('"', "'")
                .replace("<", "")
                .replace(">", "")
                .replace("{", "")
                .replace("}", "")
                .strip()
            )
            if "javascript:" in clean_val.lower() or "expression(" in clean_val.lower():
                continue
            parts.append(f"{prop}: {clean_val}")
    return "; ".join(parts)


def _payload_field(payload: Dict[str, Any], *keys: str, default: Any = None) -> Any:
    meta = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return payload[key]
        if key in meta and meta[key] not in (None, ""):
            return meta[key]
    return default


def read_bundle_contents(
    bundle: SourceBundle, target_names: Tuple[str, ...]
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    contents: Dict[str, str] = {}
    for f in bundle.files:
        for name in target_names:
            if f.endswith(name):
                try:
                    with open(f, "r", encoding="utf-8") as sf:
                        contents[name] = sf.read()
                except Exception:
                    pass
                break
    spec: Dict[str, Any] = {}
    if "render_spec.json" in contents:
        try:
            spec = json.loads(contents["render_spec.json"])
        except Exception:
            spec = {}
    return spec, contents


def build_seo_and_beacon_head(
    metadata: Dict[str, Any], default_title: str, title_suffix: str = ""
) -> str:
    seo_title = (
        metadata.get("seo_title")
        or metadata.get("seoTitle")
        or metadata.get("title")
        or default_title
    )
    full_title = f"{seo_title}{title_suffix}" if title_suffix and seo_title == metadata.get("title") else str(seo_title)
    head_lines = [f"<title>{html.escape(str(full_title))}</title>"]

    seo_desc = (
        metadata.get("seo_desc")
        or metadata.get("seoDesc")
        or metadata.get("description")
    )
    if seo_desc:
        head_lines.append(
            f'<meta name="description" content="{html.escape(str(seo_desc))}">'
        )

    canonical_url = sanitize_url(metadata.get("canonical_url"))
    if canonical_url:
        head_lines.append(
            f'<link rel="canonical" href="{html.escape(canonical_url)}">'
        )

    analytics = metadata.get("analytics") if isinstance(metadata.get("analytics"), dict) else {}
    beacon_url = sanitize_url(analytics.get("beacon_url") or metadata.get("beacon_url"))
    site_slug = str(analytics.get("site_slug") or metadata.get("site_slug") or "").strip()
    beacon_key = str(analytics.get("beacon_key") or "").strip()
    if beacon_url and site_slug:
        key_attr = f' data-key="{html.escape(beacon_key)}"' if beacon_key else ""
        head_lines.append(
            f'<script defer src="{html.escape(beacon_url)}" data-site="{html.escape(site_slug)}"{key_attr}></script>'
        )

    ga4_id = str(analytics.get("ga4_measurement_id") or "").strip()
    if ga4_id and _GA4_ID_PATTERN.match(ga4_id):
        escaped_ga4 = html.escape(ga4_id)
        head_lines.append(
            f'<script async src="https://www.googletagmanager.com/gtag/js?id={escaped_ga4}"></script>'
        )

    return "\n    ".join(head_lines)


def render_blocks_html(
    blocks: List[Dict[str, Any]],
    block_class_prefix: str = "cms-block",
    style_builder: Optional[Callable[[Optional[Dict[str, Any]]], str]] = build_inline_style,
) -> Tuple[str, List[Tuple[int, str, str]]]:
    rendered: List[str] = []
    toc_entries: List[Tuple[int, str, str]] = []

    for idx, block in enumerate(blocks):
        b_type = str(block.get("block_type", "PARAGRAPH")).upper()
        payload = block.get("content_payload") or {}
        style_cfg = block.get("style_config") or {}
        inline_style = style_builder(style_cfg) if style_builder else ""
        style_attr = f' style="{html.escape(inline_style)}"' if inline_style else ""
        cls = f"{block_class_prefix} {block_class_prefix}-{idx}"

        if b_type == "HEADING":
            level = _payload_field(payload, "level", default=2)
            try:
                level = max(1, min(6, int(level)))
            except (TypeError, ValueError):
                level = 2
            text = str(payload.get("text", ""))
            anchor = slugify_anchor(text)
            toc_entries.append((level, text, anchor))
            rendered.append(
                f'<h{level} id="{html.escape(anchor)}" class="{cls}"{style_attr}>{html.escape(text)}</h{level}>'
            )

        elif b_type == "PARAGRAPH":
            text = str(payload.get("text", ""))
            rendered.append(f'<p class="{cls}"{style_attr}>{html.escape(text)}</p>')

        elif b_type == "CODE":
            lang = str(_payload_field(payload, "language", default="text") or "text")
            code = str(payload.get("code", ""))
            filename = str(payload.get("filename", "") or "")
            caption = str(payload.get("caption", "") or "")
            code_theme = str(style_cfg.get("theme", "dark")).lower()
            is_light = code_theme in {"light", "github", "solarized-light"}
            theme_cls = "code-light" if is_light else "code-dark"
            filename_html = (
                f'<span class="code-filename">{html.escape(filename)}</span>'
                if filename
                else ""
            )
            caption_html = (
                f'<div class="code-caption">{html.escape(caption)}</div>'
                if caption
                else ""
            )
            rendered.append(
                f'<div class="code-card {theme_cls} {cls}"{style_attr}>'
                f'<div class="code-header"><span class="code-lang">{html.escape(lang)}</span>{filename_html}</div>'
                f'<pre><code class="language-{html.escape(lang)}">{html.escape(code)}</code></pre>'
                f"{caption_html}"
                f"</div>"
            )

        elif b_type == "IMAGE":
            safe_url = sanitize_url(payload.get("url", ""))
            alt_text = str(_payload_field(payload, "alt", "caption", default="") or "")
            caption = str(payload.get("caption", "") or "")
            anchor = str(_payload_field(payload, "anchor", default="") or "")
            anchor_attr = f' id="{html.escape(anchor)}"' if anchor else ""
            figcaption_html = (
                f"<figcaption>{html.escape(caption)}</figcaption>" if caption else ""
            )
            img_tag = (
                f'<img src="{html.escape(safe_url)}" alt="{html.escape(alt_text)}" />'
                if safe_url
                else f'<div class="blocked-media" role="img" aria-label="{html.escape(alt_text)}">Imagen bloqueada por URL inválida</div>'
            )
            rendered.append(
                f'<figure class="q-figure {cls}"{anchor_attr}{style_attr}>'
                f"{img_tag}{figcaption_html}</figure>"
            )

        elif b_type == "QUOTE":
            text = str(payload.get("text", ""))
            citation = _payload_field(payload, "author", "citation", "cite")
            citation_html = (
                f"<footer>— {html.escape(str(citation))}</footer>" if citation else ""
            )
            rendered.append(
                f'<blockquote class="q-quote {cls}"{style_attr}>'
                f"<p>{html.escape(text)}</p>{citation_html}"
                f"</blockquote>"
            )

        elif b_type == "SECTION":
            variant = str(_payload_field(payload, "variant", default="") or "").lower()
            if variant == "callout":
                callout_variant = str(payload.get("callout_variant", "info") or "info")
                title = str(payload.get("title", "") or "")
                text = str(payload.get("text", "") or "")
                title_html = (
                    f'<div class="callout-title">{html.escape(title)}</div>'
                    if title
                    else ""
                )
                rendered.append(
                    f'<aside class="callout callout-{html.escape(callout_variant)} {cls}"{style_attr}>'
                    f"{title_html}<p>{html.escape(text)}</p></aside>"
                )
            elif variant == "list":
                ordered = bool(payload.get("ordered", False))
                items = payload.get("items") or []
                tag = "ol" if ordered else "ul"
                items_html = "".join(
                    f"<li>{html.escape(str(item))}</li>" for item in items
                )
                rendered.append(
                    f'<{tag} class="cms-list {cls}"{style_attr}>{items_html}</{tag}>'
                )
            elif variant == "divider":
                rendered.append(f'<hr class="cms-divider {cls}"{style_attr} />')
            else:
                sec_title = str(payload.get("title", ""))
                sec_text = str(payload.get("text", ""))
                anchor = slugify_anchor(sec_title) if sec_title else f"section-{idx}"
                if sec_title:
                    toc_entries.append((2, sec_title, anchor))
                inner = (
                    f'<h3 id="{html.escape(anchor)}">{html.escape(sec_title)}</h3>'
                    if sec_title
                    else ""
                )
                if sec_text:
                    inner += f"<p>{html.escape(sec_text)}</p>"
                rendered.append(
                    f'<section class="q-section {cls}"{style_attr}>{inner}</section>'
                )

    return "\n        ".join(rendered), toc_entries
