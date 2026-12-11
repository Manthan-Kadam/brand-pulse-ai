import json
import uuid
from pydantic import BaseModel, Field

from app.config import Settings
from app.schemas import (
    BrandColor,
    BrandProfile,
    CompetitorInfo,
    ExtractionSignals,
    ProductOrService,
    VisualTheme,
)
from app.services.ai_client import generate_structured, search_web_context
from app.services.scraper import ScrapedSiteData


class _AIBrandSynthesis(BaseModel):
    brand_name: str
    tagline: str | None = None
    business_description: str
    industry: str
    products_and_services: list[ProductOrService] = Field(default_factory=list)
    target_audience: list[str] = Field(default_factory=list)
    visual_theme: VisualTheme
    refined_color_names: list[BrandColor] = Field(default_factory=list)
    competitor_search_query: str


class _AICompetitorList(BaseModel):
    competitors: list[CompetitorInfo] = Field(default_factory=list, min_length=1)


_BRAND_SYSTEM_PROMPT = """You are a senior brand strategist and web intelligence analyst.
Given real scraped website text, headings, navigation links, and CSS-extracted colors/typography,
synthesize an accurate, strictly evidence-grounded Brand Profile.

Rules:
- Base every claim strictly on the scraped website data provided. Never invent fake products or claims.
- Keep `business_description` crisp, clear, and informative (2-4 sentences).
- Extract 3 to 8 concrete `products_and_services` from the site's actual offerings.
- Identify 3 to 5 specific `target_audience` segments.
- For `refined_color_names`, preserve the exact HEX codes extracted from CSS, assign each a descriptive human name (e.g., "Electric Indigo", "Midnight Slate"), and ensure roles are accurate (Primary, Secondary, Accent, Background, Text, Surface).
- For `competitor_search_query`, output a concise search query like "<brand_name> competitors <industry> alternatives" to look up real competitors.
"""

_COMPETITOR_SYSTEM_PROMPT = """You are a competitive market researcher.
Given a brand's profile and optional live web search results, identify 4 to 6 real, active direct or close competitors.

Rules:
- Never include the target brand itself.
- Provide valid official domains and HTTPS URLs.
- For each competitor, give a concise 1-sentence `description` and a clear `differentiator` explaining how they compare to the target brand.
"""


async def synthesize_brand_profile(
    *,
    scraped: ScrapedSiteData,
    settings: Settings,
    override_provider: str | None = None,
    override_api_key: str | None = None,
    cf_account_id: str | None = None,
    cf_api_token: str | None = None,
    progress_cb=None,
) -> BrandProfile:
    if progress_cb:
        await progress_cb("analyzing", "Analyzing brand identity, offerings, and audience with AI...")

    context_payload = {
        "url": scraped.final_url,
        "domain": scraped.domain,
        "title": scraped.title,
        "og_site_name": scraped.og_site_name,
        "meta_description": scraped.meta_description,
        "og_description": scraped.og_description,
        "headings": scraped.headings[:20],
        "navigation_links": scraped.nav_links[:20],
        "extracted_colors": [c.model_dump() for c in scraped.colors],
        "extracted_typography": scraped.typography.model_dump(),
        "is_dark_mode_site": scraped.is_dark_mode_brand,
        "homepage_text": scraped.main_text[:9000],
        "subpages_text": "\n\n".join(scraped.subpages_text)[:6000],
    }

    synthesis = await generate_structured(
        settings=settings,
        schema=_AIBrandSynthesis,
        system_prompt=_BRAND_SYSTEM_PROMPT,
        user_prompt=(
            "Analyze the following scraped website data and produce the structured brand profile:\n\n"
            + json.dumps(context_payload, ensure_ascii=False)
        ),
        override_provider=override_provider,
        override_api_key=override_api_key,
        cf_account_id=cf_account_id,
        cf_api_token=cf_api_token,
        temperature=0.25,
    )

    if progress_cb:
        await progress_cb("competitors", "Discovering relevant market competitors...")

    search_query = (
        synthesis.competitor_search_query
        or f"{synthesis.brand_name} competitors {synthesis.industry}"
    )
    web_snippets = await search_web_context(
        query=search_query,
        settings=settings,
        override_provider=override_provider,
        override_api_key=override_api_key,
    )

    comp_prompt = (
        f"Target Brand: {synthesis.brand_name} ({scraped.domain})\n"
        f"Industry: {synthesis.industry}\n"
        f"Description: {synthesis.business_description}\n"
        f"Offerings: {', '.join(p.name for p in synthesis.products_and_services[:6])}\n\n"
    )
    if web_snippets:
        comp_prompt += f"Live Web Search Results:\n{web_snippets}\n\n"
    comp_prompt += "Return 4-6 relevant real-world competitors."

    competitor_result = await generate_structured(
        settings=settings,
        schema=_AICompetitorList,
        system_prompt=_COMPETITOR_SYSTEM_PROMPT,
        user_prompt=comp_prompt,
        override_provider=override_provider,
        override_api_key=override_api_key,
        cf_account_id=cf_account_id,
        cf_api_token=cf_api_token,
        temperature=0.2,
    )

    # Preserve CSS-extracted hex codes if LLM altered them; enrich names if matched
    final_colors = scraped.colors
    if synthesis.refined_color_names:
        extracted_hexes = {c.hex.upper() for c in scraped.colors}
        valid_refined = [
            c for c in synthesis.refined_color_names if c.hex.upper() in extracted_hexes
        ]
        if len(valid_refined) >= 3:
            final_colors = valid_refined

    visual_theme = synthesis.visual_theme
    visual_theme.is_dark_mode_brand = scraped.is_dark_mode_brand

    return BrandProfile(
        id=str(uuid.uuid4()),
        url=scraped.final_url,
        domain=scraped.domain,
        brand_name=synthesis.brand_name,
        tagline=synthesis.tagline,
        business_description=synthesis.business_description,
        industry=synthesis.industry,
        products_and_services=synthesis.products_and_services,
        target_audience=synthesis.target_audience,
        logo=scraped.logo,
        brand_colors=final_colors,
        typography=scraped.typography,
        visual_theme=visual_theme,
        competitors=competitor_result.competitors,
        raw_signals=ExtractionSignals(
            extraction_method=scraped.extraction_method,
            pages_analyzed=scraped.pages_analyzed,
            warnings=scraped.warnings,
        ),
    )
