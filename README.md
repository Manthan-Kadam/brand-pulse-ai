# BrandPulse AI — Dynamic Brand Intelligence & Social Post Studio

BrandPulse AI is a full-stack web application built with **React + TypeScript + Tailwind CSS** on the frontend and **Python FastAPI + Playwright + AI** on the backend. Enter any business website URL to dynamically extract its brand identity, visual design tokens, offerings, audience, and real-world competitors—then generate high-resolution, brand-aligned social media post graphics via an interactive AI chat studio.

---

## Implementation Approach

### 1. Dynamic Website Extraction (`backend/app/services/scraper.py`)
- **SSRF-Safe URL Validation (`url_safety.py`):** Normalizes URLs and blocks loopback, link-local, and private IP ranges before making outbound requests.
- **Headless Browser Inspection (Playwright Chromium):** Evaluates the live rendered DOM (`getComputedStyle` on `body`, `header`, `h1`, `h2`, `a`, `button`, and CSS `:root` custom properties) so modern JavaScript-rendered SPAs are analyzed accurately.
- **Visual Token Extraction:**
  - **Colors:** Clusters RGB values from backgrounds, typography, interactive CTAs, and CSS variables into semantic brand roles (`Primary`, `Secondary`, `Accent`, `Background`, `Text`, `Surface`).
  - **Typography:** Extracts computed `fontFamily` stacks for headings and body text along with Google Fonts stylesheet links so the dashboard and generated posts render the site's actual fonts.
  - **Logo:** Ranks header/nav `<img>` and inline `<svg>` logo candidates (falling back to `apple-touch-icon`, `favicon`, and `og:image`), embedding the selected asset as a base64 `data_url` to avoid CORS rendering issues.
- **Subpage Context Crawl:** Follows up to 2 relevant internal navigation links (`/about`, `/products`, `/services`, `/pricing`, `/solutions`) in parallel for deeper product accuracy. Falls back gracefully to `httpx` + `BeautifulSoup` if headless rendering is blocked.

### 2. AI Brand Intelligence & Competitor Discovery (`backend/app/services/analyzer.py`)
- **Structured Synthesis:** Uses Pydantic-enforced structured LLM output (`google-genai` or `openai`) strictly grounded in the scraped site content to extract business description, products/services, target audience, visual theme, and tone of voice.
- **Live Competitor Research:** Combines industry context with live web search (Tavily API when `TAVILY_API_KEY` is configured, or Gemini Google Search grounding) to surface active, verifiable competitors and differentiators.
- **Real-Time Progress (SSE):** `/api/analyze/stream` streams Server-Sent Events across scraping, analysis, and competitor discovery stages.

### 3. Hybrid Social Post Studio (`backend/app/services/post_gen.py`)
- **Creative Director LLM:** Converts conversational user prompts (e.g., *"Generate a recap post for my business"*) and multi-turn refinements into a structured `PostDesignSpec` (badge, headline, subheadline, bullet highlights, CTA, social caption, hashtags, and layout variant).
- **Hybrid Image Composition:** Pure text-to-image models frequently distort logos and garble text. BrandPulse AI optionally generates a text-free brand-colored background artwork layer via **Cloudflare Workers AI (`@cf/black-forest-labs/flux-1-schnell`, free daily allowance)**, Gemini Imagen, or OpenAI, and composites the **exact extracted logo, brand hex palette, detected Google Fonts, and crisp typography** via Playwright HTML-to-PNG rendering (`1080x1080`, `1080x1350`, or `1200x675`), with a Pillow fallback.

### 4. Frontend (`frontend/src/`)
- **Responsive Bento Dashboard (`BrandDashboard.tsx`):** Displays brand overview, light/dark/grid logo preview, click-to-copy color swatches, live-rendered font specimens, products/services, target audience, and competitors, plus inline description editing.
- **AI Post Studio (`PostStudio.tsx`):** Split-pane chat interface with quick prompt chips, aspect-ratio/template controls, multi-turn refinement, live PNG preview, caption copy, post history strip, and one-click PNG download.

---

## Local Setup

### Prerequisites
- Python 3.11+
- Node.js 20+
- A Gemini (`GEMINI_API_KEY`) or OpenAI (`OPENAI_API_KEY`) key (can be set in `backend/.env` or entered in the UI's **AI Settings** modal)

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows:
.\.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
playwright install chromium
cp .env.example .env   # Add GEMINI_API_KEY or OPENAI_API_KEY
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### 3. Running Tests & Build Checks
```bash
# Backend unit tests
cd backend
.\.venv\Scripts\pytest -v

# Frontend typecheck & production build
cd frontend
npm run build
```

---

## Live Deployment Guide

### Option 1: Single-URL Render Deployment (Recommended — Zero CORS / Zero 405)
The root [Dockerfile](Dockerfile) and [render.yaml](render.yaml) build **both** the React frontend and the FastAPI + Playwright backend into a single service:
1. Go to **[dashboard.render.com](https://dashboard.render.com)** → **New +** → **Blueprint** and select your GitHub repository.
2. Add your API keys in Render Environment Variables (`CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, and/or `GEMINI_API_KEY`).
3. Deploy — Render serves the React UI at `/` and the FastAPI endpoints at `/api/*` on the same domain.

### Option 2: Split Deployment (Render Backend + Vercel Frontend)
1. **Backend:** Deploy using `backend/Dockerfile` on Render/Railway and set `CORS_ORIGINS=https://your-app.vercel.app`.
2. **Frontend:** Deploy `frontend/` on Vercel and set `VITE_API_BASE_URL=https://your-backend.onrender.com` before building.
