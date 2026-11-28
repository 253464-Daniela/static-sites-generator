import json
from typing import Any, Dict, List
from src.core.entities import CanvasBlock
from src.slices.generate_sources.adapters.astro_transformer import serialize_blocks


class HugoSourceTransformer:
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
            f"title: {json.dumps(metadata.get('title') or slug)}",
            f'page_id: "{page_id}"',
            f'type: "{content_type}"',
        ]
        for k, v in metadata.items():
            if k == "title":
                continue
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
            "content/_index.md": content,
            "config.toml": f"baseURL = 'http://localhost/'\ntitle = {json.dumps(slug)}\n",
            "render_spec.json": json.dumps(render_spec, ensure_ascii=False, indent=2),
        }
