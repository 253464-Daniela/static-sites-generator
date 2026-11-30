import json
from typing import Any, Dict, List
from src.core.entities import CanvasBlock
from src.slices.compile_artifact.adapters.render_helpers import sanitize_url


def serialize_blocks(blocks: List[CanvasBlock]) -> tuple[List[str], List[Dict[str, Any]]]:
    sorted_blocks = sorted(blocks, key=lambda x: x.order_index)
    body: List[str] = []
    serialized: List[Dict[str, Any]] = []

    for idx, b in enumerate(sorted_blocks):
        b_type = b.block_type.upper()
        payload = b.content_payload or {}
        if b_type == "HEADING":
            level = payload.get("level", 2)
            body.append(f"{'#' * int(level)} {payload.get('text', '')}\n")
        elif b_type == "PARAGRAPH":
            body.append(f"{payload.get('text', '')}\n")
        elif b_type == "CODE":
            body.append(
                f"```{payload.get('language', '')}\n{payload.get('code', '')}\n```\n"
            )
        elif b_type == "IMAGE":
            caption = payload.get("alt") or payload.get("caption") or "image"
            safe_url = sanitize_url(payload.get("url", ""))
            body.append(f"![{caption}]({safe_url})\n")
        elif b_type == "QUOTE":
            quote_line = f"> {payload.get('text', '')}"
            author = payload.get("author") or payload.get("citation")
            if author:
                quote_line += f"\n> — *{author}*"
            body.append(quote_line + "\n")
        elif b_type == "SECTION":
            variant = str(payload.get("variant") or "").lower()
            if variant == "divider":
                body.append("\n---\n")
            elif variant == "list":
                items = payload.get("items") or []
                prefix_fn = (
                    (lambda i: f"{i}. ") if payload.get("ordered") else (lambda _i: "- ")
                )
                body.append(
                    "\n".join(
                        f"{prefix_fn(i)}{item}" for i, item in enumerate(items, start=1)
                    )
                    + "\n"
                )
            elif variant in ("hero", "features", "stats", "cta", "faq", "contact"):
                sec_title = payload.get("title", "")
                sec_body = payload.get("text", "")
                items = payload.get("landingItems") or []
                lines = ["\n---"]
                if sec_title:
                    lines.append(f"## {sec_title}\n")
                if sec_body:
                    lines.append(f"{sec_body}\n")
                for item in items:
                    if isinstance(item, dict):
                        badge = f"{item['badge']} " if item.get("badge") else ""
                        lines.append(f"- **{badge}{item.get('title', '')}**: {item.get('description', '')}")
                if payload.get("ctaLabel"):
                    lines.append(f"\n[{payload.get('ctaLabel')}]({sanitize_url(payload.get('ctaUrl')) or '#'})\n")
                body.append("\n".join(lines) + "\n")
            else:
                sec_title = payload.get("title", "")
                sec_body = payload.get("text", "")
                body.append(f"\n---\n### {sec_title}\n\n{sec_body}\n")

        serialized.append(
            {
                "index": idx,
                "block_id": b.block_id,
                "block_type": b_type,
                "order_index": b.order_index,
                "content_payload": payload,
                "style_config": b.style_config or {},
            }
        )
    return body, serialized


class AstroSourceTransformer:
    def transform(
        self,
        page_id: str,
        slug: str,
        content_type: str,
        blocks: List[CanvasBlock],
        metadata: Dict[str, Any],
        template: Dict[str, Any],
    ) -> Dict[str, str]:
        metadata = metadata or {}
        template = template or {}
        frontmatter = [
            "---",
            f'page_id: "{page_id}"',
            f'slug: "{slug}"',
            f'content_type: "{content_type}"',
            'layout: "../../layouts/BaseLayout.astro"',
        ]
        for k, v in metadata.items():
            frontmatter.append(f"{k}: {json.dumps(v)}")
        frontmatter.append("---\n")

        body, serialized_blocks = serialize_blocks(blocks)
        content = "\n".join(frontmatter) + "\n".join(body)
        render_spec = {
            "page_id": page_id,
            "slug": slug,
            "content_type": content_type,
            "metadata": metadata,
            "template": template,
            "blocks": serialized_blocks,
        }

        return {
            "src/pages/index.md": content,
            "astro.config.mjs": "export default { output: 'static' };\n",
            "metadata.json": json.dumps(
                {"page_id": page_id, "slug": slug, "metadata": metadata}, indent=2
            ),
            "render_spec.json": json.dumps(render_spec, ensure_ascii=False, indent=2),
        }
