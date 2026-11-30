from uuid import uuid4

import pytest

from src.config import STORAGE_DIR, get_allowed_origins, validate_security_config


def test_health_is_public_and_internal_endpoints_require_valid_key(
    client, internal_headers
):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "static_pages_generator"}

    missing = client.get("/api/v1/pages")
    assert missing.status_code == 401

    invalid = client.get("/api/v1/pages", headers={"X-Internal-Key": "wrong-key"})
    assert invalid.status_code == 403

    valid = client.get("/api/v1/pages", headers=internal_headers)
    assert valid.status_code == 200


def test_fail_closed_when_internal_key_missing_in_production(
    client, monkeypatch
):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("INTERNAL_SERVICE_KEY", "")
    with pytest.raises(RuntimeError, match="INTERNAL_SERVICE_KEY"):
        validate_security_config()

    res = client.get("/api/v1/pages", headers={"X-Internal-Key": "anything"})
    assert res.status_code == 401


def test_cors_origins_reads_env_and_strips_wildcard_in_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "ALLOWED_ORIGINS", "*, https://cms.vercel.app, https://admin.example.com"
    )
    assert get_allowed_origins() == [
        "https://cms.vercel.app",
        "https://admin.example.com",
    ]


@pytest.mark.parametrize("engine", ["astro", "hugo", "quarto"])
def test_compilers_escape_xss_strip_javascript_urls_and_inject_seo_and_beacon(
    client, internal_headers, engine
):
    slug = f"xss-seo-{engine}-{uuid4().hex[:8]}"
    payload = {
        "document_id": str(uuid4()),
        "slug": slug,
        "content_type": "DEV_BLOG",
        "engine_hint": engine,
        "metadata_values": {
            "title": "Artículo <script>alert(1)</script>",
            "seo_title": "SEO <script>alert(1)</script> Título",
            "seo_desc": 'Descripción segura "con comillas" <img src=x onerror=alert(1)>',
            "canonical_url": "https://example.test/posts/seguro",
            "analytics": {
                "beacon_url": "https://metrics.example.test/v1/beacon.js",
                "site_slug": "mi-sitio",
                "ga4_measurement_id": "G-TEST123",
            },
        },
        "canvas_blocks": [
            {
                "block_id": str(uuid4()),
                "block_type": "HEADING",
                "order_index": 1,
                "content_payload": {
                    "meta": {"level": 2},
                    "text": "Encabezado <script>alert(1)</script>",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "PARAGRAPH",
                "order_index": 2,
                "content_payload": {"text": "Texto <b>normal</b> <script>alert(1)</script>"},
            },
            {
                "block_id": str(uuid4()),
                "block_type": "CODE",
                "order_index": 3,
                "content_payload": {
                    "meta": {"language": "python"},
                    "code": "print('<script>alert(1)</script>')",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "IMAGE",
                "order_index": 4,
                "content_payload": {
                    "url": "javascript:alert(1)",
                    "meta": {"alt": "Alt seguro"},
                    "caption": "Pie <script>alert(1)</script>",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "QUOTE",
                "order_index": 5,
                "content_payload": {
                    "text": "Cita <script>alert(1)</script>",
                    "meta": {"citation": "Autora"},
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 6,
                "content_payload": {
                    "meta": {"variant": "callout"},
                    "callout_variant": "warning",
                    "title": "Aviso",
                    "text": "Cuerpo callout",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 7,
                "content_payload": {
                    "meta": {"variant": "list"},
                    "ordered": True,
                    "items": ["Item 1", "Item <script>alert(1)</script>"],
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 8,
                "content_payload": {"meta": {"variant": "divider"}},
            },
        ],
    }

    create_res = client.post("/api/v1/pages", json=payload, headers=internal_headers)
    assert create_res.status_code == 201, create_res.text
    page_id = create_res.json()["page_id"]
    assert create_res.json()["engine"] == engine
    assert len(create_res.json()["checksum_sha256"]) == 64

    html_res = client.get(
        f"/api/v1/pages/{page_id}/content", headers=internal_headers
    )
    assert html_res.status_code == 200
    html_text = html_res.text

    assert "<script>alert(1)</script>" not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text
    assert "javascript:" not in html_text.lower()
    assert "<title>SEO &lt;script&gt;alert(1)&lt;/script&gt; Título</title>" in html_text
    assert '<meta name="description"' in html_text
    assert '<link rel="canonical" href="https://example.test/posts/seguro">' in html_text
    assert (
        '<script defer src="https://metrics.example.test/v1/beacon.js" data-site="mi-sitio"></script>'
        in html_text
    )
    assert "<ol " in html_text
    assert "<hr " in html_text
    assert "<aside class=\"callout" in html_text
    assert "<blockquote" in html_text


def test_page_lifecycle_list_publish_archive_delete_and_integrity_auto_repair(
    client, internal_headers
):
    doc_id = str(uuid4())
    slug = f"lifecycle-{uuid4().hex[:8]}"
    create_res = client.post(
        "/api/v1/pages",
        headers=internal_headers,
        json={
            "document_id": doc_id,
            "slug": slug,
            "content_type": "LANDING_GENERIC",
            "engine_hint": "astro",
            "metadata_values": {"title": "Página Ciclo de Vida"},
            "canvas_blocks": [
                {
                    "block_id": str(uuid4()),
                    "block_type": "HEADING",
                    "order_index": 1,
                    "content_payload": {"level": 1, "text": "Hola Ciclo"},
                }
            ],
        },
    )
    assert create_res.status_code == 201
    page_id = create_res.json()["page_id"]
    original_sha = create_res.json()["checksum_sha256"]

    listed = client.get(
        "/api/v1/pages?status=COMPLETED", headers=internal_headers
    )
    assert listed.status_code == 200
    assert any(item["page_id"] == page_id for item in listed.json()["items"])

    # Simulate ephemeral disk loss and verify SHA-256 auto-repair
    artifact_file = STORAGE_DIR / page_id / "index.html"
    assert artifact_file.is_file()
    artifact_file.unlink()
    assert not artifact_file.is_file()

    verify_missing = client.get(
        f"/api/v1/pages/{page_id}/verify?auto_repair=false", headers=internal_headers
    )
    assert verify_missing.status_code == 200
    assert verify_missing.json()["status"] == "MISSING"

    verify_repaired = client.get(
        f"/api/v1/pages/{page_id}/verify?auto_repair=true", headers=internal_headers
    )
    assert verify_repaired.status_code == 200
    assert verify_repaired.json()["status"] == "HEALTHY"
    assert verify_repaired.json()["auto_repaired"] is True
    assert verify_repaired.json()["checksum_sha256"] == original_sha
    assert artifact_file.is_file()

    # Slug conflict check for different document_id
    conflict = client.post(
        "/api/v1/pages",
        headers=internal_headers,
        json={
            "document_id": str(uuid4()),
            "slug": slug,
            "content_type": "LANDING_GENERIC",
            "canvas_blocks": [],
        },
    )
    assert conflict.status_code == 409

    # Publish -> cannot delete published -> Archive -> cannot delete archived
    published = client.post(
        f"/api/v1/pages/{page_id}/publish", headers=internal_headers
    )
    assert published.status_code == 200
    assert published.json()["status"] == "PUBLISHED"

    delete_published = client.delete(
        f"/api/v1/pages/{page_id}", headers=internal_headers
    )
    assert delete_published.status_code == 409

    archived = client.post(
        f"/api/v1/pages/{page_id}/archive", headers=internal_headers
    )
    assert archived.status_code == 200
    assert archived.json()["status"] == "ARCHIVED"

    # Draft/COMPLETED page can be deleted cleanly
    deletable_res = client.post(
        "/api/v1/pages",
        headers=internal_headers,
        json={
            "document_id": str(uuid4()),
            "slug": f"deletable-{uuid4().hex[:8]}",
            "content_type": "LANDING_GENERIC",
            "canvas_blocks": [],
        },
    )
    assert deletable_res.status_code == 201
    deletable_id = deletable_res.json()["page_id"]

    deleted = client.delete(
        f"/api/v1/pages/{deletable_id}", headers=internal_headers
    )
    assert deleted.status_code == 204
    assert (
        client.get(f"/api/v1/pages/{deletable_id}", headers=internal_headers).status_code
        == 404
    )


def test_landing_sections_code_copy_and_metadata_hiding(client, internal_headers):
    slug = f"landing-sections-{uuid4().hex[:8]}"
    payload = {
        "document_id": str(uuid4()),
        "slug": slug,
        "content_type": "LANDING_GENERIC",
        "engine_hint": "astro",
        "frozen_template": {
            "blog_layer": {
                "accentColor": "#10b981",
                "surfaceBg": "#fefce8",
                "headingFont": "Georgia, serif",
            }
        },
        "metadata_values": {
            "title": "Mi Producto",
            "description": "Resumen de producto",
            "author": "Autor Oculto",
            "show_toc": True,
            "typography": {"bodyFont": "Inter, sans-serif", "fontSize": 18},
        },
        "canvas_blocks": [
            {
                "block_id": str(uuid4()),
                "block_type": "HEADING",
                "order_index": 1,
                "content_payload": {"level": 2, "text": "Introducción"},
            },
            {
                "block_id": str(uuid4()),
                "block_type": "CODE",
                "order_index": 2,
                "content_payload": {
                    "language": "ts",
                    "filename": "ejemplo.ts",
                    "code": "const x = 1;",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 3,
                "content_payload": {
                    "variant": "hero",
                    "title": "Hero Principal",
                    "text": "Subtitulo hero",
                    "ctaLabel": "Ir a contacto",
                    "ctaUrl": "#contacto",
                    "secondaryLabel": "Ver FAQ",
                    "secondaryUrl": "#faq",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 4,
                "content_payload": {
                    "variant": "features",
                    "title": "Características",
                    "landingItems": [
                        {"badge": "⚡", "title": "Rápido", "description": "Muy veloz"}
                    ],
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 5,
                "content_payload": {
                    "variant": "stats",
                    "title": "Métricas",
                    "landingItems": [{"title": "99.9%", "description": "Uptime"}],
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 6,
                "content_payload": {
                    "variant": "cta",
                    "title": "Empieza hoy",
                    "text": "Sin costo inicial",
                    "ctaLabel": "Comenzar",
                    "ctaUrl": "#hero",
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 7,
                "content_payload": {
                    "variant": "faq",
                    "title": "Preguntas",
                    "landingItems": [{"title": "¿Gratis?", "description": "Sí"}],
                },
            },
            {
                "block_id": str(uuid4()),
                "block_type": "SECTION",
                "order_index": 8,
                "content_payload": {
                    "variant": "contact",
                    "title": "Contáctanos",
                    "text": "Escríbenos pronto",
                    "ctaLabel": "Enviar",
                    "cite": "hola@example.com",
                },
            },
        ],
    }

    res = client.post("/api/v1/pages", headers=internal_headers, json=payload)
    assert res.status_code == 201
    page_id = res.json()["page_id"]

    artifact_res = client.get(
        f"/api/v1/pages/{page_id}/content", headers=internal_headers
    )
    assert artifact_res.status_code == 200
    html_text = artifact_res.text

    # Landing sections with anchor IDs
    for marker in (
        'id="hero"',
        'id="features"',
        'id="estadisticas"',
        'id="cta"',
        'id="faq"',
        'id="contacto"',
        "hola@example.com",
        "code-copy-btn",
        "code-ln",
        "ejemplo.ts",
    ):
        assert marker in html_text

    # Landing hides blog author and TOC
    assert "Autor Oculto" not in html_text
    assert 'class="toc-box"' not in html_text

    # Template colors and typography applied
    assert "--accent: #10b981;" in html_text
    assert "--surface: #fefce8;" in html_text
    assert "--font-heading: Georgia, serif;" in html_text
    assert "--font-body: Inter, sans-serif;" in html_text
    assert "--font-size-base: 18px;" in html_text
