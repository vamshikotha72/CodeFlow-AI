"""Free LLM access through Google Gemini's free tier. Everything degrades gracefully without a key."""
import asyncio
import json
import logging
import re

import httpx

from .config import GEMINI_API_KEY, GEMINI_MODEL

log = logging.getLogger("codeflow.llm")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def available() -> bool:
    return bool(GEMINI_API_KEY)


async def generate(prompt: str, system: str | None = None, as_json: bool = False, max_tokens: int = 4096) -> str:
    """Returns the model's text. Raises RuntimeError if no key or the call fails."""
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is not set. Add it to backend/.env before starting the server.")
    config = {"temperature": 0.2, "maxOutputTokens": max_tokens}
    if "2.5-flash" in GEMINI_MODEL:
        config["thinkingConfig"] = {"thinkingBudget": 0}  # faster, and thinking tokens would eat the output budget
    if as_json:
        config["responseMimeType"] = "application/json"
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": config}
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}

    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                resp = await client.post(URL.format(model=GEMINI_MODEL), headers={"x-goog-api-key": GEMINI_API_KEY}, json=body)
            if resp.status_code == 429 or resp.status_code >= 500:  # free tier rate limit: wait and retry
                await asyncio.sleep(4 * (attempt + 1))
                continue
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            log.warning("Gemini call failed (attempt %s): %s", attempt + 1, exc)
            await asyncio.sleep(1)
    raise RuntimeError("Gemini API call failed after retries")


def parse_json(text: str | None):
    if not text:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
    return None
