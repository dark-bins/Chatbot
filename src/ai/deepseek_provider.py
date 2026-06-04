"""DeepSeek AI provider via OpenAI-compatible SDK."""

from typing import List, Dict, Any

import structlog
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

log = structlog.get_logger(__name__)


class DeepSeekProvider:
    def __init__(self, settings=None):
        if settings is None:
            from config import get_settings
            settings = get_settings()
        self._settings = settings
        self._client = AsyncOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def chat(
        self,
        system_prompt: str,
        messages: List[Dict[str, Any]],
    ) -> str:
        formatted = []
        for msg in messages:
            role = "user" if msg.get("direction") == "inbound" else "assistant"
            body = msg.get("body") or ""
            if body:
                formatted.append({"role": role, "content": body})

        if not formatted:
            formatted = [{"role": "user", "content": "Hola"}]

        response = await self._client.chat.completions.create(
            model=self._settings.ai_model,
            max_tokens=self._settings.ai_max_tokens,
            system=system_prompt,
            messages=formatted,
        )
        text = response.choices[0].message.content or ""
        log.info("deepseek_response", tokens=response.usage.total_tokens if response.usage else 0)
        return text.strip()
