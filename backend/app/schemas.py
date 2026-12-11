from typing import Literal
from pydantic import BaseModel, Field


class BrandColor(BaseModel):
    hex: str
    role: str
    name: str | None = None


class TypographyInfo(BaseModel):
    heading_font: str = "Inter"
    body_font: str = "Inter"
    font_families: list[str] = Field(default_factory=list)
    google_fonts_urls: list[str] = Field(default_factory=list)


class LogoInfo(BaseModel):
    url: str | None = None
    svg_markup: str | None = None
    data_url: str | None = None
    alt: str | None = None
    source: str = "none"
    background_hint: str | None = None


class ProductOrService(BaseModel):
    name: str
    description: str
    category: str | None = None


class CompetitorInfo(BaseModel):
    name: str
    domain: str
    url: str
    description: str
    differentiator: str


class VisualTheme(BaseModel):
    style_keywords: list[str] = Field(default_factory=list)
    tone_of_voice: str = ""
    layout_vibe: str = ""
    is_dark_mode_brand: bool = False


class ExtractionSignals(BaseModel):
    extraction_method: str = "playwright"
    pages_analyzed: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BrandProfile(BaseModel):
    id: str
    url: str
    domain: str
    brand_name: str
    tagline: str | None = None
    business_description: str
    industry: str
    products_and_services: list[ProductOrService] = Field(default_factory=list)
    target_audience: list[str] = Field(default_factory=list)
    logo: LogoInfo
    brand_colors: list[BrandColor] = Field(default_factory=list)
    typography: TypographyInfo
    visual_theme: VisualTheme
    competitors: list[CompetitorInfo] = Field(default_factory=list)
    raw_signals: ExtractionSignals = Field(default_factory=ExtractionSignals)


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=3, max_length=2048)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class PostGenerationRequest(BaseModel):
    brand_profile: BrandProfile
    prompt: str = Field(..., min_length=1, max_length=2000)
    aspect_ratio: Literal["1:1", "4:5", "16:9"] = "1:1"
    template_style: Literal[
        "auto", "editorial", "bold_card", "minimal_showcase", "announcement"
    ] = "auto"
    chat_history: list[ChatMessage] = Field(default_factory=list)


class PostDesignSpec(BaseModel):
    assistant_reply: str
    badge_text: str
    headline: str
    subheadline: str
    bullet_points: list[str] = Field(default_factory=list)
    cta_text: str
    caption: str
    hashtags: list[str] = Field(default_factory=list)
    visual_mood: str
    background_prompt: str
    layout_variant: Literal[
        "editorial", "bold_card", "minimal_showcase", "announcement"
    ]
    theme_mode: Literal["brand_dark", "brand_light", "gradient_hero"]


class PostGenerationResponse(BaseModel):
    post_id: str
    design_spec: PostDesignSpec
    image_data_url: str
    width: int
    height: int
    used_ai_background: bool = False
