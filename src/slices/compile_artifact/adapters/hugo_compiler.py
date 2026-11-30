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


class HugoCompilerAdapter:
    def compile(self, bundle: SourceBundle) -> bytes:
        spec, contents = read_bundle_contents(
            bundle, ("render_spec.json", "_index.md", "index.html")
        )
        metadata = spec.get("metadata") or {}
        blocks = spec.get("blocks") or []
        slug = str(spec.get("slug") or bundle.page_id)
        content_type = str(spec.get("content_type") or "")
        is_landing = content_type.upper() == "LANDING_GENERIC"

        head_meta = build_seo_and_beacon_head(
            metadata, default_title=f"Hugo Site - {bundle.page_id}"
        )

        if spec:
            blocks_html, toc_entries = render_blocks_html(blocks, block_class_prefix="hugo-block")
            toc_html = build_toc_html(metadata, content_type, toc_entries)
            heading_title = html.escape(
                str(metadata.get("title") or metadata.get("seo_title") or slug)
            )
            description = metadata.get("description")
            desc_html = f'<p class="lead">{html.escape(str(description))}</p>' if description else ""
            tag_html = "" if is_landing else '<p class="engine-tag">Engine: Hugo Fast Compiler</p>'
            body_html = f"""
    {tag_html}
    <h1>{heading_title}</h1>
    {desc_html}
    {toc_html}
    <main>
        {blocks_html}
    </main>"""
        else:
            fallback_src = contents.get("_index.md") or contents.get("index.html") or ""
            body_html = f"""
    <p class="engine-tag">Engine: Hugo Fast Compiler</p>
    <h1>{html.escape(bundle.page_id)}</h1>
    <div>
        <pre>{html.escape(fallback_src)}</pre>
    </div>"""

        compiled_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    {head_meta}
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; color: #1e293b; }}
        .engine-tag {{ color: #d97706; font-weight: bold; }}
        pre {{ background: #0f172a; color: #f8fafc; padding: 16px; border-radius: 8px; overflow-x: auto; }}
        blockquote {{ border-left: 4px solid #d97706; margin: 16px 0; padding: 8px 16px; color: #475569; }}
        .callout {{ border-left: 4px solid #d97706; background: #fffbeb; padding: 12px 16px; border-radius: 6px; margin: 16px 0; }}
        .callout-title {{ font-weight: 700; margin-bottom: 4px; }}
        .q-figure img {{ max-width: 100%; border-radius: 8px; }}
        .cms-divider {{ border: 0; border-top: 1px solid #cbd5e1; margin: 24px 0; }}
        {COMMON_BLOCK_AND_LANDING_CSS}
    </style>
</head>
<body>
{body_html}
{CODE_COPY_SCRIPT}
</body>
</html>
"""
        return compiled_html.encode("utf-8")
