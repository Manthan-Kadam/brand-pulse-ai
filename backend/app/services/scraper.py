import asyncio
import base64
import math
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from app.schemas import BrandColor, LogoInfo, TypographyInfo
from app.services.url_safety import UnsafeURLError, normalize_and_validate_url

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

GENERIC_FONTS = {
    "sans-serif",
    "serif",
    "monospace",
    "cursive",
    "fantasy",
    "system-ui",
    "-apple-system",
    "blinkmacsystemfont",
    "segoe ui",
    "roboto",
    "helvetica neue",
    "arial",
    "noto sans",
    "liberation sans",
    "ui-sans-serif",
    "ui-serif",
    "ui-monospace",
    "apple color emoji",
    "segoe ui emoji",
    "segoe ui symbol",
    "noto color emoji",
}

SUBPAGE_KEYWORDS = ("about", "product", "service", "solution", "feature", "pricing", "platform")


@dataclass
class ScrapedSiteData:
    final_url: str
    domain: str
    title: str
    meta_description: str
    og_site_name: str
    og_description: str
    headings: list[str] = field(default_factory=list)
    nav_links: list[str] = field(default_factory=list)
    main_text: str = ""
    subpages_text: list[str] = field(default_factory=list)
    pages_analyzed: list[str] = field(default_factory=list)
    colors: list[BrandColor] = field(default_factory=list)
    typography: TypographyInfo = field(default_factory=TypographyInfo)
    logo: LogoInfo = field(default_factory=LogoInfo)
    is_dark_mode_brand: bool = False
    extraction_method: str = "playwright"
    warnings: list[str] = field(default_factory=list)


_COLOR_EXTRACT_JS = r"""
() => {
  const results = {
    title: document.title || '',
    metaDescription: document.querySelector('meta[name="description"]')?.getAttribute('content') || '',
    ogSiteName: document.querySelector('meta[property="og:site_name"]')?.getAttribute('content') || '',
    ogDescription: document.querySelector('meta[property="og:description"]')?.getAttribute('content') || '',
    ogImage: document.querySelector('meta[property="og:image"]')?.getAttribute('content') || '',
    googleFonts: Array.from(document.querySelectorAll('link[rel="stylesheet"]'))
      .map(l => l.href)
      .filter(h => h && h.includes('fonts.googleapis.com')),
    icons: Array.from(document.querySelectorAll('link[rel*="icon"]'))
      .map(l => ({ href: l.href, rel: l.rel, sizes: l.getAttribute('sizes') || '' })),
    headings: Array.from(document.querySelectorAll('h1, h2, h3'))
      .map(el => el.innerText.trim())
      .filter(Boolean)
      .slice(0, 24),
    navLinks: Array.from(document.querySelectorAll('header a, nav a'))
      .map(a => ({ text: (a.innerText || '').trim(), href: a.href }))
      .filter(x => x.href && x.text && x.text.length < 40)
      .slice(0, 30),
    bodyText: (document.body?.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 14000),
    fonts: {
      h1: '',
      h2: '',
      body: '',
    },
    colorSamples: [],
    cssVarColors: [],
    logoCandidates: [],
  };

  const getStyle = (el) => el ? window.getComputedStyle(el) : null;
  const bodyCs = getStyle(document.body);
  const h1Cs = getStyle(document.querySelector('h1'));
  const h2Cs = getStyle(document.querySelector('h2'));
  results.fonts.body = bodyCs?.fontFamily || '';
  results.fonts.h1 = h1Cs?.fontFamily || results.fonts.body;
  results.fonts.h2 = h2Cs?.fontFamily || results.fonts.h1;

  // Root CSS custom properties that look like colors
  try {
    const rootStyle = getComputedStyle(document.documentElement);
    for (let i = 0; i < document.styleSheets.length; i++) {
      try {
        const rules = document.styleSheets[i].cssRules;
        for (let j = 0; j < Math.min(rules.length, 80); j++) {
          const r = rules[j];
          if (r.selectorText === ':root' && r.style) {
            for (let k = 0; k < r.style.length; k++) {
              const prop = r.style[k];
              if (prop.startsWith('--')) {
                const val = rootStyle.getPropertyValue(prop).trim();
                if (val && (val.startsWith('#') || val.startsWith('rgb'))) {
                  results.cssVarColors.push({ prop, val });
                }
              }
            }
          }
        }
      } catch (e) {}
    }
  } catch (e) {}

  const addSample = (el, roleHint, weight) => {
    if (!el) return;
    const cs = getStyle(el);
    if (!cs) return;
    results.colorSamples.push({
      bg: cs.backgroundColor,
      fg: cs.color,
      border: cs.borderColor,
      roleHint,
      weight,
    });
  };

  addSample(document.documentElement, 'root', 5);
  addSample(document.body, 'body', 8);
  addSample(document.querySelector('header'), 'header', 4);
  addSample(document.querySelector('h1'), 'heading', 4);
  document.querySelectorAll('a, button, [role="button"], [class*="btn"], [class*="cta"], [class*="primary"]')
    .forEach((el, idx) => {
      if (idx < 35) addSample(el, 'interactive', 3);
    });
  document.querySelectorAll('section, main, footer').forEach((el, idx) => {
    if (idx < 10) addSample(el, 'surface', 2);
  });

  // Helper to walk up ancestors for first non-transparent background color
  const findBgHint = (el) => {
    let cur = el;
    while (cur && cur !== document.documentElement) {
      const bg = getStyle(cur)?.backgroundColor || '';
      if (bg && bg !== 'transparent' && !bg.startsWith('rgba(0, 0, 0, 0)') && !bg.endsWith(', 0)')) {
        return bg;
      }
      cur = cur.parentElement;
    }
    return '';
  };

  // Logo candidates inside header/nav/banner
  const headerScopes = Array.from(document.querySelectorAll('header, nav, [role="banner"]'));
  const scopeRoot = headerScopes.length ? document : document.body;
  const imgNodes = headerScopes.length
    ? headerScopes.flatMap(h => Array.from(h.querySelectorAll('img')))
    : Array.from(scopeRoot.querySelectorAll('img'));

  imgNodes.slice(0, 20).forEach((img) => {
    const rect = img.getBoundingClientRect();
    const src = img.currentSrc || img.src || '';
    if (!src) return;
    if ((rect.width < 12 || rect.height < 12) && !src.endsWith('.svg')) return;
    const attrs = `${img.alt} ${img.className} ${img.id} ${src}`.toLowerCase();
    const inHomeLink = !!img.closest('a[href="/"], a[href="./"], a[rel="home"]');
    let score = 10;
    if (attrs.includes('logo') || attrs.includes('brand')) score += 40;
    if (inHomeLink) score += 25;
    if (img.closest('header, nav, [role="banner"]')) score += 15;
    if (rect.top >= 0 && rect.top < 180) score += 10;
    if (rect.width > 400 && rect.height > 200) score -= 20;
    results.logoCandidates.push({
      type: 'img',
      src,
      alt: img.alt || '',
      bgHint: findBgHint(img),
      score,
    });
  });

  const svgNodes = headerScopes.length
    ? headerScopes.flatMap(h => Array.from(h.querySelectorAll('svg')))
    : Array.from(scopeRoot.querySelectorAll('svg'));

  svgNodes.slice(0, 16).forEach((svg) => {
    const rect = svg.getBoundingClientRect();
    if (rect.width < 16 || rect.height < 12 || rect.width > 420 || rect.height > 180) return;
    const attrs = `${svg.getAttribute('class') || ''} ${svg.getAttribute('id') || ''} ${svg.getAttribute('aria-label') || ''}`.toLowerCase();
    const inHomeLink = !!svg.closest('a[href="/"], a[href="./"], a[rel="home"]');
    if (!attrs.includes('logo') && !attrs.includes('brand') && !inHomeLink) return;
    let score = 20;
    if (attrs.includes('logo') || attrs.includes('brand')) score += 35;
    if (inHomeLink) score += 25;
    const clone = svg.cloneNode(true);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    if (!clone.getAttribute('viewBox') && rect.width && rect.height) {
      clone.setAttribute('viewBox', `0 0 ${Math.round(rect.width)} ${Math.round(rect.height)}`);
    }
    const markup = clone.outerHTML;
    if (markup.length < 30000) {
      results.logoCandidates.push({
        type: 'svg',
        svgMarkup: markup,
        alt: svg.getAttribute('aria-label') || '',
        bgHint: findBgHint(svg),
        score,
      });
    }
  });

  return results;
}
"""


def _parse_css_color(value: str) -> tuple[int, int, int, float] | None:
    if not value:
        return None
    v = value.strip().lower()
    if v in {"transparent", "none", "inherit", "initial", "currentcolor"}:
        return None

    hex_match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})", v)
    if hex_match:
        h = hex_match.group(1)
        if len(h) == 3:
            r, g, b = (int(c * 2, 16) for c in h)
            return r, g, b, 1.0
        if len(h) == 6:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0
        if len(h) == 8:
            return (
                int(h[0:2], 16),
                int(h[2:4], 16),
                int(h[4:6], 16),
                int(h[6:8], 16) / 255.0,
            )

    rgb_match = re.match(
        r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,/\s]+([\d.]+%?))?\s*\)",
        v,
    )
    if rgb_match:
        r = int(round(float(rgb_match.group(1))))
        g = int(round(float(rgb_match.group(2))))
        b = int(round(float(rgb_match.group(3))))
        alpha_raw = rgb_match.group(4)
        alpha = 1.0
        if alpha_raw:
            alpha = (
                float(alpha_raw[:-1]) / 100.0
                if alpha_raw.endswith("%")
                else float(alpha_raw)
            )
        if 0 <= r <= 255 and 0 <= g <= 255 and 0 <= b <= 255:
            return r, g, b, alpha
    return None


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02X}{g:02X}{b:02X}"


def _saturation(r: int, g: int, b: int) -> float:
    mx = max(r, g, b) / 255.0
    mn = min(r, g, b) / 255.0
    if mx == mn:
        return 0.0
    l = (mx + mn) / 2.0
    d = mx - mn
    return d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)


def _luminance(r: int, g: int, b: int) -> float:
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def _color_distance(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(c1, c2)))


def _cluster_colors(
    color_samples: list[dict], css_vars: list[dict]
) -> tuple[list[BrandColor], bool]:
    bg_scores: dict[tuple[int, int, int], float] = {}
    text_scores: dict[tuple[int, int, int], float] = {}
    accent_scores: dict[tuple[int, int, int], float] = {}

    for sample in color_samples:
        role = sample.get("roleHint", "")
        weight = float(sample.get("weight", 1))
        for field_name in ("bg", "fg", "border"):
            parsed = _parse_css_color(sample.get(field_name, ""))
            if not parsed:
                continue
            r, g, b, alpha = parsed
            if alpha < 0.25:
                continue
            rgb = (r, g, b)
            sat = _saturation(r, g, b)
            lum = _luminance(r, g, b)

            if role in ("root", "body", "surface") and field_name == "bg":
                bg_scores[rgb] = bg_scores.get(rgb, 0.0) + weight * alpha
            if role in ("body", "heading") and field_name == "fg":
                text_scores[rgb] = text_scores.get(rgb, 0.0) + weight * alpha

            # Saturated colors are strong brand accent signals
            if sat >= 0.22 and 0.06 < lum < 0.94:
                boost = 3.0 if role == "interactive" else 1.5
                accent_scores[rgb] = accent_scores.get(rgb, 0.0) + weight * sat * boost

    for var in css_vars:
        prop = var.get("prop", "").lower()
        parsed = _parse_css_color(var.get("val", ""))
        if not parsed:
            continue
        r, g, b, alpha = parsed
        if alpha < 0.5:
            continue
        rgb = (r, g, b)
        sat = _saturation(r, g, b)
        if any(k in prop for k in ("primary", "brand", "accent", "theme", "cta")):
            accent_scores[rgb] = accent_scores.get(rgb, 0.0) + (8.0 if sat > 0.15 else 3.0)

    def pick_top(
        scores: dict[tuple[int, int, int], float],
        limit: int,
        existing: list[tuple[int, int, int]],
        min_dist: float = 36.0,
    ) -> list[tuple[int, int, int]]:
        chosen: list[tuple[int, int, int]] = []
        for rgb, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True):
            if any(_color_distance(rgb, ex) < min_dist for ex in existing + chosen):
                continue
            chosen.append(rgb)
            if len(chosen) >= limit:
                break
        return chosen

    palette: list[BrandColor] = []
    used_rgbs: list[tuple[int, int, int]] = []

    bg_picks = pick_top(bg_scores, 1, used_rgbs, min_dist=20.0)
    bg_rgb = bg_picks[0] if bg_picks else (255, 255, 255)
    used_rgbs.append(bg_rgb)
    is_dark = _luminance(*bg_rgb) < 0.35

    text_picks = pick_top(text_scores, 1, used_rgbs, min_dist=30.0)
    text_rgb = text_picks[0] if text_picks else ((248, 250, 252) if is_dark else (15, 23, 42))
    used_rgbs.append(text_rgb)

    accent_picks = pick_top(accent_scores, 3, used_rgbs, min_dist=38.0)
    used_rgbs.extend(accent_picks)

    # Order with Primary, Secondary, Accent, Background, Text
    if accent_picks:
        palette.append(BrandColor(hex=_rgb_to_hex(*accent_picks[0]), role="Primary"))
        if len(accent_picks) > 1:
            palette.append(BrandColor(hex=_rgb_to_hex(*accent_picks[1]), role="Secondary"))
        if len(accent_picks) > 2:
            palette.append(BrandColor(hex=_rgb_to_hex(*accent_picks[2]), role="Accent"))
    else:
        palette.append(BrandColor(hex="#2563EB", role="Primary"))

    palette.append(BrandColor(hex=_rgb_to_hex(*bg_rgb), role="Background"))
    palette.append(BrandColor(hex=_rgb_to_hex(*text_rgb), role="Text"))

    # Add a complementary surface tint if palette is short
    if len(palette) < 4:
        surf = (30, 41, 59) if is_dark else (241, 245, 249)
        palette.append(BrandColor(hex=_rgb_to_hex(*surf), role="Surface"))

    return palette, is_dark


def _clean_font_stack(raw_stack: str) -> list[str]:
    if not raw_stack:
        return []
    cleaned: list[str] = []
    for part in raw_stack.split(","):
        name = part.strip().strip('"').strip("'").strip()
        if not name:
            continue
        if name.lower() in GENERIC_FONTS:
            continue
        if name not in cleaned:
            cleaned.append(name)
    return cleaned


def _extract_typography(raw_fonts: dict, google_fonts: list[str]) -> TypographyInfo:
    h_stack = _clean_font_stack(raw_fonts.get("h1", "")) or _clean_font_stack(raw_fonts.get("h2", ""))
    b_stack = _clean_font_stack(raw_fonts.get("body", ""))
    heading_font = h_stack[0] if h_stack else (b_stack[0] if b_stack else "Inter")
    body_font = b_stack[0] if b_stack else heading_font

    all_fonts: list[str] = []
    for f in h_stack + b_stack:
        if f not in all_fonts:
            all_fonts.append(f)
    if not all_fonts:
        all_fonts = [heading_font]

    return TypographyInfo(
        heading_font=heading_font,
        body_font=body_font,
        font_families=all_fonts[:6],
        google_fonts_urls=google_fonts[:4],
    )


async def _fetch_logo_data_url(
    client: httpx.AsyncClient, url: str
) -> tuple[str | None, str | None]:
    """Fetch a remote logo image safely and convert to a base64 data URL."""
    try:
        safe_url = normalize_and_validate_url(url)
        resp = await client.get(safe_url, timeout=10.0, follow_redirects=True)
        if resp.status_code != 200 or not resp.content:
            return None, None
        if len(resp.content) > 2 * 1024 * 1024:
            return None, None
        content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
        if not content_type or content_type == "application/octet-stream":
            lower_u = safe_url.lower()
            if lower_u.endswith(".svg"):
                content_type = "image/svg+xml"
            elif lower_u.endswith(".png"):
                content_type = "image/png"
            elif lower_u.endswith((".jpg", ".jpeg")):
                content_type = "image/jpeg"
            elif lower_u.endswith(".webp"):
                content_type = "image/webp"
            elif lower_u.endswith(".ico"):
                content_type = "image/x-icon"
            else:
                content_type = "image/png"
        if not content_type.startswith("image/"):
            return None, None
        encoded = base64.b64encode(resp.content).decode("ascii")
        data_url = f"data:{content_type};base64,{encoded}"
        svg_text = resp.text if content_type == "image/svg+xml" and len(resp.text) < 50000 else None
        return data_url, svg_text
    except (UnsafeURLError, Exception):
        return None, None


def _infer_logo_background(
    *,
    data_url: str | None,
    svg_markup: str | None,
    bg_hint_css: str | None,
    colors: list[BrandColor],
    is_dark_site: bool,
) -> str:
    """Pick a contrasting container background so light/white logos never vanish on white cards."""
    hint_hex: str | None = None
    if bg_hint_css:
        parsed = _parse_css_color(bg_hint_css)
        if parsed and parsed[3] >= 0.4:
            hint_hex = _rgb_to_hex(parsed[0], parsed[1], parsed[2])

    primary_hex = next(
        (c.hex for c in colors if c.role.lower() == "primary"),
        colors[0].hex if colors else "#0F172A",
    )

    # Check if SVG is pure white / very light
    if svg_markup:
        low = svg_markup.lower()
        fills = re.findall(r'fill\s*=\s*["\']([^"\']+)["\']', low)
        non_none = [f.strip() for f in fills if f.strip() not in ("none", "transparent")]
        light_fills = {"#fff", "#ffffff", "white", "rgb(255,255,255)", "rgb(255, 255, 255)"}
        if non_none and all(f in light_fills for f in non_none):
            if hint_hex:
                pr = _parse_css_color(hint_hex)
                if pr and _luminance(pr[0], pr[1], pr[2]) < 0.65:
                    return hint_hex
            pr_p = _parse_css_color(primary_hex)
            if pr_p and _luminance(pr_p[0], pr_p[1], pr_p[2]) < 0.65:
                return primary_hex
            return "#0F172A"

    # Check raster image opaque pixel luminance via Pillow
    if data_url and data_url.startswith("data:image/") and "svg" not in data_url[:30]:
        try:
            import io
            from PIL import Image

            b64 = data_url.split(",", 1)[1]
            img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA")
            img.thumbnail((48, 48))
            lums = [
                _luminance(r, g, b)
                for r, g, b, a in img.getdata()
                if a > 80
            ]
            if lums:
                avg_lum = sum(lums) / len(lums)
                if avg_lum > 0.78:
                    return "#0F172A"
                if avg_lum < 0.25:
                    return "#FFFFFF"
        except Exception:
            pass

    if hint_hex:
        return hint_hex
    return "#0F172A" if is_dark_site else "#FFFFFF"


async def _resolve_best_logo(
    client: httpx.AsyncClient,
    base_url: str,
    candidates: list[dict],
    icons: list[dict],
    og_image: str,
    colors: list[BrandColor],
    is_dark_site: bool,
) -> LogoInfo:
    sorted_candidates = sorted(candidates, key=lambda c: c.get("score", 0), reverse=True)

    for cand in sorted_candidates:
        bg_hint = cand.get("bgHint")
        if cand.get("type") == "svg" and cand.get("svgMarkup"):
            svg_markup = cand["svgMarkup"]
            encoded = base64.b64encode(svg_markup.encode("utf-8")).decode("ascii")
            data_url = f"data:image/svg+xml;base64,{encoded}"
            return LogoInfo(
                url=None,
                svg_markup=svg_markup,
                data_url=data_url,
                alt=cand.get("alt") or "Brand logo",
                source="header-svg",
                background_hint=_infer_logo_background(
                    data_url=data_url,
                    svg_markup=svg_markup,
                    bg_hint_css=bg_hint,
                    colors=colors,
                    is_dark_site=is_dark_site,
                ),
            )
        if cand.get("type") == "img" and cand.get("src"):
            raw_src = cand["src"]
            if raw_src.startswith("data:image/"):
                return LogoInfo(
                    url=None,
                    data_url=raw_src,
                    alt=cand.get("alt") or "Brand logo",
                    source="header-img",
                    background_hint=_infer_logo_background(
                        data_url=raw_src,
                        svg_markup=None,
                        bg_hint_css=bg_hint,
                        colors=colors,
                        is_dark_site=is_dark_site,
                    ),
                )
            abs_url = urljoin(base_url, raw_src)
            data_url, svg_markup = await _fetch_logo_data_url(client, abs_url)
            if data_url:
                return LogoInfo(
                    url=abs_url,
                    svg_markup=svg_markup,
                    data_url=data_url,
                    alt=cand.get("alt") or "Brand logo",
                    source="header-img",
                    background_hint=_infer_logo_background(
                        data_url=data_url,
                        svg_markup=svg_markup,
                        bg_hint_css=bg_hint,
                        colors=colors,
                        is_dark_site=is_dark_site,
                    ),
                )

    # Fallback 1: apple-touch-icon or largest favicon
    def icon_rank(ic: dict) -> int:
        rel = ic.get("rel", "").lower()
        score = 30 if "apple-touch-icon" in rel else 10
        sizes = ic.get("sizes", "")
        m = re.match(r"(\d+)x", sizes)
        if m:
            score += min(int(m.group(1)), 256) // 4
        return score

    for ic in sorted(icons, key=icon_rank, reverse=True):
        href = ic.get("href")
        if not href:
            continue
        abs_url = urljoin(base_url, href)
        data_url, svg_markup = await _fetch_logo_data_url(client, abs_url)
        if data_url:
            return LogoInfo(
                url=abs_url,
                svg_markup=svg_markup,
                data_url=data_url,
                alt="Site icon",
                source="favicon",
                background_hint=_infer_logo_background(
                    data_url=data_url,
                    svg_markup=svg_markup,
                    bg_hint_css=None,
                    colors=colors,
                    is_dark_site=is_dark_site,
                ),
            )

    # Fallback 2: og:image
    if og_image:
        abs_url = urljoin(base_url, og_image)
        data_url, svg_markup = await _fetch_logo_data_url(client, abs_url)
        if data_url:
            return LogoInfo(
                url=abs_url,
                svg_markup=svg_markup,
                data_url=data_url,
                alt="OpenGraph brand image",
                source="og-image",
                background_hint=_infer_logo_background(
                    data_url=data_url,
                    svg_markup=svg_markup,
                    bg_hint_css=None,
                    colors=colors,
                    is_dark_site=is_dark_site,
                ),
            )

    return LogoInfo(source="none")


def _run_playwright_extract(url: str, timeout_ms: int, headless: bool) -> tuple[str, dict]:
    """Run Playwright sync API inside a dedicated worker thread (safe on Windows & Linux)."""
    from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            context = browser.new_context(
                user_agent=USER_AGENT,
                viewport={"width": 1440, "height": 900},
                locale="en-US",
                ignore_https_errors=False,
            )
            page = context.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            except PlaywrightTimeoutError:
                # If initial HTML already parsed enough content, continue; otherwise propagate
                if not page.content() or len(page.inner_text("body").strip()) < 80:
                    raise
            try:
                page.wait_for_selector("header img, header svg, nav img, nav svg", timeout=2500)
            except Exception:
                pass
            try:
                page.wait_for_load_state("networkidle", timeout=min(timeout_ms, 8000))
            except Exception:
                pass
            page.wait_for_timeout(700)
            final_url = page.url
            payload = page.evaluate(_COLOR_EXTRACT_JS)
            title_low = (payload.get("title") or "").lower()
            if any(
                marker in title_low
                for marker in ("just a moment", "attention required", "access denied", "verify you are human")
            ):
                raise RuntimeError(
                    "This website is protected by an anti-bot or security challenge and cannot be scraped automatically."
                )
            return final_url, payload
        finally:
            browser.close()


async def _fallback_httpx_extract(
    client: httpx.AsyncClient, url: str
) -> tuple[str, dict]:
    resp = await client.get(url, timeout=20.0, follow_redirects=True)
    if resp.status_code in (401, 403, 429):
        raise UnsafeURLError(
            f"The website ({urlparse(url).netloc}) blocked automated access (HTTP {resp.status_code}). "
            "Please try another website URL or wait a few minutes before retrying."
        )
    resp.raise_for_status()
    final_url = str(resp.url)
    soup = BeautifulSoup(resp.text, "html.parser")

    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    meta_desc = ""
    if tag := soup.find("meta", attrs={"name": "description"}):
        meta_desc = (tag.get("content") or "").strip()
    og_site = ""
    if tag := soup.find("meta", attrs={"property": "og:site_name"}):
        og_site = (tag.get("content") or "").strip()
    og_desc = ""
    if tag := soup.find("meta", attrs={"property": "og:description"}):
        og_desc = (tag.get("content") or "").strip()
    og_img = ""
    if tag := soup.find("meta", attrs={"property": "og:image"}):
        og_img = (tag.get("content") or "").strip()

    headings = [
        h.get_text(" ", strip=True)
        for h in soup.find_all(["h1", "h2", "h3"])[:24]
        if h.get_text(strip=True)
    ]

    nav_links = []
    for a in soup.select("header a, nav a")[:30]:
        href = a.get("href")
        txt = a.get_text(" ", strip=True)
        if href and txt and len(txt) < 40:
            nav_links.append({"text": txt, "href": urljoin(final_url, href)})

    google_fonts = [
        urljoin(final_url, l.get("href"))
        for l in soup.find_all("link", rel=lambda v: v and "stylesheet" in v)
        if l.get("href") and "fonts.googleapis.com" in l.get("href")
    ]
    icons = [
        {
            "href": urljoin(final_url, l.get("href")),
            "rel": " ".join(l.get("rel", [])) if isinstance(l.get("rel"), list) else str(l.get("rel", "")),
            "sizes": l.get("sizes") or "",
        }
        for l in soup.find_all("link", rel=lambda v: v and "icon" in " ".join(v).lower() if isinstance(v, list) else (v and "icon" in v.lower()))
        if l.get("href")
    ]

    logo_candidates = []
    for img in soup.select("header img, nav img")[:10]:
        src = img.get("src") or ""
        alt = img.get("alt") or ""
        attrs = f"{alt} {img.get('class', '')} {img.get('id', '')} {src}".lower()
        score = 50 if ("logo" in attrs or "brand" in attrs) else 20
        logo_candidates.append({"type": "img", "src": src, "alt": alt, "score": score})

    # Extract hex codes from inline styles / style tags as lightweight color fallback
    style_blob = " ".join(s.get_text() for s in soup.find_all("style")[:6])
    hexes = re.findall(r"#[0-9a-fA-F]{6}\b", style_blob)
    css_vars = [{"prop": "--primary", "val": h} for h in dict.fromkeys(hexes[:6])]

    for bad in soup(["script", "style", "noscript"]):
        bad.decompose()
    body_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:14000]

    return final_url, {
        "title": title,
        "metaDescription": meta_desc,
        "ogSiteName": og_site,
        "ogDescription": og_desc,
        "ogImage": og_img,
        "googleFonts": google_fonts,
        "icons": icons,
        "headings": headings,
        "navLinks": nav_links,
        "bodyText": body_text,
        "fonts": {"h1": "", "h2": "", "body": ""},
        "colorSamples": [],
        "cssVarColors": css_vars,
        "logoCandidates": logo_candidates,
    }


async def _fetch_subpages(
    client: httpx.AsyncClient, base_domain: str, nav_links: list[dict]
) -> tuple[list[str], list[str]]:
    candidate_urls: list[str] = []
    seen: set[str] = set()
    for item in nav_links:
        href = item.get("href", "")
        text = item.get("text", "").lower()
        parsed = urlparse(href)
        if not parsed.scheme.startswith("http"):
            continue
        if parsed.netloc.lower() != base_domain.lower():
            continue
        path_lower = parsed.path.lower()
        if any(k in path_lower or k in text for k in SUBPAGE_KEYWORDS):
            clean = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
            if clean not in seen:
                seen.add(clean)
                candidate_urls.append(clean)
        if len(candidate_urls) >= 2:
            break

    async def fetch_one(u: str) -> tuple[str, str] | None:
        try:
            safe_u = normalize_and_validate_url(u)
            r = await client.get(safe_u, timeout=10.0, follow_redirects=True)
            if r.status_code != 200 or "text/html" not in r.headers.get("content-type", ""):
                return None
            soup = BeautifulSoup(r.text, "html.parser")
            for bad in soup(["script", "style", "noscript", "header", "footer"]):
                bad.decompose()
            txt = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))[:4500]
            return u, txt
        except Exception:
            return None

    fetched = await asyncio.gather(*(fetch_one(u) for u in candidate_urls))
    urls_done: list[str] = []
    texts: list[str] = []
    for item in fetched:
        if item and item[1]:
            urls_done.append(item[0])
            texts.append(f"[Subpage: {item[0]}]\n{item[1]}")
    return urls_done, texts


async def scrape_website(
    raw_url: str, timeout_seconds: int = 25, headless: bool = True
) -> ScrapedSiteData:
    validated_url = normalize_and_validate_url(raw_url)
    warnings: list[str] = []
    extraction_method = "playwright"

    async with httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=timeout_seconds,
    ) as client:
        try:
            final_url, payload = await asyncio.to_thread(
                _run_playwright_extract,
                validated_url,
                timeout_seconds * 1000,
                headless,
            )
        except Exception as pw_exc:
            extraction_method = "httpx-fallback"
            warnings.append(
                f"Headless browser fallback used ({type(pw_exc).__name__})."
            )
            final_url, payload = await _fallback_httpx_extract(client, validated_url)

        parsed_final = urlparse(final_url)
        domain = parsed_final.netloc.lower().removeprefix("www.")

        colors, is_dark = _cluster_colors(
            payload.get("colorSamples", []),
            payload.get("cssVarColors", []),
        )
        typography = _extract_typography(
            payload.get("fonts", {}),
            payload.get("googleFonts", []),
        )
        logo = await _resolve_best_logo(
            client,
            final_url,
            payload.get("logoCandidates", []),
            payload.get("icons", []),
            payload.get("ogImage", ""),
            colors,
            is_dark,
        )
        sub_urls, sub_texts = await _fetch_subpages(
            client, parsed_final.netloc, payload.get("navLinks", [])
        )

    nav_labels = list(
        dict.fromkeys(
            item["text"] for item in payload.get("navLinks", []) if item.get("text")
        )
    )[:20]

    return ScrapedSiteData(
        final_url=final_url,
        domain=domain,
        title=payload.get("title", ""),
        meta_description=payload.get("metaDescription", ""),
        og_site_name=payload.get("ogSiteName", ""),
        og_description=payload.get("ogDescription", ""),
        headings=payload.get("headings", []),
        nav_links=nav_labels,
        main_text=payload.get("bodyText", ""),
        subpages_text=sub_texts,
        pages_analyzed=[final_url, *sub_urls],
        colors=colors,
        typography=typography,
        logo=logo,
        is_dark_mode_brand=is_dark,
        extraction_method=extraction_method,
        warnings=warnings,
    )
