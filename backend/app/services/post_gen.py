import asyncio
import base64
import html
import io
import json
import uuid
from PIL import Image, ImageDraw, ImageFont

from app.config import Settings
from app.schemas import (
    BrandProfile,
    PostDesignSpec,
    PostGenerationRequest,
    PostGenerationResponse,
)
from app.services.ai_client import generate_background_image, generate_structured

ASPECT_DIMENSIONS = {
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
    "16:9": (1200, 675),
}

_POST_DESIGN_SYSTEM_PROMPT = """You are an award-winning brand creative director designing scroll-stopping social media posts for Instagram and LinkedIn.
Given a Brand Profile, recent chat history, and the user's prompt, craft a visually striking post concept and caption.

Rules:
- Honor the user's occasion, festival, or campaign theme (e.g., Christmas, Diwali, New Year, Sale, Recap, Launch) while weaving in the brand's actual products/services and tone.
- Keep `badge_text` crisp and short (2-3 words, uppercase-ready, e.g. "MERRY CHRISTMAS", "YEAR IN REVIEW", "NEW RELEASE").
- Keep `headline` bold, punchy, and short (3-7 words max) so it has huge visual impact.
- Keep `subheadline` concise and engaging (8-16 words max).
- Provide at most 2-3 ultra-short `bullet_points` (2-4 words each, e.g. "100+ Festive Templates", "1-Click Brand Magic"), or 0 bullets for cleaner visual posters.
- Keep `cta_text` short and action-oriented (2-3 words, e.g. "Start Designing", "Explore Now").
- Write an engaging `caption` (2 short paragraphs) + 4-6 relevant `hashtags`.
- Write a vivid `background_prompt` for a commercial visual scene (for example, for Christmas: cozy glowing Christmas tree lights, wrapped designer gift boxes, warm golden bokeh, festive pine accents, ultra-clean studio photography styled in the brand's color mood). Must contain NO text, NO words, NO letters, and NO logos.
- Choose `layout_variant`:
  - `"editorial"`: Split visual showcase (dedicated vibrant image frame + clean brand typography panel). Best when showcasing a scene, festival, or product.
  - `"bold_card"`: Full-bleed vibrant artwork with a sleek frosted glass card.
  - `"minimal_showcase"`: Clean centered editorial poster.
  - `"announcement"`: High-impact full-bleed hero banner with bold bottom-aligned typography.
- `assistant_reply`: 1-2 friendly sentences explaining the post you created.
"""


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return (37, 99, 235)


def _contrast_text_for(bg_hex: str) -> str:
    r, g, b = _hex_to_rgb(bg_hex)
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    return "#0F172A" if lum > 0.56 else "#F8FAFC"


def _pick_brand_palette(brand: BrandProfile, theme_mode: str) -> dict[str, str]:
    by_role = {c.role.lower(): c.hex for c in brand.brand_colors}
    primary = by_role.get("primary") or (
        brand.brand_colors[0].hex if brand.brand_colors else "#4F46E5"
    )
    secondary = by_role.get("secondary") or (
        brand.brand_colors[1].hex if len(brand.brand_colors) > 1 else "#06B6D4"
    )
    accent = by_role.get("accent") or secondary
    site_bg = by_role.get("background") or (
        "#0B1120" if brand.visual_theme.is_dark_mode_brand else "#FFFFFF"
    )

    if theme_mode == "brand_light":
        bg = "#F8FAFC" if _contrast_text_for(site_bg) == "#F8FAFC" else site_bg
        fg = "#0F172A"
        muted = "rgba(15, 23, 42, 0.72)"
        glass_bg = "rgba(255, 255, 255, 0.84)"
        glass_border = "rgba(15, 23, 42, 0.12)"
    elif theme_mode == "gradient_hero":
        bg = primary
        fg = _contrast_text_for(primary)
        muted = (
            "rgba(15, 23, 42, 0.78)"
            if fg == "#0F172A"
            else "rgba(248, 250, 252, 0.86)"
        )
        glass_bg = (
            "rgba(255, 255, 255, 0.72)"
            if fg == "#0F172A"
            else "rgba(10, 15, 30, 0.58)"
        )
        glass_border = (
            "rgba(15, 23, 42, 0.14)"
            if fg == "#0F172A"
            else "rgba(255, 255, 255, 0.22)"
        )
    else:  # brand_dark (crisp editorial dark)
        bg = "#090D1A" if _contrast_text_for(site_bg) == "#0F172A" else site_bg
        fg = "#F8FAFC"
        muted = "rgba(248, 250, 252, 0.80)"
        glass_bg = "rgba(10, 15, 30, 0.66)"
        glass_border = "rgba(255, 255, 255, 0.18)"

    if theme_mode == "gradient_hero":
        cta_bg = fg
        cta_fg = _contrast_text_for(fg)
    else:
        cta_bg = primary
        cta_fg = _contrast_text_for(primary)

    return {
        "primary": primary,
        "secondary": secondary,
        "accent": accent,
        "site_bg": site_bg,
        "bg": bg,
        "fg": fg,
        "muted": muted,
        "glass_bg": glass_bg,
        "glass_border": glass_border,
        "cta_bg": cta_bg,
        "cta_fg": cta_fg,
    }


def _build_post_html(
    *,
    brand: BrandProfile,
    spec: PostDesignSpec,
    width: int,
    height: int,
    ai_bg_data_url: str | None,
) -> str:
    pal = _pick_brand_palette(brand, spec.theme_mode)
    heading_font = brand.typography.heading_font or "Plus Jakarta Sans"
    body_font = brand.typography.body_font or "Inter"

    font_links = "\n".join(
        f'<link rel="stylesheet" href="{html.escape(u)}" />'
        for u in brand.typography.google_fonts_urls
    )
    fallback_google = (
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" />'
    )

    logo_box_bg = brand.logo.background_hint or pal["site_bg"]

    if brand.logo.data_url:
        logo_html = (
            f'<div class="logo-box">'
            f'<img src="{brand.logo.data_url}" alt="{html.escape(brand.brand_name)}" />'
            f"</div>"
        )
    else:
        initials = html.escape(brand.brand_name[:2].upper())
        logo_html = f'<div class="logo-fallback">{initials}</div>'

    bullets_html = ""
    if spec.bullet_points:
        items = "".join(
            f'<div class="chip"><span class="chip-dot"></span><span>{html.escape(b)}</span></div>'
            for b in spec.bullet_points[:3]
        )
        bullets_html = f'<div class="chips">{items}</div>'

    is_landscape = width > height
    is_portrait = height > width
    use_split_showcase = bool(ai_bg_data_url) and spec.layout_variant in (
        "editorial",
        "minimal_showcase",
    )

    headline_size = (
        "50px"
        if use_split_showcase and not is_portrait
        else ("54px" if is_landscape else ("66px" if len(spec.headline) < 38 else "56px"))
    )

    if use_split_showcase and ai_bg_data_url:
        # High-craft Split Layout: crisp brand panel + vivid un-dimmed AI visual frame
        split_direction = "column" if is_portrait else "row"
        media_flex = "0 0 46%" if not is_portrait else "0 0 44%"
        text_flex = "1"
        body_markup = f"""
        <div class="split-shell" style="flex-direction: {split_direction};">
          <div class="split-content" style="flex: {text_flex};">
            <div class="top-row">
              {logo_html}
              <div class="badge"><span class="badge-dot"></span><span>{html.escape(spec.badge_text)}</span></div>
            </div>
            <div class="copy-stack">
              <h1>{html.escape(spec.headline)}</h1>
              <p class="sub">{html.escape(spec.subheadline)}</p>
              {bullets_html}
            </div>
            <div class="bottom-row">
              <div class="cta-btn"><span>{html.escape(spec.cta_text)}</span><span>&rarr;</span></div>
              <span class="domain-tag">{html.escape(brand.domain)}</span>
            </div>
          </div>
          <div class="split-media" style="flex: {media_flex};">
            <img src="{ai_bg_data_url}" alt="Campaign artwork" />
            <div class="media-shine"></div>
            <div class="media-tag">
              <span class="swatch-mini" style="background:{pal["primary"]};"></span>
              <span class="swatch-mini" style="background:{pal["secondary"]};"></span>
              <span>{html.escape(brand.brand_name)}</span>
            </div>
          </div>
        </div>
        """
    else:
        # Full-bleed Hero Poster (keeps AI artwork vibrant at top/sides with editorial bottom gradient)
        bg_layer = ""
        if ai_bg_data_url:
            bg_layer = f"""
            <img class="full-bg" src="{ai_bg_data_url}" alt="Campaign visual" />
            <div class="hero-vignette"></div>
            """
        else:
            bg_layer = """
            <div class="orb orb-1"></div>
            <div class="orb orb-2"></div>
            <div class="ring-decor"></div>
            """

        card_class = "glass-panel" if spec.layout_variant == "bold_card" else "open-panel"
        align_center = spec.layout_variant == "minimal_showcase"

        body_markup = f"""
        {bg_layer}
        <div class="poster-shell">
          <div class="top-row">
            <div class="brand-lockup">
              {logo_html}
              <div class="brand-meta">
                <span class="brand-name">{html.escape(brand.brand_name)}</span>
                <span class="brand-domain">{html.escape(brand.domain)}</span>
              </div>
            </div>
            <div class="badge"><span class="badge-dot"></span><span>{html.escape(spec.badge_text)}</span></div>
          </div>

          <div class="{card_class}" style="text-align: {'center' if align_center else 'left'}; align-items: {'center' if align_center else 'flex-start'};">
            <h1>{html.escape(spec.headline)}</h1>
            <p class="sub">{html.escape(spec.subheadline)}</p>
            {bullets_html}
            <div class="bottom-row" style="width: 100%; margin-top: 10px;">
              <div class="cta-btn"><span>{html.escape(spec.cta_text)}</span><span>&rarr;</span></div>
              <div class="palette-dots">
                <span class="swatch-mini" style="background:{pal["primary"]};"></span>
                <span class="swatch-mini" style="background:{pal["secondary"]};"></span>
                <span class="swatch-mini" style="background:{pal["accent"]};"></span>
              </div>
            </div>
          </div>
        </div>
        """

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8" />
{fallback_google}
{font_links}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px;
    height: {height}px;
    overflow: hidden;
    font-family: "{html.escape(body_font)}", "Inter", -apple-system, BlinkMacSystemFont, sans-serif;
    background: {pal["bg"]};
    color: {pal["fg"]};
    position: relative;
  }}

  /* Full-bleed background & ambient depth */
  .full-bg {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    z-index: 0;
  }}
  .hero-vignette {{
    position: absolute;
    inset: 0;
    z-index: 1;
    background:
      linear-gradient(180deg, rgba(7, 10, 20, 0.52) 0%, rgba(7, 10, 20, 0.14) 38%, rgba(7, 10, 20, 0.86) 80%, rgba(7, 10, 20, 0.94) 100%);
  }}
  .orb {{
    position: absolute;
    border-radius: 999px;
    filter: blur(90px);
    opacity: 0.55;
    z-index: 0;
  }}
  .orb-1 {{
    width: 520px;
    height: 520px;
    top: -120px;
    right: -80px;
    background: {pal["primary"]};
  }}
  .orb-2 {{
    width: 460px;
    height: 460px;
    bottom: -140px;
    left: -100px;
    background: {pal["secondary"]};
  }}
  .ring-decor {{
    position: absolute;
    width: 680px;
    height: 680px;
    right: -180px;
    top: -180px;
    border-radius: 999px;
    border: 1.5px solid {pal["glass_border"]};
    z-index: 1;
  }}

  /* Poster Shell */
  .poster-shell {{
    position: relative;
    z-index: 2;
    width: {width}px;
    height: {height}px;
    padding: {"48px 56px" if is_landscape else "60px"};
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}

  /* Split Showcase Shell */
  .split-shell {{
    position: relative;
    z-index: 2;
    width: {width}px;
    height: {height}px;
    padding: 36px;
    gap: 28px;
    display: flex;
    background:
      radial-gradient(circle at 10% 10%, {pal["primary"]}26 0%, transparent 45%),
      radial-gradient(circle at 90% 90%, {pal["secondary"]}24 0%, transparent 48%),
      {pal["bg"]};
  }}
  .split-content {{
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 20px 14px;
    gap: 24px;
  }}
  .split-media {{
    position: relative;
    border-radius: 28px;
    overflow: hidden;
    border: 1.5px solid {pal["glass_border"]};
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.35);
  }}
  .split-media img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }}
  .media-shine {{
    position: absolute;
    inset: 0;
    background: linear-gradient(180deg, transparent 62%, rgba(0, 0, 0, 0.45) 100%);
  }}
  .media-tag {{
    position: absolute;
    bottom: 18px;
    left: 18px;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 14px;
    border-radius: 999px;
    background: rgba(10, 15, 30, 0.72);
    backdrop-filter: blur(12px);
    border: 1px solid rgba(255, 255, 255, 0.18);
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 600;
  }}

  .top-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    flex-wrap: wrap;
  }}
  .brand-lockup {{
    display: flex;
    align-items: center;
    gap: 14px;
  }}
  .logo-box {{
    background: {logo_box_bg};
    padding: 9px 15px;
    border-radius: 14px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.18);
    border: 1px solid rgba(255, 255, 255, 0.14);
    max-width: 175px;
    height: 54px;
  }}
  .logo-box img {{
    max-height: 36px;
    max-width: 145px;
    object-fit: contain;
  }}
  .logo-fallback {{
    width: 50px;
    height: 50px;
    border-radius: 14px;
    background: linear-gradient(135deg, {pal["primary"]}, {pal["secondary"]});
    color: #FFFFFF;
    font-weight: 800;
    font-size: 20px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .brand-meta {{
    display: flex;
    flex-direction: column;
    color: #F8FAFC;
    text-shadow: 0 2px 10px rgba(0, 0, 0, 0.4);
  }}
  .brand-name {{
    font-size: 19px;
    font-weight: 700;
  }}
  .brand-domain {{
    font-size: 14px;
    opacity: 0.82;
  }}
  .badge {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 9px 16px;
    border-radius: 999px;
    background: {pal["glass_bg"]};
    border: 1.5px solid {pal["glass_border"]};
    backdrop-filter: blur(14px);
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: {pal["fg"] if use_split_showcase else "#F8FAFC"};
  }}
  .badge-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: {pal["accent"]};
    box-shadow: 0 0 12px {pal["accent"]};
  }}

  .copy-stack {{
    display: flex;
    flex-direction: column;
    gap: 18px;
  }}
  .glass-panel {{
    display: flex;
    flex-direction: column;
    gap: 18px;
    padding: 36px 40px;
    border-radius: 28px;
    background: rgba(9, 13, 26, 0.64);
    border: 1.5px solid rgba(255, 255, 255, 0.18);
    backdrop-filter: blur(20px);
    color: #F8FAFC;
    box-shadow: 0 24px 60px rgba(0, 0, 0, 0.36);
  }}
  .open-panel {{
    display: flex;
    flex-direction: column;
    gap: 18px;
    color: #F8FAFC;
  }}
  h1 {{
    font-family: "{html.escape(heading_font)}", "Plus Jakarta Sans", sans-serif;
    font-size: {headline_size};
    font-weight: 800;
    line-height: 1.07;
    letter-spacing: -0.03em;
  }}
  .sub {{
    font-size: {"21px" if use_split_showcase else ("22px" if is_landscape else "25px")};
    line-height: 1.42;
    font-weight: 500;
    color: {pal["muted"] if use_split_showcase else "rgba(248, 250, 252, 0.88)"};
  }}
  .chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }}
  .chip {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 9px 15px;
    border-radius: 12px;
    background: {pal["glass_bg"] if use_split_showcase else "rgba(255, 255, 255, 0.12)"};
    border: 1px solid {pal["glass_border"] if use_split_showcase else "rgba(255, 255, 255, 0.2)"};
    backdrop-filter: blur(10px);
    font-size: 16px;
    font-weight: 600;
  }}
  .chip-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: {pal["primary"]};
  }}
  .bottom-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }}
  .cta-btn {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 15px 26px;
    border-radius: 14px;
    background: linear-gradient(135deg, {pal["primary"]}, {pal["secondary"]});
    color: {_contrast_text_for(pal["primary"])};
    font-size: 19px;
    font-weight: 700;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.28);
  }}
  .domain-tag {{
    font-size: 16px;
    font-weight: 600;
    color: {pal["muted"]};
  }}
  .palette-dots {{
    display: flex;
    align-items: center;
    gap: 7px;
  }}
  .swatch-mini {{
    width: 12px;
    height: 12px;
    border-radius: 999px;
    border: 1px solid rgba(255, 255, 255, 0.45);
  }}
</style>
</head>
<body>
  {body_markup}
</body>
</html>"""


def _render_html_to_png_sync(html_doc: str, width: int, height: int) -> bytes:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = browser.new_page(
                viewport={"width": width, "height": height},
                device_scale_factor=1,
            )
            page.set_content(html_doc, wait_until="networkidle", timeout=15000)
            page.wait_for_timeout(350)
            return page.screenshot(type="png")
        finally:
            browser.close()


def _render_pillow_fallback(
    brand: BrandProfile, spec: PostDesignSpec, width: int, height: int
) -> bytes:
    pal = _pick_brand_palette(brand, spec.theme_mode)
    bg_rgb = _hex_to_rgb(pal["bg"])
    fg_rgb = _hex_to_rgb(pal["fg"])
    primary_rgb = _hex_to_rgb(pal["primary"])

    img = Image.new("RGB", (width, height), bg_rgb)
    draw = ImageDraw.Draw(img)
    draw.rectangle([(0, 0), (width, 16)], fill=primary_rgb)

    font_lg = ImageFont.load_default(size=48)
    font_md = ImageFont.load_default(size=28)
    font_sm = ImageFont.load_default(size=22)

    draw.text((64, 64), brand.brand_name.upper(), fill=primary_rgb, font=font_sm)
    draw.text((64, 120), spec.badge_text.upper(), fill=fg_rgb, font=font_sm)

    words = spec.headline.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if len(test) > 26:
            lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)

    y = 240
    for line in lines[:4]:
        draw.text((64, y), line, fill=fg_rgb, font=font_lg)
        y += 64

    draw.text((64, y + 32), spec.subheadline[:90], fill=fg_rgb, font=font_md)
    draw.rounded_rectangle(
        [(64, height - 140), (380, height - 68)], radius=16, fill=primary_rgb
    )
    draw.text(
        (92, height - 118),
        spec.cta_text,
        fill=_hex_to_rgb(pal["cta_fg"]),
        font=font_sm,
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def generate_social_post(
    *,
    request: PostGenerationRequest,
    settings: Settings,
    override_provider: str | None = None,
    override_api_key: str | None = None,
    cf_account_id: str | None = None,
    cf_api_token: str | None = None,
) -> PostGenerationResponse:
    brand = request.brand_profile
    width, height = ASPECT_DIMENSIONS.get(request.aspect_ratio, (1080, 1080))

    brand_summary = {
        "brand_name": brand.brand_name,
        "domain": brand.domain,
        "tagline": brand.tagline,
        "industry": brand.industry,
        "description": brand.business_description,
        "products_and_services": [p.model_dump() for p in brand.products_and_services[:6]],
        "target_audience": brand.target_audience,
        "colors": [c.model_dump() for c in brand.brand_colors],
        "typography": brand.typography.model_dump(),
        "visual_theme": brand.visual_theme.model_dump(),
    }

    history_lines = "\n".join(
        f"{m.role.upper()}: {m.content}" for m in request.chat_history[-6:]
    )

    user_prompt = (
        f"Brand Profile:\n{json.dumps(brand_summary, ensure_ascii=False)}\n\n"
        f"Requested Aspect Ratio: {request.aspect_ratio} ({width}x{height})\n"
        f"Requested Template Style: {request.template_style}\n"
    )
    if history_lines:
        user_prompt += f"\nRecent Conversation:\n{history_lines}\n"
    user_prompt += f"\nUser Prompt: {request.prompt}"

    spec = await generate_structured(
        settings=settings,
        schema=PostDesignSpec,
        system_prompt=_POST_DESIGN_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        override_provider=override_provider,
        override_api_key=override_api_key,
        cf_account_id=cf_account_id,
        cf_api_token=cf_api_token,
        temperature=0.55,
    )

    if request.template_style != "auto":
        spec.layout_variant = request.template_style

    color_hexes = ", ".join(c.hex for c in brand.brand_colors[:4])
    bg_prompt = (
        f"{spec.background_prompt}. High-craft commercial editorial photography, rich lighting, "
        f"vibrant aesthetic harmonized with {color_hexes}. Strictly no text, no letters, "
        f"no words, no logos, no watermarks."
    )
    ai_bg_data_url = await generate_background_image(
        prompt=bg_prompt,
        aspect_ratio=request.aspect_ratio,
        settings=settings,
        override_provider=override_provider,
        override_api_key=override_api_key,
        cf_account_id=cf_account_id,
        cf_api_token=cf_api_token,
    )

    html_doc = _build_post_html(
        brand=brand,
        spec=spec,
        width=width,
        height=height,
        ai_bg_data_url=ai_bg_data_url,
    )

    try:
        png_bytes = await asyncio.to_thread(
            _render_html_to_png_sync, html_doc, width, height
        )
    except Exception:
        png_bytes = _render_pillow_fallback(brand, spec, width, height)

    b64_png = base64.b64encode(png_bytes).decode("ascii")
    return PostGenerationResponse(
        post_id=str(uuid.uuid4()),
        design_spec=spec,
        image_data_url=f"data:image/png;base64,{b64_png}",
        width=width,
        height=height,
        used_ai_background=ai_bg_data_url is not None,
    )
