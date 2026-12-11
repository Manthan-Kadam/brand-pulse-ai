export interface BrandColor {
  hex: string;
  role: string;
  name?: string | null;
}

export interface TypographyInfo {
  heading_font: string;
  body_font: string;
  font_families: string[];
  google_fonts_urls: string[];
}

export interface LogoInfo {
  url?: string | null;
  svg_markup?: string | null;
  data_url?: string | null;
  alt?: string | null;
  source: string;
  background_hint?: string | null;
}

export interface ProductOrService {
  name: string;
  description: string;
  category?: string | null;
}

export interface CompetitorInfo {
  name: string;
  domain: string;
  url: string;
  description: string;
  differentiator: string;
}

export interface VisualTheme {
  style_keywords: string[];
  tone_of_voice: string;
  layout_vibe: string;
  is_dark_mode_brand: boolean;
}

export interface ExtractionSignals {
  extraction_method: string;
  pages_analyzed: string[];
  warnings: string[];
}

export interface BrandProfile {
  id: string;
  url: string;
  domain: string;
  brand_name: string;
  tagline?: string | null;
  business_description: string;
  industry: string;
  products_and_services: ProductOrService[];
  target_audience: string[];
  logo: LogoInfo;
  brand_colors: BrandColor[];
  typography: TypographyInfo;
  visual_theme: VisualTheme;
  competitors: CompetitorInfo[];
  raw_signals: ExtractionSignals;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export type AspectRatio = "1:1" | "4:5" | "16:9";
export type TemplateStyle =
  | "auto"
  | "editorial"
  | "bold_card"
  | "minimal_showcase"
  | "announcement";

export interface PostDesignSpec {
  assistant_reply: string;
  badge_text: string;
  headline: string;
  subheadline: string;
  bullet_points: string[];
  cta_text: string;
  caption: string;
  hashtags: string[];
  visual_mood: string;
  background_prompt: string;
  layout_variant: "editorial" | "bold_card" | "minimal_showcase" | "announcement";
  theme_mode: "brand_dark" | "brand_light" | "gradient_hero";
}

export interface PostGenerationResponse {
  post_id: string;
  design_spec: PostDesignSpec;
  image_data_url: string;
  width: number;
  height: number;
  used_ai_background: boolean;
}

export interface ApiSettingsConfig {
  provider: "auto" | "gemini" | "openai" | "cloudflare";
  apiKey: string;
  cfAccountId?: string;
  cfApiToken?: string;
}

export interface HealthStatus {
  status: string;
  ai_configured: boolean;
  active_provider: string | null;
  cf_image_configured?: boolean;
}

export interface AnalyzeProgressEvent {
  stage: "scraping" | "analyzing" | "competitors";
  message: string;
}
