"""
Unit test for OpenRouter Reasoning Client
"""

import pytest
from unittest.mock import patch, MagicMock
from scanner.openrouter_client import call_openrouter_reasoning

def test_openrouter_call_mock(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-testkey")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": '{"verdict": "TAKE TRADE", "score": 8.5}',
                    "reasoning": "1. Structure intact.\n2. R:R is 2.2.\n3. Earnings > 15 days."
                }
            }
        ],
        "usage": {
            "prompt_tokens": 500,
            "completion_tokens": 150
        }
    }

    with patch("scanner.openrouter_client.requests.post", return_value=mock_resp):
        content, cost = call_openrouter_reasoning(
            system_prompt="You are a trading assistant.",
            user_prompt="Analyze symbol UJJIVAN.",
            model="deepseek/deepseek-r1"
        )

        assert "TAKE TRADE" in content
        assert cost > 0.0
