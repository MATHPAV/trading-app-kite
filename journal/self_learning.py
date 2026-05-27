"""
Self-Learning Engine — auto-updates knowledge.md from trade outcomes.

Analyzes closed trades, extracts winning patterns, and writes performance
rules to knowledge/personal/personal_edge.md. Haiku reads this file on
every scan, making scores personalized to YOUR winning patterns.

Usage:
    from journal.self_learning import SelfLearningEngine
    engine = SelfLearningEngine()
    engine.run_weekly_learning()
"""

import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import config
from journal.journal_db import get_closed_trades, get_win_rates as _db_get_win_rates

logger = logging.getLogger(__name__)

MINIMUM_TRADES: int = config.SELF_LEARNING_MIN_TRADES
_PERSONAL_EDGE_PATH = Path(__file__).parent.parent / "knowledge" / "personal" / "personal_edge.md"


# ---------------------------------------------------------------------------
# SelfLearningEngine class
# ---------------------------------------------------------------------------


class SelfLearningEngine:
    """
    Analyzes closed trades and auto-generates knowledge rules.

    The generated rules are written to personal_edge.md which Haiku
    reads on every scan — creating a feedback loop that improves
    scores for YOUR winning patterns.
    """

    def analyze_closed_trades(self, days: int = 30) -> dict[str, dict]:
        """
        Analyze closed trades from the last N days, grouped by pattern.

        Returns:
            Dict of {pattern_name: stats_dict}
        """
        closed = get_closed_trades()

        if not closed:
            logger.info("No closed trades to analyze.")
            return {}

        # Filter by date if exit_date available
        cutoff = (date.today() - timedelta(days=days)).isoformat()
        recent = [
            t for t in closed
            if (t.get("exit_date") or "9999") >= cutoff
        ]

        if not recent:
            recent = closed  # Use all if no recent ones

        # Group by pattern
        patterns: dict[str, list] = {}
        for trade in recent:
            pattern = trade.get("pattern") or "Unknown"
            patterns.setdefault(pattern, []).append(trade)

        # Calculate stats for each pattern
        pattern_stats = {}
        for pattern_name, trades in patterns.items():
            stats = self._calculate_pattern_stats(pattern_name, trades)
            if stats:
                pattern_stats[pattern_name] = stats

        logger.info("Analyzed %d trades across %d patterns", len(recent), len(pattern_stats))
        return pattern_stats

    def _calculate_pattern_stats(self, pattern_name: str, trades: list[dict]) -> dict:
        """Calculate win rate, duration, P&L for a pattern."""
        if not trades:
            return {}

        wins = [t for t in trades if t.get("outcome") in ("T1_HIT", "T2_HIT")]
        losses = [t for t in trades if t.get("outcome") == "SL_HIT"]
        total = len(trades)
        win_rate = (len(wins) / total) * 100 if total > 0 else 0

        # Duration calculation
        durations = []
        for t in trades:
            entry_date = t.get("entry_date", "")
            exit_date = t.get("exit_date", "")
            if entry_date and exit_date:
                try:
                    d1 = datetime.fromisoformat(entry_date).date() if "T" in entry_date else date.fromisoformat(entry_date)
                    d2 = datetime.fromisoformat(exit_date).date() if "T" in exit_date else date.fromisoformat(exit_date)
                    durations.append((d2 - d1).days)
                except (ValueError, TypeError):
                    pass

        avg_duration = sum(durations) / len(durations) if durations else 0

        # P&L
        pnls = [t.get("pnl", 0) or 0 for t in trades]
        avg_pnl = sum(pnls) / len(pnls) if pnls else 0
        total_pnl = sum(pnls)

        # Winning P&L vs losing P&L
        win_pnls = [t.get("pnl", 0) or 0 for t in wins]
        loss_pnls = [t.get("pnl", 0) or 0 for t in losses]
        avg_win = sum(win_pnls) / len(win_pnls) if win_pnls else 0
        avg_loss = sum(loss_pnls) / len(loss_pnls) if loss_pnls else 0

        return {
            "pattern": pattern_name,
            "total_trades": total,
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(win_rate, 1),
            "avg_duration_days": round(avg_duration, 1),
            "avg_pnl": round(avg_pnl, 0),
            "total_pnl": round(total_pnl, 0),
            "avg_win_pnl": round(avg_win, 0),
            "avg_loss_pnl": round(avg_loss, 0),
        }

    def generate_knowledge_update(self, pattern_stats: dict[str, dict]) -> list[str]:
        """
        Generate markdown entries for knowledge.md based on pattern stats.

        Returns:
            List of markdown strings, one per pattern.
        """
        updates = []

        for pattern_name, stats in pattern_stats.items():
            if not stats or stats["total_trades"] < 3:
                continue  # Skip patterns with too few trades

            win_rate = stats["win_rate"]
            wins = stats["wins"]
            total = stats["total_trades"]
            avg_dur = stats["avg_duration_days"]
            avg_pnl = stats["avg_pnl"]

            # Determine recommendation
            if win_rate >= 70:
                recommendation = "HIGH CONVICTION — actively look for this pattern"
                emoji = "🟢"
            elif win_rate >= 50:
                recommendation = "MODERATE — trade with standard position size"
                emoji = "🟡"
            else:
                recommendation = "AVOID — below 50% win rate, skip unless exceptional setup"
                emoji = "🔴"

            entry = f"""## {emoji} {pattern_name}

**Performance (last 30 days):**
- Win Rate: {wins}/{total} ({win_rate:.0f}%)
- Average Duration: {avg_dur} days
- Average P&L per trade: ₹{avg_pnl:,.0f}
- Total P&L: ₹{stats['total_pnl']:,.0f}
- Avg Win: ₹{stats['avg_win_pnl']:,.0f} | Avg Loss: ₹{stats['avg_loss_pnl']:,.0f}

**Recommendation:** {recommendation}

**Rules for Haiku scoring:**
- If this pattern appears AND win rate > 60%: boost score by +1
- If this pattern appears AND win rate < 40%: reduce score by -1
- Duration expectation: {avg_dur} days (set timeframe accordingly)

---
"""
            updates.append(entry)

        return updates

    def update_knowledge_md(self, updates: list[str]) -> bool:
        """
        Write pattern rules to knowledge/personal/personal_edge.md.

        Overwrites the file with fresh data each time (not append).
        """
        if not updates:
            logger.info("No updates to write to personal_edge.md")
            return False

        _PERSONAL_EDGE_PATH.parent.mkdir(parents=True, exist_ok=True)

        today = date.today().isoformat()
        header = f"""# Personal Edge — Auto-Generated by Self-Learning Engine

**Last updated:** {today}
**Source:** Closed trade outcomes from journal

These rules are automatically read by Haiku on every scan.
Patterns with high win rates get boosted scores.
Patterns with low win rates get reduced scores.

---

"""
        content = header + "\n".join(updates)
        _PERSONAL_EDGE_PATH.write_text(content, encoding="utf-8")
        logger.info("personal_edge.md updated with %d patterns", len(updates))
        return True

    def run_weekly_learning(self) -> dict[str, Any]:
        """
        Main entry point — run the full self-learning pipeline.

        Call this weekly (e.g., Sunday evening after market close).

        Returns:
            Summary dict.
        """
        logger.info("=" * 50)
        logger.info("SELF-LEARNING ENGINE — Weekly Update")
        logger.info("=" * 50)

        # Step 1: Analyze closed trades
        pattern_stats = self.analyze_closed_trades(days=30)

        if not pattern_stats:
            logger.info("No patterns to analyze (need closed trades with patterns)")
            return {"patterns_analyzed": 0, "knowledge_updated": False}

        # Step 2: Generate knowledge entries
        updates = self.generate_knowledge_update(pattern_stats)

        # Step 3: Update knowledge.md
        updated = self.update_knowledge_md(updates)

        summary = {
            "patterns_analyzed": len(pattern_stats),
            "patterns_written": len(updates),
            "knowledge_updated": updated,
            "pattern_stats": pattern_stats,
        }

        logger.info("Self-learning complete: %d patterns analyzed, %d written",
                    len(pattern_stats), len(updates))
        return summary


# ---------------------------------------------------------------------------
# Convenience functions (backward compatible with existing imports)
# ---------------------------------------------------------------------------


def compute_win_rates() -> dict[str, Any]:
    """Compute win rates from closed trades. Returns {} if < MINIMUM_TRADES."""
    return _db_get_win_rates()


def update_knowledge_md(win_rates: dict[str, Any]) -> bool:
    """
    Write performance rules to personal_edge.md.

    Accepts win_rates dict directly (from compute_win_rates or test data).
    """
    if not win_rates:
        return False

    engine = SelfLearningEngine()

    # Build pattern stats from win_rates["by_pattern"] if available
    by_pattern = win_rates.get("by_pattern", {})
    if not by_pattern:
        return False

    # Convert by_pattern format to what generate_knowledge_update expects
    pattern_stats = {}
    for name, stats in by_pattern.items():
        pattern_stats[name] = {
            "pattern": name,
            "total_trades": stats.get("total", 0),
            "wins": stats.get("wins", 0),
            "losses": stats.get("total", 0) - stats.get("wins", 0),
            "win_rate": stats.get("win_rate", 0),
            "avg_duration_days": 0,
            "avg_pnl": 0,
            "total_pnl": 0,
            "avg_win_pnl": 0,
            "avg_loss_pnl": 0,
        }

    updates = engine.generate_knowledge_update(pattern_stats)
    return engine.update_knowledge_md(updates)


def get_live_context(win_rates: dict[str, Any]) -> str:
    """Build compact context string for Claude prompts."""
    if not win_rates:
        return ""

    total = win_rates.get("total_trades", 0)
    overall = win_rates.get("overall_win_rate", 0)

    parts = [f"PERSONAL EDGE (from {total} trades, {overall}% win rate):"]

    by_pattern = win_rates.get("by_pattern", {})
    best = [(k, v) for k, v in by_pattern.items() if v["total"] >= 3 and v["win_rate"] >= 50]
    best.sort(key=lambda x: x[1]["win_rate"], reverse=True)
    if best:
        best_str = ", ".join(f"{k} {v['win_rate']}%" for k, v in best[:3])
        parts.append(f"Best setups: {best_str}")

    avoid = [(k, v) for k, v in by_pattern.items() if v["total"] >= 3 and v["win_rate"] < 40]
    if avoid:
        avoid_str = ", ".join(f"{k} {v['win_rate']}%" for k, v in avoid[:3])
        parts.append(f"Avoid: {avoid_str}")

    by_sector = win_rates.get("by_sector", {})
    best_sec = [(k, v) for k, v in by_sector.items() if v["total"] >= 3 and v["win_rate"] >= 50]
    best_sec.sort(key=lambda x: x[1]["win_rate"], reverse=True)
    if best_sec:
        sec_str = ", ".join(f"{k} {v['win_rate']}%" for k, v in best_sec[:3])
        parts.append(f"Best sectors: {sec_str}")

    return "\n".join(parts)


def run(client: Any = None) -> dict[str, Any]:
    """Main entry point — compute win rates and update knowledge base."""
    engine = SelfLearningEngine()
    return engine.run_weekly_learning()
