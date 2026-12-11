from fastapi.testclient import TestClient

from app.main import app
from app.schemas import (
    BrandColor,
    BrandProfile,
    LogoInfo,
    PostDesignSpec,
    TypographyInfo,
    VisualTheme,
)
from app.services.post_gen import _build_post_html, _render_pillow_fallback
from app.services.scraper import _clean_font_stack, _cluster_colors, _parse_css_color
from app.services.url_safety import UnsafeURLError, normalize_and_validate_url


def test_url_safety_blocks_private_and_local():
    for bad in [
        "http://localhost:8000",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5",
        "ftp://example.com",
    ]:
        try:
            normalize_and_validate_url(bad)
            assert False, f"Expected UnsafeURLError for {bad}"
        except UnsafeURLError:
            pass


def test_color_parsing_and_clustering():
    assert _parse_css_color("#1e293b") == (30, 41, 59, 1.0)
    assert _parse_css_color("rgb(37, 99, 235)") == (37, 99, 235, 1.0)
    assert _parse_css_color("transparent") is None

    samples = [
        {"bg": "rgb(255, 255, 255)", "fg": "rgb(15, 23, 42)", "border": "", "roleHint": "body", "weight": 8},
        {"bg": "rgb(37, 99, 235)", "fg": "rgb(255, 255, 255)", "border": "", "roleHint": "interactive", "weight": 4},
        {"bg": "rgb(16, 185, 129)", "fg": "rgb(255, 255, 255)", "border": "", "roleHint": "interactive", "weight": 3},
    ]
    palette, is_dark = _cluster_colors(samples, [])
    assert is_dark is False
    hexes = [c.hex for c in palette]
    assert "#2563EB" in hexes
    assert "#FFFFFF" in hexes


def test_clean_font_stack():
    assert _clean_font_stack('"Plus Jakarta Sans", Inter, system-ui, sans-serif') == [
        "Plus Jakarta Sans",
        "Inter",
    ]


def test_post_html_and_pillow_fallback():
    brand = BrandProfile(
        id="test-1",
        url="https://example.com",
        domain="example.com",
        brand_name="Example Co",
        business_description="Cloud analytics platform.",
        industry="SaaS",
        logo=LogoInfo(source="none"),
        brand_colors=[BrandColor(hex="#2563EB", role="Primary")],
        typography=TypographyInfo(heading_font="Inter", body_font="Inter"),
        visual_theme=VisualTheme(style_keywords=["Modern"], tone_of_voice="Clear"),
    )
    spec = PostDesignSpec(
        assistant_reply="Created a recap card.",
        badge_text="RECAP",
        headline="A Big Year of Growth",
        subheadline="Helping teams ship faster with real-time insights.",
        bullet_points=["Fast setup", "Live metrics"],
        cta_text="Learn More",
        caption="Here is our recap.",
        hashtags=["#SaaS"],
        visual_mood="Clean tech",
        background_prompt="Blue gradient glow",
        layout_variant="editorial",
        theme_mode="brand_dark",
    )
    html_doc = _build_post_html(
        brand=brand, spec=spec, width=1080, height=1080, ai_bg_data_url=None
    )
    assert "Example Co" in html_doc
    assert "#2563EB" in html_doc

    png_bytes = _render_pillow_fallback(brand, spec, 1080, 1080)
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"


def test_health_and_validation_endpoints():
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "ai_configured" in data

    bad_resp = client.post("/api/analyze", json={"url": "http://127.0.0.1:8080"})
    assert bad_resp.status_code == 400


def test_cloudflare_flux_payload_handling(monkeypatch):
    import asyncio
    import httpx
    from app.config import Settings
    from app.services.ai_client import generate_background_image

    class DummyResponse:
        status_code = 200
        headers = {"content-type": "application/json"}
        content = b""

        def json(self):
            return {"success": True, "result": {"image": "ZmFrZWpwZWc="}}

    class DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            assert "@cf/black-forest-labs/flux-1-schnell" in url
            assert headers["Authorization"] == "Bearer test-cf-token"
            assert json["steps"] == 6
            return DummyResponse()

    monkeypatch.setattr(httpx, "AsyncClient", DummyClient)
    s = Settings(
        cloudflare_account_id="acc123",
        cloudflare_api_token="test-cf-token",
        image_provider="cloudflare",
    )
    out = asyncio.run(
        generate_background_image(
            prompt="minimal indigo abstract backdrop",
            aspect_ratio="1:1",
            settings=s,
        )
    )
    assert out == "data:image/jpeg;base64,ZmFrZWpwZWc="


def test_coerce_for_schema_unwraps_list_strings():
    from app.services.ai_client import _coerce_for_schema
    from app.services.analyzer import _AIBrandSynthesis

    coerced = _coerce_for_schema(
        {
            "brand_name": ["Canva"],
            "tagline": None,
            "business_description": "Visual design platform.",
            "industry": "Design SaaS",
            "products_and_services": [],
            "target_audience": "Creators, Marketing teams",
            "visual_theme": {
                "style_keywords": ["Vibrant"],
                "tone_of_voice": "Friendly",
                "layout_vibe": "Modern",
                "is_dark_mode_brand": False,
            },
            "refined_color_names": [],
            "competitor_search_query": "Canva competitors",
        },
        _AIBrandSynthesis,
    )
    validated = _AIBrandSynthesis.model_validate(coerced)
    assert validated.brand_name == "Canva"
    assert validated.target_audience == ["Creators", "Marketing teams"]

    from app.services.analyzer import _AICompetitorList

    comp_coerced = _coerce_for_schema(
        {
            "results": [
                {
                    "name": "Figma",
                    "domain": "figma.com",
                    "url": "https://figma.com",
                    "description": "Collaborative design platform.",
                    "differentiator": "Focused on UI/UX product design.",
                }
            ]
        },
        _AICompetitorList,
    )
    comp_validated = _AICompetitorList.model_validate(comp_coerced)
    assert len(comp_validated.competitors) == 1
    assert comp_validated.competitors[0].name == "Figma"

    from app.services.ai_client import _inline_json_schema

    inlined = _inline_json_schema(_AICompetitorList)
    assert "$defs" not in inlined
    assert inlined["properties"]["competitors"]["items"]["type"] == "object"


def test_gemini_503_auto_failover_to_cloudflare(monkeypatch):
    import asyncio
    from pydantic import BaseModel
    from app.config import Settings
    from app.services import ai_client

    class DummyOut(BaseModel):
        name: str

    def failing_gemini(**kwargs):
        raise ai_client.AIProviderError("Gemini request failed: 503 UNAVAILABLE")

    def ok_cloudflare(**kwargs):
        assert "api.cloudflare.com" in (kwargs.get("base_url") or "")
        return DummyOut(name="FallbackOK")

    monkeypatch.setattr(ai_client, "_gemini_structured", failing_gemini)
    monkeypatch.setattr(ai_client, "_openai_structured", ok_cloudflare)

    s = Settings(
        ai_provider="auto",
        gemini_api_key="AIza-fake",
        cloudflare_account_id="acc123",
        cloudflare_api_token="cf-tok",
    )
    res = asyncio.run(
        ai_client.generate_structured(
            settings=s,
            schema=DummyOut,
            system_prompt="sys",
            user_prompt="usr",
        )
    )
    assert res.name == "FallbackOK"


def test_white_svg_logo_gets_contrasting_background():
    from app.services.scraper import _infer_logo_background

    white_svg = '<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0" fill="#fff"/></svg>'
    bg = _infer_logo_background(
        data_url="data:image/svg+xml;base64,abc",
        svg_markup=white_svg,
        bg_hint_css=None,
        colors=[BrandColor(hex="#7D2AE8", role="Primary")],
        is_dark_site=False,
    )
    assert bg == "#7D2AE8"
