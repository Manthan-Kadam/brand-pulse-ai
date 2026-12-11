import asyncio
import json
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.schemas import (
    AnalyzeRequest,
    BrandProfile,
    PostGenerationRequest,
    PostGenerationResponse,
)
from app.services.ai_client import AIConfigError, AIProviderError, resolve_provider
from app.services.analyzer import synthesize_brand_profile
from app.services.post_gen import generate_social_post
from app.services.scraper import scrape_website
from app.services.url_safety import UnsafeURLError

settings = get_settings()

app = FastAPI(
    title="BrandPulse AI Studio API",
    description="Dynamic website brand intelligence extraction and brand-aligned social post generator.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    configured_provider = None
    try:
        configured_provider, _ = resolve_provider(settings)
    except AIConfigError:
        configured_provider = None

    cf_image_configured = bool(
        settings.cloudflare_account_id.strip() and settings.cloudflare_api_token.strip()
    )

    return {
        "status": "ok",
        "ai_configured": configured_provider is not None,
        "active_provider": configured_provider,
        "cf_image_configured": cf_image_configured,
    }


@app.post("/api/analyze", response_model=BrandProfile)
async def analyze_brand(
    payload: AnalyzeRequest,
    x_api_key: str | None = Header(default=None),
    x_ai_provider: str | None = Header(default=None),
    x_cf_account_id: str | None = Header(default=None),
    x_cf_api_token: str | None = Header(default=None),
):
    try:
        # Fail fast if AI key is missing before spending time scraping
        resolve_provider(settings, x_ai_provider, x_api_key, x_cf_account_id, x_cf_api_token)
        scraped = await scrape_website(
            payload.url,
            timeout_seconds=settings.request_timeout_seconds,
            headless=settings.playwright_headless,
        )
        return await synthesize_brand_profile(
            scraped=scraped,
            settings=settings,
            override_provider=x_ai_provider,
            override_api_key=x_api_key,
            cf_account_id=x_cf_account_id,
            cf_api_token=x_cf_api_token,
        )
    except UnsafeURLError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Failed to analyze website: {exc}"
        ) from exc


@app.post("/api/analyze/stream")
async def analyze_brand_stream(
    payload: AnalyzeRequest,
    x_api_key: str | None = Header(default=None),
    x_ai_provider: str | None = Header(default=None),
    x_cf_account_id: str | None = Header(default=None),
    x_cf_api_token: str | None = Header(default=None),
):
    """Server-Sent Events stream reporting real-time extraction & AI analysis stages."""
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def emit(event: str, data: dict):
        await queue.put(f"event: {event}\ndata: {json.dumps(data)}\n\n")

    async def progress_cb(stage: str, message: str):
        await emit("progress", {"stage": stage, "message": message})

    async def runner():
        try:
            resolve_provider(settings, x_ai_provider, x_api_key, x_cf_account_id, x_cf_api_token)
            await emit("progress", {
                "stage": "scraping",
                "message": "Fetching website, computed styles, logo, colors, and typography...",
            })
            scraped = await scrape_website(
                payload.url,
                timeout_seconds=settings.request_timeout_seconds,
                headless=settings.playwright_headless,
            )
            profile = await synthesize_brand_profile(
                scraped=scraped,
                settings=settings,
                override_provider=x_ai_provider,
                override_api_key=x_api_key,
                cf_account_id=x_cf_account_id,
                cf_api_token=x_cf_api_token,
                progress_cb=progress_cb,
            )
            await emit("complete", profile.model_dump())
        except (UnsafeURLError, AIConfigError) as exc:
            await emit("error", {"detail": str(exc), "status": 400})
        except AIProviderError as exc:
            await emit("error", {"detail": str(exc), "status": 502})
        except Exception as exc:
            await emit("error", {"detail": f"Failed to analyze website: {exc}", "status": 500})
        finally:
            await queue.put(None)

    asyncio.create_task(runner())

    async def event_generator():
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.post("/api/generate-post", response_model=PostGenerationResponse)
async def create_social_post(
    payload: PostGenerationRequest,
    x_api_key: str | None = Header(default=None),
    x_ai_provider: str | None = Header(default=None),
    x_cf_account_id: str | None = Header(default=None),
    x_cf_api_token: str | None = Header(default=None),
):
    try:
        return await generate_social_post(
            request=payload,
            settings=settings,
            override_provider=x_ai_provider,
            override_api_key=x_api_key,
            cf_account_id=x_cf_account_id,
            cf_api_token=x_cf_api_token,
        )
    except AIConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except AIProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Failed to generate social post: {exc}"
        ) from exc


# Serve built React frontend in unified single-container deployments (e.g. Render)
_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if _STATIC_DIR.is_dir():
    _ASSETS_DIR = _STATIC_DIR / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (_STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(_STATIC_DIR.resolve()):
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"))
