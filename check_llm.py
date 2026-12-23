"""One real provider request; fails clearly if unavailable. Never prints credentials."""
import asyncio
import json
from pathlib import Path

import run
from dotenv import load_dotenv

from app.commerce import Profile
from app.llm import extract, status


async def check():
    if not status()["configured"]:
        print("Not configured: add LLM_API_KEY to the local .env file. No request made.")
        return 2
    events = []
    result = await extract("A vegetarian dosa under 300 within 30 minutes without peanuts", Profile(city="Bengaluru"), {}, events)
    event = events[-1]
    print(json.dumps({k: event.get(k) for k in ("provider", "model", "success", "attempted", "reason", "duration_ms", "usage")}, indent=2))
    if result is None:
        print("Provider check failed. Fix the configuration or reported provider error before running evaluations.")
        return 1
    print("Validated preferences:", result.model_dump_json(exclude_none=True))
    if not ("dosa" in (result.query or "").lower() and result.max_total == 300 and result.max_eta == 30
            and result.diet == "veg" and "peanut" in result.excluded):
        print("Function calling worked, but this sample did not extract every expected constraint.")
        return 1
    print("Real provider function calling and sample preference extraction passed.")
    return 0


if __name__ == "__main__":
    load_dotenv(Path(__file__).parent / ".env")
    raise SystemExit(asyncio.run(check()))
