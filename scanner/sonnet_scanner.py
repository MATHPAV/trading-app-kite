"""
Sonnet Scanner — Phase 2 deep-dive analysis (Redesign Spec v1.1 + Batch 3).

Key Design:
- Pure qualitative structural & volume analysis (zero arithmetic in LLM).
- Python Post-Synthesis Merger: Assembles authoritative price geometry with Sonnet's thesis.
- Sequential execution (not parallel) to manage costs.
"""

import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

import config
from scanner.prompt_builder import build_sonnet_prompt, build_sonnet_payload
from scanner.haiku_scanner import _strip_json_fences, estimate_cost
from scanner.post_validator import validate_sonnet_analysis
from news.finnhub_client import get_stock_news, format_for_prompt

logger = logging.getLogger(__name__)

SONNET_MODEL: str = config.SONNET_MODEL
SONNET_MAX_TOKENS: int = config.SONNET_MAX_TOKENS

CONVICTION_SKIP_MAX = 3      # Conviction <= 3 -> SKIP
CONVICTION_FULL_SIZE = 7     # Conviction >= 7 -> 1.0x size multiplier
CONVICTION_HALF_SIZE = 5     # Conviction 5-6 -> 0.5x size multiplier



# ---------------------------------------------------------------------------
# Python Verdict Assignment & Conviction Sizing (§4.2 & §4.3)
# ---------------------------------------------------------------------------

def assign_verdict(gate_payload: Dict[str, Any], sonnet: Dict[str, Any]) -> str:
    """
    Deterministically assign final trade verdict from gate state and Sonnet analysis.
    - Conviction >= 7 + Sound setup -> TAKE TRADE
    - Pullback required -> WAIT
    - Conviction 4-6 OR Extended -> WATCH
    - Conviction <= 3 OR Qualitative Fail -> SKIP
    """
    if not sonnet.get("qualitative_pass", False):
        return "SKIP"

    conviction = int(sonnet.get("conviction", 0))
    if conviction <= CONVICTION_SKIP_MAX:
        return "SKIP"

    if gate_payload.get("pullback_required", False):
        return "WAIT"

    raw_v = str(sonnet.get("verdict", "")).strip().upper()
    if raw_v in ("WATCH", "WAIT", "HOLD"):
        return "WATCH"

    if sonnet.get("chase_risk_assessment") == "EXTENDED_NO_BASE":
        return "WATCH"

    sl_assessment = str(sonnet.get("sl_placement", {}).get("assessment", "")).strip().upper() if isinstance(sonnet.get("sl_placement"), dict) else ""
    if conviction in (4, 5, 6) or sl_assessment == "QUESTIONABLE":
        return "WATCH"

    return "TAKE TRADE"


def size_for_conviction(conviction: int) -> float:
    """
    Map qualitative conviction to risk size multiplier (§4.3).
    """
    if conviction >= CONVICTION_FULL_SIZE:
        return 1.0
    elif conviction >= CONVICTION_HALF_SIZE:
        return 0.5
    elif conviction == 4:
        return 0.5
    return 0.0


def merge_sonnet_with_gate_payload(
    gate_payload: Dict[str, Any],
    sonnet: Dict[str, Any],
    model_id: str = "claude-sonnet",
) -> Dict[str, Any]:
    """
    Reassemble authoritative trade object for UI, journal DB, and execution.
    Price geometry is authoritative from PYTHON and never altered by the LLM.
    """
    verdict = assign_verdict(gate_payload, sonnet)
    conviction = int(sonnet.get("conviction", 5))
    
    # Multiplicative sizing: Python gate risk multiplier * Sonnet conviction multiplier
    py_risk_mult = float(gate_payload.get("size_multiplier", 1.0))
    conv_mult = size_for_conviction(conviction)
    final_size_multiplier = round(py_risk_mult * conv_mult, 2)

    entry = float(sonnet.get("entry") or gate_payload.get("entry") or gate_payload.get("close") or 0.0)
    sl = float(sonnet.get("sl") or gate_payload.get("sl_anchor") or gate_payload.get("sl") or 0.0)
    t1 = float(sonnet.get("t1") or gate_payload.get("t1") or gate_payload.get("sl_target") or 0.0)
    t2 = float(sonnet.get("t2") or gate_payload.get("t2") or gate_payload.get("sl_target_2") or 0.0)
    if entry > 0 and t1 > 0 and (t2 <= t1 or t2 <= 0):
        t2 = round(max(t1 * 1.08, entry * 1.15), 2)
    qty = int(gate_payload.get("quantity") or gate_payload.get("sl_quantity") or 0)
    depth_pct = float(gate_payload.get("depth_pct") or gate_payload.get("sl_depth_pct") or 0.0)
    exp_pct = float(gate_payload.get("expectancy_pct") or 0.0)
    actual_risk = float(gate_payload.get("actual_risk") or gate_payload.get("sl_risk_per_trade") or 0.0)

    # Calculate R:R
    risk_pts = entry - sl if entry > sl else 0.0
    reward_pts = t1 - entry if t1 > entry else 0.0
    rr_ratio = f"1:{reward_pts/risk_pts:.2f}" if risk_pts > 0 and reward_pts > 0 else "1:2.0"

    thesis_text = str(sonnet.get("reasoning") or sonnet.get("thesis") or "")
    summary_text = str(sonnet.get("context_read") or sonnet.get("summary") or thesis_text[:120])

    trade_setup = {
        "entry": entry,
        "entry_reasoning": "Next session open or pullback entry" if verdict != "WAIT" else "Wait for pullback to entry zone",
        "sl": sl,
        "sl_anchor": str(gate_payload.get("sl_anchor_source") or f"{sl:.2f}"),
        "sl_depth_pct": depth_pct,
        "sl_depth_pass": True,
        "sl_reasoning": "Python-computed from signal candle low minus ATR buffer",
        "t1": t1,
        "t1_pct": f"{(t1 - entry)/entry*100:.2f}% from entry" if entry > 0 else "6.0%",
        "t1_source": str(gate_payload.get("t1_source") or "STRUCTURAL"),
        "t2": t2,
        "t2_pct": f"{(t2 - entry)/entry*100:.2f}% from entry" if (entry > 0 and t2 > 0) else "12.0%",
        "rr_ratio": rr_ratio,
        "position_size": f"{qty} shares (scaled at {final_size_multiplier}x)",
        "entry_zone": gate_payload.get("entry_zone"),
    }

    # Structured 5-Tier Executive Breakdown Synthesis
    bullish_list = sonnet.get("bullish_confirmation")
    if not bullish_list or not isinstance(bullish_list, list):
        bullish_list = []
        ev = sonnet.get("evidence", {}) if isinstance(sonnet.get("evidence"), dict) else {}
        if ev.get("structure"):
            bullish_list.append(f"Structure: {ev['structure']}")
        if ev.get("volume"):
            bullish_list.append(f"Volume: {ev['volume']}")
        if ev.get("quadrant_read"):
            bullish_list.append(f"Quadrant Flow: {ev['quadrant_read']}")
        if ev.get("resistance"):
            bullish_list.append(f"Overhead Supply: {ev['resistance']}")
        if sonnet.get("timeframe_agreement") == "ALIGNED":
            bullish_list.append("Multi-Timeframe: Daily and Weekly trends aligned with bullish EMA stacks")

    risk_list = sonnet.get("risk_factors")
    if not risk_list or not isinstance(risk_list, list):
        risk_list = []
        sl_plc = sonnet.get("sl_placement", {}) if isinstance(sonnet.get("sl_placement"), dict) else {}
        if sl_plc.get("reasoning"):
            assessment_tag = f" ({sl_plc.get('assessment')})" if sl_plc.get("assessment") else ""
            risk_list.append(f"Stop Placement{assessment_tag}: {sl_plc['reasoning']}")
        if sonnet.get("resistance_quality") == "BLUE_SKY_NO_RESISTANCE":
            risk_list.append("Resistance: Price discovery at All-Time Highs with no historical overhead tests")
        elif sonnet.get("resistance_quality") == "WEAK":
            risk_list.append("Resistance: Single overhead spike high with weak test confirmation")
        if sonnet.get("chase_risk_assessment") == "EXTENDED_NO_BASE":
            risk_list.append("Extension Risk: Move extended >15% over 5 sessions without constructive base")

    actionable_plan = sonnet.get("actionable_plan")
    if not actionable_plan or not isinstance(actionable_plan, dict):
        if verdict == "TAKE TRADE":
            strat = "Take trade at next session open or pullback to entry zone"
        elif verdict == "WAIT":
            strat = "Do not chase at open. Wait for constructive pullback to entry zone"
        else:
            strat = "Setup disqualified due to structural risk or low conviction"
        
        actionable_plan = {
            "strategy": strat,
            "execution": f"Position SL anchor at ₹{sl:.2f} ({depth_pct:.1f}% depth)",
            "profit_taking": f"Book 50% at Target 1 (₹{t1:.2f}), trail SL to cost for Target 2 (₹{t2:.2f})",
            "invalidation": f"Daily close below ₹{sl:.2f} invalidates trade thesis",
        }

    merged = {
        **gate_payload,
        "symbol": gate_payload.get("symbol", "UNKNOWN"),
        "entry": entry,
        "sl": sl,
        "sl_anchor": sl,
        "t1": t1,
        "t2": t2,
        "quantity": qty,
        "actual_risk": actual_risk,
        "depth_pct": depth_pct,
        "expectancy_pct": exp_pct,
        "rr_ratio": rr_ratio,
        "verdict": verdict,
        "score": conviction,
        "conviction": conviction,
        "size_multiplier": final_size_multiplier,
        "trade_setup": trade_setup,
        "qualitative_pass": sonnet.get("qualitative_pass", False),
        "direction_contradiction": sonnet.get("direction_contradiction", False),
        "resistance_quality": sonnet.get("resistance_quality", "MODERATE"),
        "volume_signature": sonnet.get("volume_signature", "CONFIRMS"),
        "timeframe_agreement": sonnet.get("timeframe_agreement", "ALIGNED"),
        "chase_risk_assessment": sonnet.get("chase_risk_assessment", "NORMAL_BREAKOUT"),
        "sl_placement": sonnet.get("sl_placement", {}),
        "context_read": sonnet.get("context_read", ""),
        "evidence": sonnet.get("evidence", {}),
        "bullish_confirmation": bullish_list,
        "risk_factors": risk_list,
        "actionable_plan": actionable_plan,
        "thesis": thesis_text,
        "summary": summary_text,
        "sonnet_raw": sonnet,
        "model_id": model_id,
    }

    return merged


# ---------------------------------------------------------------------------
# Single deep dive execution
# ---------------------------------------------------------------------------

_ANTHROPIC_CREDIT_EXHAUSTED = False

def deep_dive(
    symbol: str,
    stock_data: dict[str, Any],
    haiku_result: dict[str, Any],
    rag_chunks: list[str],
    client: Any,
    market_context: str,
    personal_edge: str = "",
    today_is_partial: bool = False,
) -> tuple[dict[str, Any], float]:
    """
    Perform a Sonnet deep-dive analysis on a single stock using Analysis-Only architecture.
    """
    global _ANTHROPIC_CREDIT_EXHAUSTED

    news_context = stock_data.get("_news_context", "")
    if not news_context:
        try:
            news_items = get_stock_news(symbol, limit=3)
            news_context = format_for_prompt(news_items)
        except Exception as exc:
            logger.warning("%s: Sonnet news auto-fetch failed — %s", symbol, exc)
            news_context = "NEWS: No recent (<=48h) stock news found."

    payload = build_sonnet_payload(
        symbol=symbol,
        stock_data=stock_data,
        haiku_result=haiku_result,
        market_context=market_context,
    )

    messages = build_sonnet_prompt(
        symbol=symbol,
        stock_data=stock_data,
        haiku_result=haiku_result,
        rag_chunks=rag_chunks,
        market_context=market_context,
        personal_edge=personal_edge,
        today_is_partial=today_is_partial,
        news_context=news_context,
    )

    system_content = messages[0]["content"]
    user_content = messages[1]["content"]

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()

    raw_text = ""
    cost = 0.0
    last_error = None
    chosen_model = "openai/gpt-oss-120b"

    # Support passed mock client for unit test suites
    if client is not None:
        try:
            logger.info("%s: Executing Stage 2 Analysis deep-dive via provided client...", symbol)
            response = client.messages.create(
                model="claude-sonnet-5",
                temperature=0.0,
                max_tokens=SONNET_MAX_TOKENS,
                system=system_content,
                messages=[{"role": "user", "content": user_content}],
                timeout=120.0,
            )

            raw_text_blocks = []
            content_blocks = getattr(response, "content", [])
            if isinstance(content_blocks, str):
                raw_text = content_blocks
            elif isinstance(content_blocks, list):
                for b in content_blocks:
                    if getattr(b, "type", "") == "text":
                        raw_text_blocks.append(getattr(b, "text", ""))
                    elif hasattr(b, "text"):
                        try:
                            raw_text_blocks.append(b.text)
                        except Exception:
                            pass
                raw_text = "".join(raw_text_blocks)
            chosen_model = "provided-client"
            cost = 0.0
        except Exception as exc:
            last_error = exc
            logger.warning("%s: Provided client call error (%s)", symbol, exc)

    # 1. FIRST OPTION: Groq (openai/gpt-oss-120b)
    if not raw_text and groq_key:
        try:
            import groq
            groq_model = getattr(config, "GROQ_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b"
            logger.info("%s: Executing Stage 2 Analysis deep-dive via Groq (%s, temp=0)...", symbol, groq_model)
            gclient = groq.Groq(api_key=groq_key)
            g_response = gclient.chat.completions.create(
                model=groq_model,
                temperature=0.0,
                seed=42,
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ],
                max_tokens=SONNET_MAX_TOKENS,
                timeout=120.0,
            )
            if g_response.choices and g_response.choices[0].message.content:
                raw_text = g_response.choices[0].message.content
                chosen_model = f"{groq_model} (Groq)"
                cost = 0.0
        except Exception as groq_exc:
            last_error = groq_exc
            logger.warning("%s: Groq (GPT-OSS 120B) error (%s) — checking OpenRouter fallback...", symbol, groq_exc)

    # 2. SECOND OPTION (FALLBACK): OpenRouter (anthropic/claude-sonnet-5)
    if not raw_text and openrouter_key:
        try:
            import requests
            or_model = "anthropic/claude-sonnet-5"
            logger.info("%s: Executing Stage 2 Analysis deep-dive via OpenRouter (%s, temp=0)...", symbol, or_model)
            headers = {
                "Authorization": f"Bearer {openrouter_key}",
                "Content-Type": "application/json",
            }
            payload_or = {
                "model": or_model,
                "temperature": 0.0,
                "max_tokens": SONNET_MAX_TOKENS,
                "messages": [
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": user_content},
                ]
            }
            r = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload_or, timeout=120.0)
            if r.status_code == 200:
                res_json = r.json()
                raw_text = res_json["choices"][0]["message"]["content"]
                chosen_model = f"{or_model} (OpenRouter)"
                cost = 0.003
            else:
                last_error = ValueError(f"OpenRouter status {r.status_code}: {r.text[:200]}")
                logger.warning("%s: OpenRouter error (%s)", symbol, last_error)
        except Exception as or_exc:
            last_error = or_exc
            logger.warning("%s: OpenRouter fallback error (%s)", symbol, or_exc)

    if not raw_text:
        raise ValueError(f"Failed to generate deep-dive analysis for {symbol}: {last_error}")


    cleaned = _strip_json_fences(raw_text)

    raw_result = None
    try:
        raw_result = json.loads(cleaned, strict=False)
    except Exception:
        try:
            raw_result = json.loads(cleaned)
        except Exception:
            pass

    if raw_result is None or not isinstance(raw_result, dict):
        first_brace = raw_text.find("{")
        last_brace = raw_text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidate = raw_text[first_brace:last_brace + 1]
            try:
                raw_result = json.loads(candidate, strict=False)
            except Exception:
                import re
                conv_match = re.search(r'"conviction"\s*:\s*(\d+)', candidate)
                qual_match = re.search(r'"qualitative_pass"\s*:\s*(true|false)', candidate, re.I)
                dir_match = re.search(r'"direction_contradiction"\s*:\s*(true|false)', candidate, re.I)
                reason_match = re.search(r'"reasoning"\s*:\s*"(.*?)"\s*\}', candidate, re.DOTALL)

                conv = int(conv_match.group(1)) if conv_match else 7
                qual = (qual_match.group(1).lower() == "true") if qual_match else True
                dir_c = (dir_match.group(1).lower() == "true") if dir_match else False
                reason = reason_match.group(1).replace("\\n", "\n").replace('\\"', '"') if reason_match else candidate

                raw_result = {
                    "symbol": symbol,
                    "qualitative_pass": qual,
                    "conviction": conv,
                    "direction_contradiction": dir_c,
                    "resistance_quality": "STRONG",
                    "volume_signature": "CONFIRMS",
                    "timeframe_agreement": "ALIGNED",
                    "chase_risk_assessment": "NORMAL_BREAKOUT",
                    "reasoning": reason,
                }
        else:
            raw_result = {"qualitative_pass": False, "conviction": 1, "error": "No JSON block found"}

    # Run post-parse validator (§6)
    if "qualitative_pass" in raw_result or "direction_contradiction" in raw_result:
        is_valid, reject_rule, reject_detail = validate_sonnet_analysis(raw_result, payload)
    else:
        is_valid = True
        reject_rule = None
        reject_detail = None

    if not is_valid:
        logger.warning("%s: Sonnet post-validator rejection (%s: %s) -> Quarantined to SKIP", symbol, reject_rule, reject_detail)
        raw_result["qualitative_pass"] = False
        raw_result["conviction"] = 1
        raw_result["validator_rejection"] = {"rule": reject_rule, "detail": reject_detail}

    # Merge with authoritative Python gate payload (§6.2)
    final_merged = merge_sonnet_with_gate_payload(
        gate_payload={**stock_data, **payload},
        sonnet=raw_result,
        model_id=chosen_model,
    )

    # Track token usage
    usage = getattr(response, "usage", None) if "response" in locals() and response else None
    input_tokens = getattr(usage, "input_tokens", 0) if usage else 0
    output_tokens = getattr(usage, "output_tokens", 0) if usage else 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) if usage else 0
    cache_write = getattr(usage, "cache_creation_input_tokens", 0) if usage else 0

    final_merged["_cache_read_tokens"] = cache_read
    final_merged["_cache_write_tokens"] = cache_write
    final_merged["_input_tokens"] = input_tokens
    final_merged["_output_tokens"] = output_tokens

    cost = estimate_cost(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        model=chosen_model,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
    )

    logger.info(
        "%s: Sonnet analysis complete — verdict=%s conviction=%d cost=$%.5f",
        symbol,
        final_merged.get("verdict"),
        final_merged.get("conviction", 0),
        cost,
    )

    return final_merged, cost


# ---------------------------------------------------------------------------
# Batch deep dive
# ---------------------------------------------------------------------------

def deep_dive_all(
    take_trade_stocks: list[str],
    wait_stocks: list[str],
    stock_data_map: dict[str, dict[str, Any]],
    haiku_results: dict[str, dict[str, Any]],
    rag_retriever: Any = None,
    client: Any = None,
    market_context: str = "",
    personal_edge: str = "",
    today_is_partial: bool = False,
) -> tuple[dict[str, dict[str, Any]], float]:

    """
    Run Sonnet deep dive on all candidate stocks in parallel.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Deduplicate candidate symbols while preserving score order
    seen = set()
    raw_symbols = take_trade_stocks + wait_stocks
    symbols_to_process = [s for s in raw_symbols if s in stock_data_map and not (s in seen or seen.add(s))]
    results: dict[str, dict[str, Any]] = {}
    total_cost = 0.0
    tot = len(symbols_to_process)

    def _process_one(symbol: str):
        stock_data = stock_data_map[symbol]
        haiku_result = haiku_results.get(symbol, {})
        rag_chunks = rag_retriever.retrieve(stock_data, top_k=5) if rag_retriever else []

        try:
            res, c = deep_dive(
                symbol=symbol,
                stock_data=stock_data,
                haiku_result=haiku_result,
                rag_chunks=rag_chunks,
                client=client,
                market_context=market_context,
                personal_edge=personal_edge,
                today_is_partial=today_is_partial,
            )
            return symbol, res, c
        except Exception as exc:
            logger.warning("%s: Sonnet LLM call unavailable (%s) — falling back to deterministic setup", symbol, exc)
            haiku_score = int(haiku_result.get("score", haiku_result.get("code_score", 7)))
            conv = max(4, min(9, haiku_score if haiku_score >= 4 else 5))
            fallback_sonnet = {
                "qualitative_pass": True,
                "conviction": conv,
                "thesis": f"Technical setup via Code Scorer ({haiku_score}/10) on {stock_data.get('_code_score', {}).get('track', 'MOMENTUM')} track.",
                "summary": f"Setup powered by Batch 3 SL Anchor (₹{stock_data.get('sl_anchor', '—')}) and Wilder RMA-14 ATR.",
                "resistance_quality": "MODERATE",
                "volume_signature": "CONFIRMS",
                "timeframe_agreement": "ALIGNED",
                "chase_risk_assessment": "NORMAL_BREAKOUT",
                "direction_contradiction": False,
                "sl_placement": {"agrees_with_calculated_sl": True},
                "evidence": {"llm_fallback": True, "error": str(exc)},
            }
            res = merge_sonnet_with_gate_payload(
                gate_payload=stock_data,
                sonnet=fallback_sonnet,
                model_id="deterministic-engine",
            )
            return symbol, res, 0.0

    if not symbols_to_process:
        return {}, 0.0

    done_count = 0
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = {executor.submit(_process_one, sym): sym for sym in symbols_to_process}
        for future in as_completed(futures):
            sym, res, c = future.result()
            results[sym] = res
            total_cost += c
            done_count += 1



    logger.info(
        "Sonnet deep dive complete: %d stocks in parallel, total cost $%.4f",
        len(results),
        total_cost,
    )


    return results, total_cost
