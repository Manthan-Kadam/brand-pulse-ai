from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_provider: str = "auto"
    image_provider: str = "auto"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_image_model: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_image_model: str = "gpt-image-1"

    # Cloudflare Workers AI (Free daily allowance for Text LLM + FLUX.1 [schnell])
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    cloudflare_text_model: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    cloudflare_image_model: str = "@cf/black-forest-labs/flux-1-schnell"

    tavily_api_key: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    request_timeout_seconds: int = 25
    playwright_headless: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
