import anthropic
import json
from typing import Optional, Dict, Any, List
from loguru import logger
from core.config import settings

client = None
if settings.ANTHROPIC_API_KEY and settings.AI_ENABLED:
    client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

DEFAULT_SYSTEM_PROMPT = """You are TradeMinds AI, expert quantitative trading system.
Analyze markets using technicals, price action, context.

RULES:
1. Respond ONLY in valid JSON
2. No markdown, no explanations outside JSON
3. Be conservative - prefer HOLD over weak signals
4. Respect risk limits strictly

JSON FORMAT:
{
  "signal": "buy" | "sell" | "hold",
  "confidence": 0.0-1.0,
  "entry_price": float or null,
  "stop_loss": float,
  "take_profit": float,
  "lot_size_pct": 0.0-1.0,
  "reasoning": "concise explanation",
  "key_factors": ["factor1"],
  "risk_level": "low" | "medium" | "high"
}"""

async def analyze_market(symbol, market_type, strategy_name, strategy_params,
    indicators, recent_news, economic_events, current_price, bid, ask, spread,
    open_positions, max_positions, account_balance, daily_pnl,
    max_daily_loss_pct, max_risk_pct, ai_system_prompt_override=None):

    if not client or not settings.AI_ENABLED:
        return {"signal": "hold", "confidence": 0.0, "reasoning": "AI disabled"}

    system = ai_system_prompt_override or DEFAULT_SYSTEM_PROMPT
    daily_loss_limit = account_balance * max_daily_loss_pct / 100
    daily_loss_used = abs(daily_pnl) if daily_pnl < 0 else 0
    risk_context = "normal"
    if daily_loss_used > daily_loss_limit * 0.8: risk_context = "critical"
    elif daily_loss_used > daily_loss_limit * 0.5: risk_context = "elevated"

    user_message = f"""MARKET ANALYSIS
Symbol: {symbol} | Market: {market_type}
Price: {current_price:.5f} | Spread: {spread:.5f}
Strategy: {strategy_name}
Indicators: {json.dumps(indicators, indent=2)}
News: {chr(10).join(f"- {n}" for n in recent_news[:5]) if recent_news else "None"}
Account: ${account_balance:.2f} | Daily P&L: ${daily_pnl:.2f}
Risk: {risk_context} | Open: {open_positions}/{max_positions}
Provide signal. If max positions or critical risk → HOLD."""

    try:
        response = await client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=settings.ANTHROPIC_MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": user_message}],
            temperature=0.2,
        )
        raw = response.content[0].text.strip()
        if raw.startswith("```json"): raw = raw[7:]
        if raw.startswith("```"): raw = raw[3:]
        if raw.endswith("```"): raw = raw[:-3]
        raw = raw.strip()
        result = json.loads(raw)
        if result.get("confidence", 0) < settings.AI_MIN_CONFIDENCE:
            result["signal"] = "hold"
        logger.info(f"AI {symbol}: {result['signal']} @ {result.get('confidence', 0):.2f}")
        return result
    except Exception as e:
        logger.error(f"AI error {symbol}: {e}")
        return {"signal": "hold", "confidence": 0.0, "reasoning": str(e)[:100]}

async def analyze_sentiment(symbol, currency, news_headlines):
    if not client or not settings.AI_ENABLED:
        return {"sentiment": "neutral", "score": 0.0}
    try:
        response = await client.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=512,
            system="Analyze financial news sentiment. JSON only.",
            messages=[{
                "role": "user",
                "content": f"Analyze {symbol} ({currency}) sentiment:
"
                          f"{chr(10).join(f'- {h}' for h in news_headlines[:10])}

"
                          f'JSON: {{"sentiment": "bullish"|"bearish"|"neutral", '
                          f'"score": -1.0 to 1.0, "key_themes": ["t1"], "impact": "low"|"medium"|"high"}}'
            }],
            temperature=0.3,
        )
        return json.loads(response.content[0].text.strip())
    except Exception as e:
        logger.error(f"Sentiment error: {e}")
        return {"sentiment": "neutral", "score": 0.0}
