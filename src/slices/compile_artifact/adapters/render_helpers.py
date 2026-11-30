import html
import json
import re
import unicodedata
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
    normalized = unicodedata.normalize("NFD", text)
    ascii_text = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text.lower()).strip("-")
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
            filename = str(payload.get("filename", "") or "snippet")
            caption = str(payload.get("caption", "") or "")
            code_theme = str(style_cfg.get("theme", "dark")).lower()
            is_light = code_theme in {"light", "github", "solarized-light"}
            theme_cls = "code-light" if is_light else "code-dark"
            code_lines = code.split("\n")
            lines_html = "".join(
                f'<span class="code-line"><span class="code-ln">{line_idx}</span>'
                f'<span>{html.escape(line) if line else " "}</span></span>'
                for line_idx, line in enumerate(code_lines, start=1)
            )
            caption_html = (
                f'<div class="code-caption">{html.escape(caption)}</div>'
                if caption
                else ""
            )
            rendered.append(
                f'<div class="code-card {theme_cls} {cls}"{style_attr}>'
                f'<div class="code-header">'
                f'<div class="code-header-left">'
                f'<span class="code-dots" aria-hidden="true"><i></i><i></i><i></i></span>'
                f'<span class="code-filename">{html.escape(filename)}</span>'
                f'</div>'
                f'<div class="code-header-right">'
                f'<span class="code-lang">{html.escape(lang.upper())}</span>'
                f'<button type="button" class="code-copy-btn" data-code="{html.escape(code, quote=True)}">Copiar</button>'
                f'</div>'
                f'</div>'
                f'<pre class="code-pre"><code class="language-{html.escape(lang)}">{lines_html}</code></pre>'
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
            elif variant == "hero":
                sec_title = str(payload.get("title", "") or "")
                sec_text = str(payload.get("text", "") or "")
                cta_label = str(payload.get("ctaLabel", "") or "")
                cta_url = sanitize_url(payload.get("ctaUrl")) or "#"
                sec_label = str(payload.get("secondaryLabel", "") or "")
                sec_url = sanitize_url(payload.get("secondaryUrl")) or "#"
                actions = []
                if cta_label:
                    actions.append(
                        f'<a class="lp-btn lp-btn-primary" href="{html.escape(cta_url, quote=True)}">{html.escape(cta_label)}</a>'
                    )
                if sec_label:
                    actions.append(
                        f'<a class="lp-btn lp-btn-secondary" href="{html.escape(sec_url, quote=True)}">{html.escape(sec_label)}</a>'
                    )
                actions_html = f'<div class="lp-hero-actions">{"".join(actions)}</div>' if actions else ""
                text_html = f"<p>{html.escape(sec_text)}</p>" if sec_text else ""
                rendered.append(
                    f'<section id="hero" class="lp-hero {cls}"{style_attr}>'
                    f"<h2>{html.escape(sec_title)}</h2>{text_html}{actions_html}</section>"
                )
            elif variant == "features":
                sec_title = str(payload.get("title", "") or "")
                items = payload.get("landingItems") or []
                cards_html = "".join(
                    '<div class="lp-card">'
                    + (f'<div class="lp-card-badge">{html.escape(str(item.get("badge", "")))}</div>' if isinstance(item, dict) and item.get("badge") else "")
                    + f'<strong>{html.escape(str(item.get("title", "") if isinstance(item, dict) else item))}</strong>'
                    + f'<p>{html.escape(str(item.get("description", "") if isinstance(item, dict) else ""))}</p>'
                    + "</div>"
                    for item in items
                )
                title_html = f"<h2>{html.escape(sec_title)}</h2>" if sec_title else ""
                rendered.append(
                    f'<section id="features" class="lp-section {cls}"{style_attr}>'
                    f'{title_html}<div class="lp-grid">{cards_html}</div></section>'
                )
            elif variant == "stats":
                sec_title = str(payload.get("title", "") or "")
                items = payload.get("landingItems") or []
                cards_html = "".join(
                    '<div class="lp-stat-card">'
                    + f'<div class="lp-stat-val">{html.escape(str(item.get("title", "") if isinstance(item, dict) else item))}</div>'
                    + f'<div class="lp-stat-label">{html.escape(str(item.get("description", "") if isinstance(item, dict) else ""))}</div>'
                    + "</div>"
                    for item in items
                )
                title_html = f"<h2>{html.escape(sec_title)}</h2>" if sec_title else ""
                rendered.append(
                    f'<section id="estadisticas" class="lp-section {cls}"{style_attr}>'
                    f'{title_html}<div class="lp-grid lp-stats-grid">{cards_html}</div></section>'
                )
            elif variant == "cta":
                sec_title = str(payload.get("title", "") or "")
                sec_text = str(payload.get("text", "") or "")
                cta_label = str(payload.get("ctaLabel", "") or "")
                cta_url = sanitize_url(payload.get("ctaUrl")) or "#"
                text_html = f"<p>{html.escape(sec_text)}</p>" if sec_text else ""
                btn_html = (
                    f'<a class="lp-cta-btn" href="{html.escape(cta_url, quote=True)}">{html.escape(cta_label)}</a>'
                    if cta_label
                    else ""
                )
                rendered.append(
                    f'<section id="cta" class="lp-cta {cls}"{style_attr}>'
                    f"<div><strong>{html.escape(sec_title)}</strong>{text_html}</div>{btn_html}</section>"
                )
            elif variant == "faq":
                sec_title = str(payload.get("title", "") or "")
                items = payload.get("landingItems") or []
                faq_html = "".join(
                    '<details class="lp-faq-item">'
                    + f'<summary>{html.escape(str(item.get("title", "") if isinstance(item, dict) else item))}</summary>'
                    + f'<p>{html.escape(str(item.get("description", "") if isinstance(item, dict) else ""))}</p>'
                    + "</details>"
                    for item in items
                )
                title_html = f"<h2>{html.escape(sec_title)}</h2>" if sec_title else ""
                rendered.append(
                    f'<section id="faq" class="lp-section {cls}"{style_attr}>'
                    f'{title_html}<div class="lp-faq-list">{faq_html}</div></section>'
                )
            elif variant == "contact":
                sec_title = str(payload.get("title", "") or "Contáctanos")
                sec_text = str(payload.get("text", "") or "")
                cta_label = str(payload.get("ctaLabel", "") or "Enviar mensaje")
                action_url = sanitize_url(payload.get("ctaUrl"))
                email = str(_payload_field(payload, "cite", "email", default="") or "").strip()
                form_action = action_url or (f"mailto:{email}" if email else "#contacto")
                form_method = "POST" if action_url else "GET"
                desc_html = f'<p class="lp-contact-desc">{html.escape(sec_text)}</p>' if sec_text else ""
                email_html = (
                    f'<p class="lp-contact-email">Correo directo: <a href="mailto:{html.escape(email, quote=True)}">{html.escape(email)}</a></p>'
                    if email
                    else ""
                )
                rendered.append(
                    f'<section id="contacto" class="lp-contact {cls}"{style_attr}>'
                    f"<h2>{html.escape(sec_title)}</h2>{desc_html}{email_html}"
                    f'<form class="lp-contact-form" action="{html.escape(form_action, quote=True)}" method="{form_method}">'
                    f'<div class="lp-contact-row">'
                    f'<input type="text" name="name" required placeholder="Tu nombre" />'
                    f'<input type="email" name="email" required placeholder="Tu correo electrónico" />'
                    f"</div>"
                    f'<textarea name="message" rows="4" required placeholder="Escribe tu mensaje..."></textarea>'
                    f'<button type="submit" class="lp-btn lp-btn-primary">{html.escape(cta_label)}</button>'
                    f"</form></section>"
                )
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


def build_toc_html(
    metadata: Dict[str, Any],
    content_type: str,
    toc_entries: List[Tuple[int, str, str]],
) -> str:
    if str(content_type or "").upper() == "LANDING_GENERIC":
        return ""
    show_toc = bool(metadata.get("show_toc") or metadata.get("showToc") or metadata.get("toc"))
    if not show_toc or not toc_entries:
        return ""
    items = "\n".join(
        f'<li class="{"toc-sub" if lvl >= 3 else ""}"><a href="#{html.escape(anchor)}">{html.escape(txt)}</a></li>'
        for lvl, txt, anchor in toc_entries
    )
    return (
        '<nav class="toc-box" aria-label="Tabla de contenidos">'
        '<div class="toc-title">Contenido</div>'
        f'<ul class="toc-list">{items}</ul>'
        "</nav>"
    )


def _clean_css_value(val: Any, fallback: str) -> str:
    if val is None or val == "":
        return fallback
    cleaned = (
        str(val)
        .replace(";", "")
        .replace("<", "")
        .replace(">", "")
        .replace("{", "")
        .replace("}", "")
        .strip()
    )
    if not cleaned or "javascript:" in cleaned.lower() or "expression(" in cleaned.lower():
        return fallback
    return cleaned


def build_theme_css_vars(
    metadata: Dict[str, Any], template: Dict[str, Any]
) -> str:
    blog_layer = (
        template.get("blog_layer")
        if isinstance(template, dict) and isinstance(template.get("blog_layer"), dict)
        else {}
    )
    palette = (
        blog_layer.get("palette")
        if isinstance(blog_layer.get("palette"), dict)
        else {}
    )
    tpl_typo = (
        blog_layer.get("typography")
        if isinstance(blog_layer.get("typography"), dict)
        else {}
    )
    doc_typo = (
        metadata.get("typography")
        if isinstance(metadata, dict) and isinstance(metadata.get("typography"), dict)
        else {}
    )

    bg = _clean_css_value(blog_layer.get("surfaceSubtle") or palette.get("bg"), "#f8fafc")
    surface = _clean_css_value(blog_layer.get("surfaceBg") or palette.get("surface"), "#ffffff")
    text = _clean_css_value(blog_layer.get("textPrimary") or palette.get("text"), "#1e293b")
    muted = _clean_css_value(blog_layer.get("textSecondary") or palette.get("muted"), "#64748b")
    accent = _clean_css_value(blog_layer.get("accentColor") or palette.get("accent"), "#2563eb")
    border = _clean_css_value(blog_layer.get("borderColor") or palette.get("border"), "#e2e8f0")

    heading_font = _clean_css_value(
        blog_layer.get("headingFont") or tpl_typo.get("headingFont") or doc_typo.get("headingFont"),
        "system-ui, -apple-system, sans-serif",
    )
    body_font = _clean_css_value(
        blog_layer.get("bodyFont") or tpl_typo.get("bodyFont") or doc_typo.get("bodyFont"),
        "system-ui, -apple-system, sans-serif",
    )
    code_font = _clean_css_value(
        blog_layer.get("codeFont") or tpl_typo.get("codeFont") or doc_typo.get("codeFont"),
        "ui-monospace, SFMono-Regular, monospace",
    )
    raw_size = blog_layer.get("baseFontSize") or tpl_typo.get("fontSize") or doc_typo.get("fontSize") or 16
    raw_lh = blog_layer.get("lineHeight") or tpl_typo.get("lineHeight") or doc_typo.get("lineHeight") or 1.7
    font_size = _clean_css_value(raw_size, "16")
    line_height = _clean_css_value(raw_lh, "1.7")

    return (
        ":root {\n"
        f"            --bg: {bg};\n"
        f"            --surface: {surface};\n"
        f"            --text: {text};\n"
        f"            --muted: {muted};\n"
        f"            --accent: {accent};\n"
        f"            --border: {border};\n"
        f"            --font-heading: {heading_font};\n"
        f"            --font-body: {body_font};\n"
        f"            --font-code: {code_font};\n"
        f"            --font-size-base: {font_size}px;\n"
        f"            --line-height-base: {line_height};\n"
        "        }"
    )


COMMON_BLOCK_AND_LANDING_CSS = """
        .code-card { border-radius: 10px; overflow: hidden; border: 1px solid #1e293b; margin: 18px 0; }
        .code-header { display: flex; justify-content: space-between; align-items: center; background: #1e293b; color: #cbd5e1; padding: 8px 14px; font-size: 0.8rem; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
        .code-header-left { display: flex; align-items: center; gap: 10px; }
        .code-dots { display: inline-flex; gap: 5px; }
        .code-dots i { width: 9px; height: 9px; border-radius: 999px; background: #475569; display: inline-block; }
        .code-header-right { display: flex; align-items: center; gap: 8px; }
        .code-lang { font-size: 0.72rem; padding: 2px 7px; border-radius: 5px; background: #0f172a; color: #94a3b8; border: 1px solid #334155; }
        .code-copy-btn { font-size: 0.75rem; padding: 3px 9px; border-radius: 5px; border: 1px solid #475569; background: transparent; color: #e2e8f0; cursor: pointer; }
        .code-copy-btn:hover { background: #334155; }
        .code-card pre, .code-pre { margin: 0; border-radius: 0; background: #0f172a; color: #f8fafc; padding: 14px 16px; overflow-x: auto; font-size: 0.9rem; line-height: 1.6; }
        .code-line { display: flex; gap: 14px; }
        .code-ln { color: #64748b; user-select: none; min-width: 18px; text-align: right; }
        .code-caption { margin: 0; padding: 6px 14px 10px; font-size: 0.82rem; color: #94a3b8; background: #0f172a; }
        blockquote p, .callout p { margin: 0; }
        .toc-box { margin: 0 0 24px; padding: 16px 20px; border: 1px solid var(--border, #e2e8f0); border-radius: 10px; background: var(--surface, #f8fafc); }
        .toc-title { font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted, #64748b); margin-bottom: 8px; }
        .toc-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
        .toc-list li.toc-sub { padding-left: 16px; font-size: 0.92rem; }
        .toc-list a { color: var(--accent, #2563eb); text-decoration: none; font-weight: 500; }
        .toc-list a:hover { text-decoration: underline; }
        .lp-hero { margin: 24px 0; padding: 36px 24px; border-radius: 14px; border: 1px solid var(--border, #e2e8f0); background: var(--surface, #f8fafc); text-align: center; }
        .lp-hero h2 { margin: 0 0 10px; font-size: 1.75rem; }
        .lp-hero p { margin: 0 auto 20px; max-width: 580px; color: var(--muted, #64748b); }
        .lp-hero-actions { display: flex; justify-content: center; gap: 10px; flex-wrap: wrap; }
        .lp-btn { display: inline-block; padding: 10px 20px; border-radius: 8px; font-weight: 600; text-decoration: none; font-size: 0.95rem; }
        .lp-btn-primary { background: var(--accent, #2563eb); color: #ffffff !important; }
        .lp-btn-secondary { background: var(--surface, #ffffff); border: 1px solid var(--border, #e2e8f0); color: var(--text, #1e293b) !important; }
        .lp-section { margin: 28px 0; }
        .lp-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; }
        .lp-card, .lp-stat-card { padding: 18px; border-radius: 12px; border: 1px solid var(--border, #e2e8f0); background: var(--surface, #f8fafc); }
        .lp-card-badge { font-size: 1.4rem; margin-bottom: 8px; }
        .lp-card p { margin: 6px 0 0; color: var(--muted, #64748b); font-size: 0.92rem; }
        .lp-stat-card { text-align: center; }
        .lp-stat-val { font-size: 1.75rem; font-weight: 800; color: var(--accent, #2563eb); }
        .lp-stat-label { font-size: 0.88rem; color: var(--muted, #64748b); margin-top: 4px; }
        .lp-cta { margin: 26px 0; padding: 24px 26px; border-radius: 14px; background: var(--accent, #2563eb); color: #ffffff; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; }
        .lp-cta strong { font-size: 1.2rem; display: block; }
        .lp-cta p { margin: 4px 0 0; opacity: 0.92; }
        .lp-cta-btn { background: #ffffff; color: var(--accent, #2563eb) !important; padding: 10px 20px; border-radius: 8px; font-weight: 700; text-decoration: none; white-space: nowrap; }
        .lp-faq-list { display: flex; flex-direction: column; gap: 10px; }
        .lp-faq-item { border: 1px solid var(--border, #e2e8f0); border-radius: 10px; padding: 12px 16px; background: var(--surface, #f8fafc); }
        .lp-faq-item summary { font-weight: 600; cursor: pointer; }
        .lp-faq-item p { margin: 8px 0 0; color: var(--muted, #64748b); }
        .lp-contact { margin: 28px 0; padding: 24px; border-radius: 14px; border: 1px solid var(--border, #e2e8f0); background: var(--surface, #f8fafc); }
        .lp-contact h2 { margin: 0 0 6px; }
        .lp-contact-desc { margin: 0 0 10px; color: var(--muted, #64748b); }
        .lp-contact-email { margin: 0 0 14px; font-size: 0.92rem; }
        .lp-contact-form { display: flex; flex-direction: column; gap: 10px; }
        .lp-contact-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
        .lp-contact-form input, .lp-contact-form textarea { width: 100%; padding: 10px 12px; border-radius: 8px; border: 1px solid var(--border, #e2e8f0); background: #ffffff; color: var(--text, #1e293b); font: inherit; box-sizing: border-box; }
        .lp-contact-form button { border: none; cursor: pointer; align-self: flex-start; }
"""


CODE_COPY_SCRIPT = """<script>
      document.addEventListener('click', function (ev) {
        var btn = ev.target && ev.target.closest ? ev.target.closest('.code-copy-btn') : null;
        if (!btn) return;
        var code = btn.getAttribute('data-code') || '';
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(code).then(function () {
            var old = btn.textContent;
            btn.textContent = 'Copiado';
            setTimeout(function () { btn.textContent = old || 'Copiar'; }, 1500);
          });
        }
      });
    </script>"""
