"""
OpenRouter API Client — Supports Reasoning Models (DeepSeek R1 / V3, Claude 3.7 Thinking, o3-mini).

Implements OpenAI-compatible OpenRouter API calls for Phase 2 deep-dive,
position review, and knowledge synthesis reasoning tasks.

Usage:
    from scanner.openrouter_client import call_openrouter_reasoning
    
    response_text, cost = call_openrouter_reasoning(
        model="deepseek/deepseek-r1",
        system_prompt="...",
        user_prompt="..."
    )
"""

import json
import logging
import os
from typing import Dict, Any, Tuple, Optional
import requests
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

def call_openrouter_reasoning(
    system_prompt: str,
    user_prompt: str,
    model: str = "deepseek/deepseek-r1",
    temperature: float = 0.0,
    max_tokens: int = 4000,
    api_key: Optional[str] = None,
) -> Tuple[str, float]:
    """
    Call OpenRouter API with a reasoning model.

    Args:
        system_prompt: System prompt string
        user_prompt: User prompt string
        model: OpenRouter model identifier (e.g., 'deepseek/deepseek-r1', 'anthropic/claude-3.7-sonnet:thinking', 'openai/o3-mini')
        temperature: Sampling temperature (0.0 recommended)
        max_tokens: Maximum response tokens

    Returns:
        Tuple of (response_text, estimated_cost_usd)
    """
    key = api_key or os.getenv("OPENROUTER_API_KEY", "")
    if not key:
        raise ValueError("OPENROUTER_API_KEY is not set in environment or .env file.")

    headers = {
        "Authorization": f"Bearer {key}",
        "HTTP-Referer": "https://trading-app-kite.local",
        "X-Title": "Trading App Kite Intelligence",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    # Enable reasoning parameter if model supports explicit reasoning tokens
    if "r1" in model.lower() or "thinking" in model.lower() or "o3" in model.lower():
        payload["reasoning"] = {"max_tokens": 2000}

    logger.info("Calling OpenRouter model: %s", model)
    resp = requests.post(OPENROUTER_API_URL, headers=headers, json=payload, timeout=60)

    if resp.status_code != 200:
        logger.error("OpenRouter API error [%d]: %s", resp.status_code, resp.text)
        resp.raise_for_status()

    data = resp.json()
    choice = data["choices"][0]["message"]
    
    # Extract content and optional reasoning chain-of-thought
    content = choice.get("content", "")
    reasoning_content = choice.get("reasoning", "")
    if reasoning_content:
        logger.debug("Reasoning Chain-of-Thought:\n%s", reasoning_content)

    # Estimate cost from token usage if available
    usage = data.get("usage", {})
    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)
    
    # Approximate pricing for DeepSeek R1 / V3 on OpenRouter (~$0.55 / 1M prompt, ~$2.19 / 1M completion)
    cost = ((prompt_tokens * 0.55) + (completion_tokens * 2.19)) / 1_000_000

    return content, round(cost, 6)
