import httpx

from app.config import CONFIG


async def _call_gemini(system_prompt: str, user_prompt: str, model: str, _: str) -> str:
    if not CONFIG.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.35,
            "responseMimeType": "application/json",
        },
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            url, params={"key": CONFIG.gemini_api_key}, json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


async def _call_openai(
    system_prompt: str, user_prompt: str, model: str, base_url: str
) -> str:
    if not CONFIG.openai_api_key and not base_url:
        raise ValueError("OPENAI_API_KEY is missing in .env")
    endpoint = f"{base_url or 'https://api.openai.com/v1'}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if CONFIG.openai_api_key:
        headers["Authorization"] = f"Bearer {CONFIG.openai_api_key}"
    payload = {
        "model": model,
        "temperature": 0.35,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def _call_anthropic(
    system_prompt: str, user_prompt: str, model: str, _: str
) -> str:
    if not CONFIG.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is missing in .env")
    headers = {
        "x-api-key": CONFIG.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": 4096,
        "temperature": 0.35,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages", headers=headers, json=payload
        )
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]


async def _call_ollama(
    system_prompt: str, user_prompt: str, model: str, base_url: str
) -> str:
    endpoint = f"{base_url or CONFIG.ollama_base_url}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(endpoint, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["message"]["content"]


PROVIDERS = {
    "gemini": _call_gemini,
    "openai": _call_openai,
    "anthropic": _call_anthropic,
    "ollama": _call_ollama,
}


async def call_provider(
    provider: str,
    model: str,
    base_url: str,
    system_prompt: str,
    user_prompt: str,
) -> str:
    adapter = PROVIDERS.get(provider)
    if not adapter:
        raise ValueError(f"Unsupported AI provider: {provider}")
    return await adapter(system_prompt, user_prompt, model, base_url)
