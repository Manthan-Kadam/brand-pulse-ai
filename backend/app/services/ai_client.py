import asyncio
import base64
import json
import re
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.config import Settings

T = TypeVar("T", bound=BaseModel)


class AIConfigError(RuntimeError):
    """Raised when no valid AI provider key is configured."""


class AIProviderError(RuntimeError):
    """Raised when an upstream AI call fails."""


def resolve_provider(
    settings: Settings,
    override_provider: str | None = None,
    override_api_key: str | None = None,
    cf_account_id: str | None = None,
    cf_api_token: str | None = None,
) -> tuple[str, str]:
    """Return (provider_name, api_key) or raise AIConfigError."""
    req_provider = (override_provider or settings.ai_provider or "auto").lower().strip()
    key_override = (override_api_key or "").strip()
    cf_id = (cf_account_id or settings.cloudflare_account_id or "").strip()
    cf_tok = (cf_api_token or settings.cloudflare_api_token or "").strip()

    if req_provider == "gemini":
        key = key_override or settings.gemini_api_key.strip()
        if not key:
            raise AIConfigError(
                "Gemini API key is not configured. Add GEMINI_API_KEY in backend/.env or enter a key in API Settings."
            )
        return "gemini", key

    if req_provider == "openai":
        key = key_override or settings.openai_api_key.strip()
        if not key:
            raise AIConfigError(
                "OpenAI API key is not configured. Add OPENAI_API_KEY in backend/.env or enter a key in API Settings."
            )
        return "openai", key

    if req_provider == "cloudflare":
        if not cf_id or not cf_tok:
            raise AIConfigError(
                "Cloudflare Workers AI credentials are missing. Add CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in backend/.env or AI Settings."
            )
        return "cloudflare", cf_tok

    # auto mode
    if key_override:
        if key_override.startswith("sk-"):
            return "openai", key_override
        return "gemini", key_override

    if settings.gemini_api_key.strip():
        return "gemini", settings.gemini_api_key.strip()
    if settings.openai_api_key.strip().startswith("sk-"):
        return "openai", settings.openai_api_key.strip()
    if cf_id and cf_tok:
        return "cloudflare", cf_tok
    if settings.openai_api_key.strip():
        raise AIConfigError(
            "The value in OPENAI_API_KEY does not look like an OpenAI key (must start with 'sk-'). "
            "Clear OPENAI_API_KEY and use GEMINI_API_KEY or Cloudflare Workers AI credentials instead."
        )

    raise AIConfigError(
        "No AI API key configured. Set GEMINI_API_KEY, OPENAI_API_KEY, or Cloudflare Workers AI credentials "
        "in backend/.env, or enter them in the app's AI Settings drawer."
    )


def _extract_json_block(text: str) -> str:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        return fence.group(1).strip()
    start_obj = cleaned.find("{")
    end_obj = cleaned.rfind("}")
    if start_obj != -1 and end_obj != -1 and end_obj > start_obj:
        return cleaned[start_obj : end_obj + 1]
    return cleaned


async def generate_structured(
    *,
    settings: Settings,
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
    override_provider: str | None = None,
    override_api_key: str | None = None,
    cf_account_id: str | None = None,
    cf_api_token: str | None = None,
    temperature: float = 0.3,
) -> T:
    provider, api_key = resolve_provider(
        settings, override_provider, override_api_key, cf_account_id, cf_api_token
    )
    schema_json = json.dumps(schema.model_json_schema(), indent=2)

    if provider == "gemini":
        try:
            return await asyncio.to_thread(
                _gemini_structured,
                api_key=api_key,
                model=settings.gemini_model,
                schema=schema,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
        except AIProviderError:
            req_mode = (override_provider or settings.ai_provider or "auto").lower().strip()
            cf_id = (cf_account_id or settings.cloudflare_account_id or "").strip()
            cf_tok = (cf_api_token or settings.cloudflare_api_token or "").strip()
            if req_mode == "auto" and cf_id and cf_tok:
                return await asyncio.to_thread(
                    _openai_structured,
                    api_key=cf_tok,
                    model=settings.cloudflare_text_model,
                    schema=schema,
                    schema_json=schema_json,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    base_url=f"https://api.cloudflare.com/client/v4/accounts/{cf_id}/ai/v1",
                )
            raise

    if provider == "cloudflare":
        acct = (cf_account_id or settings.cloudflare_account_id).strip()
        return await asyncio.to_thread(
            _openai_structured,
            api_key=api_key,
            model=settings.cloudflare_text_model,
            schema=schema,
            schema_json=schema_json,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            base_url=f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/v1",
        )

    return await asyncio.to_thread(
        _openai_structured,
        api_key=api_key,
        model=settings.openai_model,
        schema=schema,
        schema_json=schema_json,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
    )


def _gemini_structured(
    *,
    api_key: str,
    model: str,
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
    temperature: float,
) -> T:
    import time
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    candidate_models = list(
        dict.fromkeys([model, "gemini-2.5-flash-lite", "gemini-2.0-flash"])
    )
    last_exc: Exception | None = None

    for candidate_model in candidate_models:
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=candidate_model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=temperature,
                    ),
                )
                raw = response.text or ""
                return schema.model_validate_json(_extract_json_block(raw))
            except Exception as exc:
                last_exc = exc
                msg = str(exc).upper()
                is_transient = any(
                    tok in msg for tok in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "OVERLOADED")
                )
                if not is_transient:
                    raise AIProviderError(f"Gemini request failed: {exc}") from exc
                if attempt == 0:
                    time.sleep(1.2)

    raise AIProviderError(f"Gemini request failed: {last_exc}") from last_exc


def _inline_json_schema(schema: type[BaseModel]) -> dict:
    """Resolve $defs/$ref in a Pydantic JSON schema so Cloudflare json_schema decoding works reliably."""
    raw = schema.model_json_schema()
    defs = raw.pop("$defs", {})

    def resolve(node):
        if isinstance(node, list):
            return [resolve(x) for x in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            ref_name = node["$ref"].split("/")[-1]
            target = defs.get(ref_name, {})
            return resolve(dict(target))
        out = {}
        for k, v in node.items():
            if k in ("title", "default"):
                continue
            if k == "anyOf" and isinstance(v, list):
                non_null = [x for x in v if x != {"type": "null"}]
                if len(non_null) == 1:
                    resolved_inner = resolve(non_null[0])
                    if isinstance(resolved_inner, dict):
                        out.update(resolved_inner)
                    continue
            out[k] = resolve(v)
        return out

    return resolve(raw)


def _coerce_for_schema(data: object, schema: type[BaseModel]) -> dict:
    """Fix minor LLM structural/type mismatches before Pydantic validation."""
    fields = schema.model_fields
    if isinstance(data, list):
        list_fields = [k for k, f in fields.items() if "list" in str(f.annotation).lower()]
        if len(list_fields) == 1:
            data = {list_fields[0]: data}
        else:
            return {}
    if not isinstance(data, dict):
        return {}

    fixed = dict(data)
    # Handle single-list wrapper schemas where LLM picked an alternate key like "items" or "results"
    if len(fields) == 1:
        only_key = next(iter(fields))
        if only_key not in fixed:
            for v in fixed.values():
                if isinstance(v, list):
                    fixed = {only_key: v}
                    break

    for name, field_info in fields.items():
        if name not in fixed:
            continue
        val = fixed[name]
        ann = str(field_info.annotation)
        # If schema expects str (or str | None) and LLM returned ["Value"], unwrap it
        if isinstance(val, list) and "list" not in ann.lower():
            fixed[name] = str(val[0]) if val else ""
        # If schema expects list[str] and LLM returned comma-separated string
        elif isinstance(val, str) and "list[str]" in ann.lower():
            fixed[name] = [x.strip() for x in val.split(",") if x.strip()]
    return fixed


def _openai_structured(
    *,
    api_key: str,
    model: str,
    schema: type[T],
    schema_json: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    base_url: str | None = None,
) -> T:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url) if base_url else OpenAI(api_key=api_key)
    full_system = (
        f"{system_prompt}\n\n"
        "Respond strictly with ONE complete, valid JSON object (no markdown fences, no commentary) "
        "conforming to this JSON Schema. Pay close attention to whether each field is a string, "
        "boolean, or array:\n"
        f"{schema_json}"
    )
    provider_label = "Cloudflare Workers AI" if base_url else "OpenAI"
    inlined_schema = _inline_json_schema(schema) if base_url else None
    last_exc: Exception | None = None

    for attempt in range(2):
        try:
            if base_url and attempt == 0 and inlined_schema:
                resp_fmt = {"type": "json_schema", "json_schema": inlined_schema}
            else:
                resp_fmt = {"type": "json_object"}
            completion = client.chat.completions.create(
                model=model,
                temperature=temperature if attempt == 0 else 0.1,
                max_tokens=2500,
                response_format=resp_fmt,
                messages=[
                    {"role": "system", "content": full_system},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw = completion.choices[0].message.content or "{}"
            extracted = _extract_json_block(raw)
            parsed = json.loads(extracted)
            coerced = _coerce_for_schema(parsed, schema)
            return schema.model_validate(coerced)
        except Exception as exc:
            last_exc = exc

    raise AIProviderError(f"{provider_label} request failed: {last_exc}") from last_exc


async def search_web_context(
    *,
    query: str,
    settings: Settings,
    override_provider: str | None = None,
    override_api_key: str | None = None,
) -> str:
    """Use Tavily if available, else Gemini Google Search grounding, else empty string."""
    if settings.tavily_api_key.strip():
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": settings.tavily_api_key.strip(),
                        "query": query,
                        "max_results": 6,
                        "search_depth": "basic",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    snippets = [
                        f"- {r.get('title', '')} ({r.get('url', '')}): {r.get('content', '')[:280]}"
                        for r in data.get("results", [])
                    ]
                    if snippets:
                        return "\n".join(snippets)
        except Exception:
            pass

    try:
        provider, api_key = resolve_provider(settings, override_provider, override_api_key)
        if provider == "gemini":
            return await asyncio.to_thread(
                _gemini_grounded_search,
                api_key=api_key,
                model=settings.gemini_model,
                query=query,
            )
    except Exception:
        pass

    return ""


def _gemini_grounded_search(*, api_key: str, model: str, query: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=(
            f"Find real, current competitor companies for this search query and briefly describe each "
            f"with their official domain: {query}"
        ),
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.2,
        ),
    )
    return (response.text or "")[:3500]


async def generate_background_image(
    *,
    prompt: str,
    aspect_ratio: str,
    settings: Settings,
    override_provider: str | None = None,
    override_api_key: str | None = None,
    cf_account_id: str | None = None,
    cf_api_token: str | None = None,
) -> str | None:
    """Best-effort AI background image generation returning a base64 data URL, or None."""
    img_mode = (settings.image_provider or "auto").lower().strip()
    if img_mode == "none":
        return None

    account_id = (cf_account_id or settings.cloudflare_account_id or "").strip()
    cf_token = (cf_api_token or settings.cloudflare_api_token or "").strip()

    if img_mode in ("auto", "cloudflare") and account_id and cf_token:
        cf_img = await _cloudflare_flux_image(
            account_id=account_id,
            api_token=cf_token,
            model=settings.cloudflare_image_model,
            prompt=prompt,
        )
        if cf_img or img_mode == "cloudflare":
            return cf_img

    try:
        provider, api_key = resolve_provider(settings, override_provider, override_api_key)
    except AIConfigError:
        return None

    if provider == "gemini" and img_mode in ("auto", "gemini"):
        return await asyncio.to_thread(
            _gemini_image,
            api_key=api_key,
            model=settings.gemini_image_model,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
        )

    if provider == "openai" and img_mode in ("auto", "openai"):
        return await asyncio.to_thread(
            _openai_image,
            api_key=api_key,
            model=settings.openai_image_model,
            prompt=prompt,
            aspect_ratio=aspect_ratio,
        )

    return None


async def _cloudflare_flux_image(
    *, account_id: str, api_token: str, model: str, prompt: str
) -> str | None:
    """Call Cloudflare Workers AI (e.g. @cf/black-forest-labs/flux-1-schnell) and return data URL."""
    if not account_id or not api_token or not model:
        return None
    endpoint = (
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    )
    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {api_token}"},
                json={"prompt": prompt[:1000], "steps": 6},
            )
            if resp.status_code != 200:
                return None
            content_type = resp.headers.get("content-type", "").lower()
            if "application/json" in content_type:
                data = resp.json()
                b64_img = (data.get("result") or {}).get("image")
                if b64_img:
                    return f"data:image/jpeg;base64,{b64_img}"
            elif content_type.startswith("image/") and resp.content:
                b64 = base64.b64encode(resp.content).decode("ascii")
                return f"data:{content_type.split(';')[0]};base64,{b64}"
    except Exception:
        return None
    return None


def _gemini_image(
    *, api_key: str, model: str, prompt: str, aspect_ratio: str
) -> str | None:
    if not model or not model.strip():
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        ar_map = {"1:1": "1:1", "4:5": "3:4", "16:9": "16:9"}
        res = client.models.generate_images(
            model=model,
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio=ar_map.get(aspect_ratio, "1:1"),
            ),
        )
        if res.generated_images:
            img_bytes = res.generated_images[0].image.image_bytes
            if img_bytes:
                b64 = base64.b64encode(img_bytes).decode("ascii")
                return f"data:image/png;base64,{b64}"
    except Exception:
        return None
    return None


def _openai_image(
    *, api_key: str, model: str, prompt: str, aspect_ratio: str
) -> str | None:
    if not model or not model.strip():
        return None
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        size_map = {
            "1:1": "1024x1024",
            "4:5": "1024x1536",
            "16:9": "1536x1024",
        }
        size = size_map.get(aspect_ratio, "1024x1024")
        if model == "dall-e-3":
            size = "1024x1024" if aspect_ratio == "1:1" else ("1792x1024" if aspect_ratio == "16:9" else "1024x1792")
        res = client.images.generate(
            model=model,
            prompt=prompt,
            size=size,
            n=1,
        )
        item = res.data[0]
        if getattr(item, "b64_json", None):
            return f"data:image/png;base64,{item.b64_json}"
    except Exception:
        return None
    return None
