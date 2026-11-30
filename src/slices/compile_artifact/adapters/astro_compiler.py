import html
from src.core.entities import SourceBundle
from src.slices.compile_artifact.adapters.render_helpers import (
    CODE_COPY_SCRIPT,
    COMMON_BLOCK_AND_LANDING_CSS,
    build_seo_and_beacon_head,
    build_toc_html,
    read_bundle_contents,
    render_blocks_html,
)


class AstroCompilerAdapter:
    def compile(self, bundle: SourceBundle) -> bytes:
        spec, contents = read_bundle_contents(
            bundle, ("render_spec.json", "index.md")
        )
        metadata = spec.get("metadata") or {}
        blocks = spec.get("blocks") or []
        slug = str(spec.get("slug") or bundle.page_id)
        content_type = str(spec.get("content_type") or "")
        is_landing = content_type.upper() == "LANDING_GENERIC"

        head_meta = build_seo_and_beacon_head(
            metadata, default_title=f"Astro Page - {bundle.page_id}"
        )

        if spec:
            blocks_html, toc_entries = render_blocks_html(blocks, block_class_prefix="astro-block")
            toc_html = build_toc_html(metadata, content_type, toc_entries)
            heading_title = html.escape(
                str(metadata.get("title") or metadata.get("seo_title") or slug)
            )
            description = metadata.get("description")
            desc_html = (
                f'<p class="lead">{html.escape(str(description))}</p>'
                if description
                else ""
            )
            if is_landing:
                header_html = f"""
    <header>
        <h1>{heading_title}</h1>
        {desc_html}
    </header>"""
            else:
                author = metadata.get("author")
                author_html = (
                    f'<p class="meta">Por {html.escape(str(author))}</p>'
                    if author
                    else ""
                )
                header_html = f"""
    <header>
        <span class="badge">Engine: Astro Static</span>
        <h1>{heading_title}</h1>
        {desc_html}
        {author_html}
    </header>"""
            main_html = f"""{header_html}
    {toc_html}
    <main>
        {blocks_html}
    </main>"""
        else:
            escaped_source = html.escape(contents.get("index.md", ""))
            main_html = f"""
    <header>
        <span class="badge">Engine: Astro Static</span>
        <h1>Página compilada: {html.escape(bundle.page_id)}</h1>
    </header>
    <main>
        <pre>{escaped_source}</pre>
    </main>"""

        compiled_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    {head_meta}
    <style>
        body {{ font-family: system-ui, -apple-system, sans-serif; line-height: 1.6; max-width: 800px; margin: 40px auto; padding: 0 20px; color: #1e293b; }}
        header {{ border-bottom: 2px solid #e2e8f0; padding-bottom: 12px; margin-bottom: 24px; }}
        pre {{ background: #0f172a; color: #f8fafc; padding: 16px; border-radius: 8px; overflow-x: auto; }}
        blockquote {{ border-left: 4px solid #3b82f6; margin: 16px 0; padding: 8px 16px; color: #475569; font-style: italic; background: #f8fafc; }}
        .badge {{ display: inline-block; background: #e0f2fe; color: #0369a1; padding: 4px 8px; border-radius: 4px; font-size: 0.85rem; font-weight: 600; }}
        .callout {{ border-left: 4px solid #0284c7; background: #f0f9ff; padding: 12px 16px; border-radius: 6px; margin: 16px 0; }}
        .callout-warning {{ border-left-color: #d97706; background: #fffbeb; }}
        .callout-danger {{ border-left-color: #dc2626; background: #fef2f2; }}
        .callout-tip {{ border-left-color: #16a34a; background: #f0fdf4; }}
        .callout-title {{ font-weight: 700; margin-bottom: 4px; }}
        .lead {{ color: #475569; font-size: 1.05rem; margin: 8px 0 0; }}
        .q-figure img {{ max-width: 100%; border-radius: 8px; }}
        .cms-divider {{ border: 0; border-top: 1px solid #cbd5e1; margin: 24px 0; }}
        {COMMON_BLOCK_AND_LANDING_CSS}
    </style>
</head>
<body>
{main_html}
    <footer>
        <hr/>
        <p><small>Compilado por static_pages_generator (Astro Compiler Slice)</small></p>
    </footer>
    {CODE_COPY_SCRIPT}
</body>
</html>
"""
        return compiled_html.encode("utf-8")
