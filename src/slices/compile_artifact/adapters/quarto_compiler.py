import html
from typing import Any, Dict
from src.core.entities import SourceBundle
from src.slices.compile_artifact.adapters.render_helpers import (
    CODE_COPY_SCRIPT,
    COMMON_BLOCK_AND_LANDING_CSS,
    build_inline_style,
    build_seo_and_beacon_head,
    read_bundle_contents,
    render_blocks_html,
)

THEME_PRESETS: Dict[str, Dict[str, str]] = {
    "cosmo": {
        "bg": "#f8fafc",
        "surface": "#ffffff",
        "text": "#1e293b",
        "muted": "#64748b",
        "primary": "#2780e3",
        "border": "#e2e8f0",
        "font": "'Segoe UI', Roboto, -apple-system, BlinkMacSystemFont, sans-serif",
    },
    "darkly": {
        "bg": "#111827",
        "surface": "#1f2937",
        "text": "#f3f4f6",
        "muted": "#9ca3af",
        "primary": "#38bdf8",
        "border": "#374151",
        "font": "'Segoe UI', Roboto, -apple-system, sans-serif",
    },
    "flatly": {
        "bg": "#f4f6f9",
        "surface": "#ffffff",
        "text": "#2c3e50",
        "muted": "#7b8a8b",
        "primary": "#18bc9c",
        "border": "#dce4ec",
        "font": "'Lato', 'Segoe UI', sans-serif",
    },
    "journal": {
        "bg": "#fffdf9",
        "surface": "#ffffff",
        "text": "#222222",
        "muted": "#666666",
        "primary": "#eb6864",
        "border": "#e5e5e5",
        "font": "'Georgia', 'Times New Roman', serif",
    },
    "litera": {
        "bg": "#ffffff",
        "surface": "#ffffff",
        "text": "#212529",
        "muted": "#6c757d",
        "primary": "#4582ec",
        "border": "#dee2e6",
        "font": "'Georgia', serif",
    },
    "solar": {
        "bg": "#fdf6e3",
        "surface": "#eee8d5",
        "text": "#073642",
        "muted": "#586e75",
        "primary": "#b58900",
        "border": "#d6ceb5",
        "font": "'Georgia', serif",
    },
}


class QuartoCompilerAdapter:
    def _resolve_theme(
        self, metadata: Dict[str, Any], template: Dict[str, Any]
    ) -> Dict[str, str]:
        preset_name = str(metadata.get("theme", "cosmo")).lower()
        base = dict(THEME_PRESETS.get(preset_name, THEME_PRESETS["cosmo"]))

        theme_cfg = template.get("theme") if isinstance(template, dict) else None
        if isinstance(theme_cfg, dict):
            for src_key, dst_key in (
                ("primary_color", "primary"),
                ("background_color", "bg"),
                ("card_background", "surface"),
                ("text_color", "text"),
                ("font_family", "font"),
                ("max_width", "max_width"),
            ):
                if theme_cfg.get(src_key):
                    base[dst_key] = str(theme_cfg[src_key])

        blog_layer = template.get("blog_layer") if isinstance(template, dict) else None
        if isinstance(blog_layer, dict):
            for src_key, dst_key in (
                ("accentColor", "primary"),
                ("surfaceSubtle", "bg"),
                ("surfaceBg", "surface"),
                ("textPrimary", "text"),
                ("textSecondary", "muted"),
                ("borderColor", "border"),
                ("bodyFont", "font"),
            ):
                if blog_layer.get(src_key):
                    base[dst_key] = str(blog_layer[src_key])

        base.setdefault("max_width", "860px")
        base["name"] = preset_name
        return base

    def compile(self, bundle: SourceBundle) -> bytes:
        spec, files = read_bundle_contents(
            bundle, ("render_spec.json", "styles.css", "index.qmd")
        )
        qmd_source = files.get("index.qmd", "")
        custom_css = files.get("styles.css", "")

        if not spec:
            html_fallback = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <title>Quarto Doc - {html.escape(bundle.page_id)}</title>
    <style>
        body {{ font-family: 'Georgia', serif; line-height: 1.8; max-width: 820px; margin: 40px auto; padding: 0 20px; color: #1a202c; }}
        .header {{ border-bottom: 1px solid #cbd5e1; margin-bottom: 2rem; }}
        .badge {{ background-color: #4338ca; color: white; padding: 2px 6px; border-radius: 4px; font-family: sans-serif; font-size: 0.8rem; }}
    </style>
</head>
<body>
    <div class="header">
        <span class="badge">Quarto Scientific/Technical</span>
        <h2>{html.escape(bundle.page_id)}</h2>
    </div>
    <div>
        <pre>{html.escape(qmd_source)}</pre>
    </div>
</body>
</html>
"""
            return html_fallback.encode("utf-8")

        metadata = spec.get("metadata") or {}
        template = spec.get("template") or {}
        blocks = spec.get("blocks") or []
        slug = str(spec.get("slug") or bundle.page_id)
        content_type = str(spec.get("content_type") or "")
        is_landing = content_type.upper() == "LANDING_GENERIC"

        theme = self._resolve_theme(metadata, template)
        blocks_html, toc_entries = render_blocks_html(
            blocks, block_class_prefix="quarto-block", style_builder=build_inline_style
        )
        head_meta = build_seo_and_beacon_head(
            metadata, default_title=slug, title_suffix=" · Quarto"
        )

        regions = (
            (template.get("layout_structure") or {}).get("regions", [])
            if isinstance(template, dict)
            else []
        )
        show_toc = (
            not is_landing
            and (
                bool(metadata.get("toc"))
                or bool(metadata.get("show_toc"))
                or bool(metadata.get("showToc"))
                or ("toc" in regions)
            )
        )
        toc_html = ""
        if show_toc and toc_entries:
            items = "\n".join(
                f'<li class="toc-level-{lvl}"><a href="#{html.escape(anchor)}">{html.escape(txt)}</a></li>'
                for lvl, txt, anchor in toc_entries
            )
            toc_html = f"""
            <nav class="toc-card" aria-label="Tabla de contenidos">
                <div class="toc-title">Contenido</div>
                <ul>{items}</ul>
            </nav>"""

        meta_html = ""
        if not is_landing:
            meta_pills = [
                f'<span class="meta-pill">Motor: Quarto ({html.escape(theme["name"])})</span>'
            ]
            if metadata.get("author"):
                meta_pills.append(
                    f'<span class="meta-pill">Autor: {html.escape(str(metadata["author"]))}</span>'
                )
            meta_pills.append(
                f'<span class="meta-pill">ID: {html.escape(bundle.page_id)}</span>'
            )
            meta_html = "\n            ".join(meta_pills)

        heading_title = html.escape(
            str(metadata.get("title") or metadata.get("seo_title") or slug)
        )
        header_inner = (
            f"<h1>{heading_title}</h1>"
            if is_landing
            else f'<span class="badge">Quarto Scientific/Technical</span>\n            <p class="doc-subtitle">{html.escape(slug)}</p>\n            <div class="meta-row">\n                {meta_html}\n            </div>'
        )

        compiled_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    {head_meta}
    <style>
        * {{ box-sizing: border-box; }}
        body {{
            margin: 0;
            padding: 32px 16px 64px;
            background-color: {theme["bg"]};
            color: {theme["text"]};
            font-family: {theme["font"]};
            line-height: 1.75;
        }}
        .page-shell {{
            max-width: {theme["max_width"]};
            margin: 0 auto;
            background-color: {theme["surface"]};
            border: 1px solid {theme["border"]};
            border-radius: 14px;
            padding: 40px 44px;
            box-shadow: 0 12px 30px rgba(15, 23, 42, 0.08);
        }}
        .doc-header {{
            border-bottom: 2px solid {theme["border"]};
            padding-bottom: 20px;
            margin-bottom: 28px;
        }}
        .badge {{
            display: inline-block;
            background-color: {theme["primary"]};
            color: #ffffff;
            padding: 4px 10px;
            border-radius: 999px;
            font-family: system-ui, -apple-system, sans-serif;
            font-size: 0.78rem;
            font-weight: 600;
            letter-spacing: 0.02em;
            margin-bottom: 12px;
        }}
        .doc-subtitle {{
            margin: 0 0 14px;
            font-size: 0.95rem;
            color: {theme["muted"]};
            font-family: system-ui, -apple-system, sans-serif;
        }}
        .meta-row {{ display: flex; flex-wrap: wrap; gap: 8px; }}
        .meta-pill {{
            background: rgba(99, 102, 241, 0.08);
            border: 1px solid {theme["border"]};
            color: {theme["muted"]};
            padding: 3px 10px;
            border-radius: 6px;
            font-family: system-ui, -apple-system, sans-serif;
            font-size: 0.8rem;
        }}
        .toc-card {{
            background: rgba(99, 102, 241, 0.05);
            border: 1px solid {theme["border"]};
            border-left: 4px solid {theme["primary"]};
            border-radius: 8px;
            padding: 14px 18px;
            margin-bottom: 28px;
            font-family: system-ui, -apple-system, sans-serif;
        }}
        .toc-title {{
            font-weight: 700;
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: {theme["primary"]};
            margin-bottom: 8px;
        }}
        .toc-card ul {{ margin: 0; padding-left: 18px; }}
        .toc-card li {{ margin: 4px 0; }}
        .toc-card a {{ color: {theme["text"]}; text-decoration: none; }}
        .toc-card a:hover {{ color: {theme["primary"]}; text-decoration: underline; }}
        .toc-level-2 {{ margin-left: 12px; }}
        .toc-level-3 {{ margin-left: 24px; }}
        .quarto-block {{ margin-bottom: 1.25rem; }}
        .code-card {{ border-radius: 10px; overflow: hidden; border: 1px solid {theme["border"]}; margin: 1.5rem 0; }}
        .code-dark {{ background: #0f172a; color: #e2e8f0; }}
        .code-light {{ background: #f8fafc; color: #1e293b; }}
        .code-header {{
            display: flex;
            justify-content: space-between;
            padding: 8px 14px;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            background: rgba(148, 163, 184, 0.14);
            border-bottom: 1px solid rgba(148, 163, 184, 0.2);
        }}
        .code-card pre {{
            margin: 0;
            padding: 16px;
            overflow-x: auto;
            font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
            font-size: 0.92rem;
            line-height: 1.55;
        }}
        .q-quote {{
            margin: 1.5rem 0;
            padding: 12px 18px;
            border-left: 4px solid {theme["primary"]};
            background: rgba(99, 102, 241, 0.05);
            border-radius: 0 8px 8px 0;
        }}
        .q-quote p {{ margin: 0; }}
        .q-quote footer {{ margin-top: 8px; font-size: 0.9rem; color: {theme["muted"]}; }}
        .q-figure {{ margin: 1.5rem 0; text-align: center; }}
        .q-figure img {{ max-width: 100%; border-radius: 8px; border: 1px solid {theme["border"]}; }}
        .q-figure figcaption {{ margin-top: 8px; font-size: 0.88rem; color: {theme["muted"]}; }}
        .callout {{ border-left: 4px solid {theme["primary"]}; background: rgba(99, 102, 241, 0.06); padding: 12px 16px; border-radius: 8px; margin: 1.25rem 0; }}
        .callout-title {{ font-weight: 700; margin-bottom: 4px; }}
        .cms-divider {{ border: 0; border-top: 1px solid {theme["border"]}; margin: 24px 0; }}
        .q-section {{ padding-top: 12px; border-top: 1px solid {theme["border"]}; }}
        .doc-footer {{
            margin-top: 40px;
            padding-top: 18px;
            border-top: 1px solid {theme["border"]};
            font-family: system-ui, -apple-system, sans-serif;
            font-size: 0.82rem;
            color: {theme["muted"]};
        }}
        details.qmd-source {{ margin-top: 12px; }}
        details.qmd-source summary {{ cursor: pointer; color: {theme["primary"]}; font-weight: 600; }}
        details.qmd-source pre {{
            margin-top: 10px;
            padding: 14px;
            background: #0f172a;
            color: #cbd5e1;
            border-radius: 8px;
            overflow-x: auto;
            font-size: 0.82rem;
        }}
        {COMMON_BLOCK_AND_LANDING_CSS}
        {custom_css}
    </style>
</head>
<body>
    <article class="page-shell">
        <header class="doc-header">
            {header_inner}
        </header>
        {toc_html}
        <main>
            {blocks_html}
        </main>
        <footer class="doc-footer">
            <div>Compilado por <strong>static_pages_generator</strong> · Motor Quarto</div>
            <details class="qmd-source">
                <summary>Ver fuente index.qmd generado</summary>
                <pre>{html.escape(qmd_source)}</pre>
            </details>
        </footer>
    </article>
    {CODE_COPY_SCRIPT}
</body>
</html>
"""
        return compiled_html.encode("utf-8")
