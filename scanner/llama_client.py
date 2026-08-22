"""
Llama 3.3 70B API Client — Instruction & Synthesis Model via OpenRouter

Used for:
- Daily 8 PM Post-Market Open Positions Review
- Friday 8 PM Weekly Candidate & Opportunity Loss Analysis
"""

import logging
import os
import requests
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "openai/gpt-oss-120b"

def call_llama_3_3(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.0,
    max_tokens: int = 2500,
) -> str:
    """
    Call Groq GPT-120B (openai/gpt-oss-120b) API (Primary) or OpenRouter (Fallback).
    """
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    # 1. Try Groq API with openai/gpt-oss-120b
    if groq_key and not groq_key.startswith("gsk_placeholder"):
        headers = {
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": GROQ_MODEL,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=20)
            if resp.status_code == 200:
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                logger.info("Successfully generated response via Groq API (openai/gpt-oss-120b).")
                return content.strip()
        except Exception as exc:
            logger.warning("Groq API call failed: %s — Falling back to OpenRouter.", exc)

    # 2. Fallback to OpenRouter
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not openrouter_key:
        logger.warning("Neither GROQ_API_KEY nor OPENROUTER_API_KEY available.")
        return ""

    headers = {
        "Authorization": f"Bearer {openrouter_key}",
        "HTTP-Referer": "https://trading-app-kite.local",
        "X-Title": "Trading App Kite Intelligence",
        "Content-Type": "application/json",
    }
    payload = {
        "model": OPENROUTER_MODEL,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    try:
        resp = requests.post(OPENROUTER_API_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        logger.info("Successfully generated response via OpenRouter (openai/gpt-oss-120b).")
        return content.strip()
    except Exception as exc:
        logger.error("OpenRouter API call failed: %s", exc)
        return ""
