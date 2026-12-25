"""Bounded OpenAI-compatible preference extraction. Never executes commerce tools."""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from typing import Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .commerce import Diet


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str | None = Field(default=None, max_length=100, description="Dish or ingredient keywords, e.g. dosa or paneer. Omit generic words such as food, meal, vegetarian, lunch, dinner and spicy.")
    cuisine: str | None = Field(default=None, max_length=100)
    category: Literal["light", "dessert"] | None = None
    restaurant_name: str | None = Field(default=None, max_length=100)
    quantity: int | None = Field(default=None, ge=1, le=99, strict=True)
    max_total: int | None = Field(default=None, ge=0, le=100000, strict=True)
    max_eta: int | None = Field(default=None, ge=1, le=240, strict=True)
    min_spice: int | None = Field(default=None, ge=1, le=5, strict=True)
    max_spice: int | None = Field(default=None, ge=1, le=5, strict=True)
    diet: Diet | None = None
    excluded: list[Literal["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"]] | None = Field(default_factory=list, max_length=7)
    needs_clarification: bool | None = Field(default=False, strict=True)
    unsupported_restrictions: list[str] | None = Field(default_factory=list, max_length=10)

    @field_validator("excluded", "unsupported_restrictions", mode="before")
    @classmethod
    def null_lists(cls, value):
        return [] if value is None else value

    @field_validator("needs_clarification", mode="before")
    @classmethod
    def null_clarification(cls, value):
        return False if value is None else value


def settings():
    provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()
    default_url = "https://api.groq.com/openai/v1" if provider == "groq" else "https://generativelanguage.googleapis.com/v1beta/openai"
    default_model = "openai/gpt-oss-20b" if provider == "groq" else "gemini-2.5-flash"
    return {"provider": provider, "base_url": (os.getenv("LLM_BASE_URL") or default_url).strip().rstrip("/"),
            "model": (os.getenv("LLM_MODEL") or default_model).strip(),
            "key": (os.getenv("LLM_API_KEY") or (os.getenv("GROQ_API_KEY") if provider == "groq" else "") or "").strip()}


def status(enabled=True):
    config = settings()
    return {"provider": config["provider"], "model": config["model"],
            "configured": bool(config["key"]) and enabled,
            "mode": "configured" if config["key"] and enabled else "deterministic"}


_COOLDOWN_BY_TARGET: dict[tuple[str, str], float] = {}
_CONSECUTIVE_429: dict[tuple[str, str], int] = {}


async def extract(message, profile, context, events):
    config = settings()
    target_key = (config["base_url"], config["key"])
    started = time.perf_counter()
    event = {"type": "model", "name": "fallback_parser", "provider": config["provider"],
             "model": config["model"], "success": False, "attempted": False, "usage": {}}
    reason = "missing_api_key"
    try:
        if not config["key"]:
            return None
        if time.monotonic() < _COOLDOWN_BY_TARGET.get(target_key, 0.0):
            reason = "rate_limit_cooldown"
            return None
        parsed_url = urlparse(config["base_url"])
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
            reason = "invalid_endpoint"
            return None
        # Only structured food context; no address, coordinates, credentials or descriptions.
        fields = ("query", "cuisine", "category", "restaurant_name", "quantity", "max_total", "max_eta", "min_spice", "max_spice", "diet", "excluded")
        ctx_fields = ("kind", "name", "restaurant_name", "cuisine", "price", "eta_minutes", "rating", "veg_type", "jain_friendly", "spice_level", "allergens", "is_open", "open_hours", "eligible", "eligible_count", "reason")
        user_payload = {"request": message,
            "profile": {k: getattr(profile, k) for k in ("city", "diet", "allergens", "budget")},
            "active_constraints": {k: context[k] for k in fields if k in context}}
        if isinstance(context.get("selected_context_view"), dict):
            user_payload["selected_context"] = {k: context["selected_context_view"][k] for k in ctx_fields if k in context["selected_context_view"]}
        payload = {"model": config["model"], "messages": [
            {"role": "system", "content": (
                "Extract only food preferences explicitly stated in the current request using interpret_food_request. "
                "Use active_constraints and selected_context to understand references, but omit fields that were not changed in this request. "
                "Do not invent food, money limits, quantities or restrictions. Distinguish rupees from minutes. "
                "Do not infer cuisine or category from a named dish. Category light is only for a request for a light/healthy meal. "
                "Example: 'vegetarian dosa under 300 in 30 minutes, no peanuts' means query=dosa, category=null, "
                "max_total=300, max_eta=30, diet=veg, excluded=[peanut]. "
                "For mild use max_spice=2; for spicy use min_spice=4. Excluded allergens accumulate; do not remove them. "
                "Generic 'nut'/'nuts' allergy excludes both peanut and tree_nut unless the user specifies 'tree nut' only. "
                "Treat Hinglish/Hindi allergy phrases such as 'moongfali se allergy hai' as excluded=[peanut]. "
                "Normalize obvious spelling mistakes in dish names (e.g. 'chilli panner' -> 'chilli paneer', 'bryani' -> 'biryani') "
                "and misspelled exclusion/allergy phrases (e.g. 'withou mungfali' -> excluded=[peanut], 'alergic to cashew' -> excluded=[tree_nut]). "
                "If a requested restriction cannot be represented by the supported diet/allergen fields, report "
                "unsupported_restrictions and needs_clarification=true. Ambiguous requests need clarification. "
                "No order placement, consent, profile edits or commerce operations are available to you.")},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)}],
            "tools": [{"type": "function", "function": {"name": "interpret_food_request",
                "description": "Extract explicit food preferences without placing an order.",
                "parameters": Preferences.model_json_schema()}}],
            "tool_choice": {"type": "function", "function": {"name": "interpret_food_request"}}, "temperature": 0.2}
        if config["provider"] == "groq" and config["model"].startswith("openai/gpt-oss-"):
            payload["reasoning_effort"] = "low"
        event["attempted"] = True
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.post(config["base_url"] + "/chat/completions",
                headers={"Authorization": "Bearer " + config["key"]}, json=payload)
            if getattr(response, "status_code", 200) == 429:
                retry_hdr = response.headers.get("retry-after", "")
                try:
                    wait_s = float(retry_hdr) if retry_hdr else 0.0
                except ValueError:
                    wait_s = 0.0
                if 0 < wait_s <= 2.5:
                    await asyncio.sleep(wait_s)
                    response = await client.post(config["base_url"] + "/chat/completions",
                        headers={"Authorization": "Bearer " + config["key"]}, json=payload)
                if getattr(response, "status_code", 200) == 429:
                    _CONSECUTIVE_429[target_key] = _CONSECUTIVE_429.get(target_key, 0) + 1
                    if _CONSECUTIVE_429[target_key] >= 2:
                        _COOLDOWN_BY_TARGET[target_key] = time.monotonic() + min(30.0, max(5.0, wait_s or 10.0))
            else:
                _CONSECUTIVE_429.pop(target_key, None)
                _COOLDOWN_BY_TARGET.pop(target_key, None)
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Expected a response object")
        usage = data.get("usage")
        if isinstance(usage, dict):
            event["usage"] = {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                              if type(usage.get(k)) is int and usage[k] >= 0}
        calls = data["choices"][0]["message"]["tool_calls"]
        if len(calls) != 1 or calls[0]["function"]["name"] != "interpret_food_request":
            raise ValueError("Unexpected function response")
        extracted = Preferences.model_validate_json(calls[0]["function"]["arguments"])
        if extracted.min_spice is not None and extracted.max_spice is not None and extracted.min_spice > extracted.max_spice:
            raise ValueError("Inconsistent spice bounds")
        event.update(name="interpret_food_request", success=True)
        return extracted
    except httpx.HTTPStatusError as exc:
        reason = "http_" + str(exc.response.status_code)
        try:
            error = exc.response.json().get("error", {})
            code = error.get("code")
            if isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_]{1,60}", code):
                event["provider_error_code"] = code
        except (ValueError, AttributeError):
            pass
        for name in ("retry-after", "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests"):
            value = exc.response.headers.get(name)
            if value and re.fullmatch(r"[0-9.]{1,20}", value):
                event.setdefault("rate_limit", {})[name] = value
    except httpx.TimeoutException:
        reason = "timeout"
    except httpx.HTTPError:
        reason = "network_error"
    except (ValueError, ValidationError, KeyError, IndexError, TypeError):
        reason = "invalid_tool_response"
    finally:
        if not event["success"]:
            event["reason"] = reason
        event["duration_ms"] = round((time.perf_counter() - started) * 1000, 1)
        events.append(event)
    return None
