"""LLM-powered conversation intelligence (Tier 2).

Handles complex multi-message conversations where rule-based parsing fails.
Uses GPT-4 for:
- Co-reference resolution ("it" → "the 50 yards from msg 2")
- Ambiguity resolution ("85" → 1.0085 or 1.2585 based on pair)
- Intent understanding across fragmented messages
- Confidence calibration
"""

import json
from typing import Optional, List, Dict, Any
from datetime import datetime

import openai
from pydantic import BaseModel

from src.config import get_config
from src.orders.models import (
    TradingIntent,
    CurrencyPair,
    OrderSide,
    FXTradeEntities,
    ChatMessage,
)


class LLMParseResult(BaseModel):
    """Result from LLM parsing."""

    intent: TradingIntent
    intent_confidence: float
    entities: FXTradeEntities
    reasoning: str  # Why LLM made this decision
    ambiguities_resolved: List[str]  # What ambiguities were resolved
    needs_clarification: Optional[str] = None


class ConversationIntelligence:
    """
    LLM-powered Tier 2 NLP for complex conversations.

    Activates when:
    - Rule-based confidence < 0.80
    - Multi-message context needed
    - Ambiguous entities detected
    """

    def __init__(self):
        self.config = get_config().openai
        openai.api_key = self.config.api_key
        self.model = self.config.model
        self.max_tokens = self.config.max_tokens
        self.temperature = self.config.temperature

    def _build_system_prompt(self) -> str:
        """System prompt for FX trading expert."""
        return """You are an expert FX spot trader analyzing sales trader conversations.

Your task: Extract trading intent and entities from fragmented, multi-message conversations.

Currency Pairs (with jargon):
- cable/sterling = GBP/USD
- fiber/fibre = EUR/USD
- aussie = AUD/USD
- kiwi = NZD/USD
- loonie/funds = USD/CAD
- swissy = USD/CHF
- gopher/dollar yen = USD/JPY
- chunnel = EUR/GBP
- guppy = GBP/JPY

Size multipliers:
- yard/yards/bio = 1,000,000,000 (billion)
- mio/mm/m/buck/bucks = 1,000,000 (million)
- k = 1,000 (thousand)

Direction signals:
- BUY: buy, lift (the offer), take, pay, yours, long
- SELL: sell, hit (the bid), give, mine, short, offer

Trading intents (IMPORTANT - choose carefully):
- RFQ: Request for quote (e.g., "what's cable?", "price in...", "where are you in...")
- EXECUTE_AT_PRICE: Execute at specific price (e.g., "done at 1.08", "I'll buy at 85")
- EXECUTE_MARKET: Execute at market (e.g., "lift the offer", "hit the bid", "yours", "mine")
- CANCEL: Nothing done, pass, no thanks
- AMEND: Change size/price (e.g., "make that 100 instead")
- QUERY: General question NOT about quotes (e.g., "what time is it?", "how's the market?")
- GREETING: Social/greeting (e.g., "hi", "morning", "thanks")
- UNCLEAR: Insufficient info

CRITICAL: "What's [pair]?" or "Show me [pair]" is RFQ, NOT QUERY!

CRITICAL RULES:
1. Use conversation history to resolve co-references
2. Prices for EUR/USD and GBP/USD are ~1.XX, USD/JPY is ~150
3. "at 85" probably means 1.0085 for EUR/USD, 1.2585 for GBP/USD, or 150.85 for USD/JPY
4. "it" refers to the most recently mentioned pair/amount
5. Portfolio managers often build orders across 3-5 messages
6. When in doubt, mark as UNCLEAR with clarification needed

Return JSON ONLY with this exact structure:
{
  "intent": "INTENT_NAME",
  "intent_confidence": 0.0-1.0,
  "currency_pair": "XXXYYY" or null,
  "amount": number or null,
  "side": "BUY" or "SELL" or null,
  "price": number or null,
  "bid_price": number or null,
  "ask_price": number or null,
  "reasoning": "Why you made this decision",
  "ambiguities_resolved": ["list of what you resolved"],
  "needs_clarification": "What to ask user" or null
}"""

    def _build_conversation_context(self, messages: List[ChatMessage]) -> str:
        """Format conversation history for LLM."""
        context_lines = []
        for i, msg in enumerate(messages, 1):
            context_lines.append(
                f"[{i}] {msg.sender}: {msg.content}"
            )
        return "\n".join(context_lines)

    async def analyze_conversation(
        self,
        current_message: str,
        conversation_history: List[ChatMessage],
        current_entities: Optional[FXTradeEntities] = None,
    ) -> LLMParseResult:
        """
        Use LLM to analyze complex conversation.

        Args:
            current_message: Latest message to parse
            conversation_history: Previous messages in conversation
            current_entities: Entities accumulated so far (from rules)

        Returns:
            LLMParseResult with enhanced understanding
        """
        # Build context
        context = self._build_conversation_context(conversation_history)

        # Build current state
        state_summary = "No accumulated entities yet."
        if current_entities:
            state_summary = f"""Accumulated entities so far:
- Pair: {current_entities.currency_pair.value if current_entities.currency_pair else 'Unknown'}
- Amount: {current_entities.amount if current_entities.amount else 'Unknown'}
- Side: {current_entities.side.value if current_entities.side else 'Unknown'}
- Price: {current_entities.price if current_entities.price else 'Unknown'}
- Bid: {current_entities.bid_price if current_entities.bid_price else 'Unknown'}
- Ask: {current_entities.ask_price if current_entities.ask_price else 'Unknown'}"""

        user_prompt = f"""Conversation history:
{context}

Current accumulated state:
{state_summary}

New message to analyze: "{current_message}"

Parse this message in context of the conversation. Extract intent and entities.
Return JSON only."""

        try:
            response = openai.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": self._build_system_prompt()},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                response_format={"type": "json_object"},  # Force JSON
            )

            # Parse response
            content = response.choices[0].message.content
            result = json.loads(content)

            # Map to our models
            intent_str = result["intent"].upper()  # Normalize to uppercase
            try:
                intent = TradingIntent(intent_str.lower())  # Our enum uses lowercase values
            except ValueError:
                # Handle variations like "execute_at_price" → "execute"
                if "execute" in intent_str.lower():
                    intent = TradingIntent.EXECUTE_AT_PRICE
                elif "market" in intent_str.lower():
                    intent = TradingIntent.EXECUTE_MARKET
                else:
                    intent = TradingIntent.UNCLEAR

            # Build entities
            entities = FXTradeEntities()
            if result.get("currency_pair"):
                try:
                    entities.currency_pair = CurrencyPair(result["currency_pair"])
                except:
                    pass  # Invalid pair

            if result.get("amount"):
                entities.amount = float(result["amount"])

            if result.get("side"):
                entities.side = OrderSide(result["side"].upper())

            if result.get("price"):
                entities.price = float(result["price"])

            if result.get("bid_price"):
                entities.bid_price = float(result["bid_price"])

            if result.get("ask_price"):
                entities.ask_price = float(result["ask_price"])

            return LLMParseResult(
                intent=intent,
                intent_confidence=float(result.get("intent_confidence", 0.85)),
                entities=entities,
                reasoning=result.get("reasoning", ""),
                ambiguities_resolved=result.get("ambiguities_resolved", []),
                needs_clarification=result.get("needs_clarification"),
            )

        except Exception as e:
            # LLM failed - return unclear
            print(f"LLM parsing failed: {e}")
            return LLMParseResult(
                intent=TradingIntent.UNCLEAR,
                intent_confidence=0.0,
                entities=FXTradeEntities(),
                reasoning=f"LLM error: {str(e)}",
                ambiguities_resolved=[],
                needs_clarification="Could not parse message. Please rephrase.",
            )

    async def resolve_price_ambiguity(
        self,
        price_fragment: str,
        pair: CurrencyPair,
        conversation_history: List[ChatMessage],
    ) -> Optional[float]:
        """
        Resolve ambiguous price like "at 85" to full price.

        Args:
            price_fragment: Ambiguous price string
            pair: Currency pair context
            conversation_history: Conversation for additional context

        Returns:
            Resolved full price or None
        """
        prompt = f"""Given:
- Currency pair: {pair.value}
- Price fragment: "{price_fragment}"
- Conversation: {self._build_conversation_context(conversation_history)}

What is the full decimal price?

For EUR/USD: typically 1.05-1.15
For GBP/USD: typically 1.20-1.35
For USD/JPY: typically 140-160

Return JSON: {{"price": <number>, "reasoning": "<why>"}}"""

        try:
            response = openai.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an FX trader resolving price ambiguities.",
                    },
                    {"role": "user", "content": prompt},
                ],
                max_tokens=100,
                temperature=0.0,
                response_format={"type": "json_object"},
            )

            result = json.loads(response.choices[0].message.content)
            return float(result.get("price", 0))

        except Exception as e:
            print(f"Price resolution failed: {e}")
            return None


def create_conversation_intelligence() -> ConversationIntelligence:
    """Factory function to create LLM intelligence."""
    return ConversationIntelligence()
