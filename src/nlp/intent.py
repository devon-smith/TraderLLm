"""Rule-based intent classification for FX trading messages."""

from typing import Optional

from src.nlp.fx_lexicon import FXLexicon
from src.orders.models import IntentResult, TradingIntent, ConversationPhase


class IntentClassifier:
    """Classifies trading message intent using rule-based patterns."""

    def __init__(self, lexicon: Optional[FXLexicon] = None):
        """Initialize classifier with lexicon.

        Args:
            lexicon: FX lexicon with patterns. Creates default if None.
        """
        self.lexicon = lexicon or FXLexicon()

        # Greeting patterns (lowest priority, check last)
        self._greeting_words = {
            "hi", "hello", "hey", "good morning", "good afternoon",
            "good evening", "thanks", "thank you", "cheers", "bye",
            "goodbye", "later", "talk soon",
        }

        # Query patterns
        self._query_words = {
            "what", "where", "how", "why", "when", "which",
            "spread", "liquidity", "volume", "news",
        }

    def classify(self, text: str) -> IntentResult:
        """Classify intent of a trading message.

        Uses rule-based pattern matching with priority ordering:
        1. Cancel (explicit rejection)
        2. Execute at price (trade confirmation)
        3. Market order (lift/hit)
        4. Amend (modification)
        5. RFQ (request for quote)
        6. Confirm (confirmation)
        7. Query (question)
        8. Greeting (social)
        9. Unclear (fallback)

        Args:
            text: Message text to classify

        Returns:
            IntentResult with intent, confidence, and matched patterns
        """
        text_normalized = text.lower().strip()

        # Track all matches for alternatives
        matches: list[tuple[TradingIntent, float, list[str]]] = []

        # Check each intent type
        cancel_patterns = self.lexicon.matches_cancel(text_normalized)
        if cancel_patterns:
            confidence = self._calculate_confidence(cancel_patterns, text_normalized)
            matches.append((TradingIntent.CANCEL, confidence, cancel_patterns))

        execute_patterns = self.lexicon.matches_execute(text_normalized)
        if execute_patterns:
            confidence = self._calculate_confidence(execute_patterns, text_normalized)
            matches.append((TradingIntent.EXECUTE_AT_PRICE, confidence, execute_patterns))

        market_patterns = self.lexicon.matches_market(text_normalized)
        if market_patterns:
            confidence = self._calculate_confidence(market_patterns, text_normalized)
            matches.append((TradingIntent.EXECUTE_MARKET, confidence, market_patterns))

        amend_patterns = self.lexicon.matches_amend(text_normalized)
        if amend_patterns:
            confidence = self._calculate_confidence(amend_patterns, text_normalized)
            matches.append((TradingIntent.AMEND, confidence, amend_patterns))

        rfq_patterns = self.lexicon.matches_rfq(text_normalized)
        if rfq_patterns:
            confidence = self._calculate_confidence(rfq_patterns, text_normalized)
            matches.append((TradingIntent.RFQ, confidence, rfq_patterns))

        # Check for confirmation patterns
        if self._is_confirmation(text_normalized):
            matches.append((TradingIntent.CONFIRM, 0.8, ["confirmation pattern"]))

        # Check for query patterns
        if self._is_query(text_normalized):
            matches.append((TradingIntent.QUERY, 0.7, ["query pattern"]))

        # Check for greeting patterns
        if self._is_greeting(text_normalized):
            matches.append((TradingIntent.GREETING, 0.9, ["greeting pattern"]))

        # Negative override: if cancel present alongside others, prefer CANCEL
        if matches:
            intents_present = {m[0] for m in matches}
            if TradingIntent.CANCEL in intents_present and len(intents_present) > 1:
                # Boost cancel to top priority in mixed-intent messages
                cancel_entry = max([m for m in matches if m[0] == TradingIntent.CANCEL], key=lambda x: x[1])
                best_intent, best_confidence, best_patterns = cancel_entry
                alternatives = [(m[0], m[1]) for m in matches if m is not cancel_entry][:3]
                return IntentResult(
                    intent=best_intent,
                    confidence=max(best_confidence, 0.9),
                    matched_patterns=best_patterns,
                    alternatives=alternatives,
                )

        # Sort by confidence and select best
        if matches:
            matches.sort(key=lambda x: x[1], reverse=True)
            best_intent, best_confidence, best_patterns = matches[0]

            # Build alternatives list (excluding best)
            alternatives = [(m[0], m[1]) for m in matches[1:4]]

            return IntentResult(
                intent=best_intent,
                confidence=best_confidence,
                matched_patterns=best_patterns,
                alternatives=alternatives,
            )

        # Fallback to unclear
        return IntentResult(
            intent=TradingIntent.UNCLEAR,
            confidence=0.3,
            matched_patterns=[],
            alternatives=[],
        )

    def _calculate_confidence(self, patterns: list[str], text: str) -> float:
        """Calculate confidence score based on pattern matches.

        Args:
            patterns: List of matched pattern strings
            text: Original message text

        Returns:
            Confidence score 0.0 - 1.0
        """
        # Base confidence from number of patterns matched
        base = 0.5 + (min(len(patterns), 3) * 0.15)

        # Boost for short, focused messages (less ambiguity)
        word_count = len(text.split())
        if word_count <= 5:
            base += 0.1
        elif word_count > 15:
            base -= 0.1

        # Cap at 0.95 for rule-based (never 100% confident)
        return min(base, 0.95)

    def _is_confirmation(self, text: str) -> bool:
        """Check if message is a confirmation of previous trade.

        Note: Single word "confirmed" is treated as execution acceptance,
        not post-trade confirmation. Only match multi-word confirmation phrases.
        """
        # Don't treat single-word "confirmed" as a confirmation intent
        # (it's an execution acceptance)
        if text.strip().lower() == "confirmed":
            return False

        confirmation_signals = [
            "confirming",
            "just to confirm",
            "to confirm",
            "confirmation",
            "recap",
            "recapping",
        ]
        return any(signal in text for signal in confirmation_signals)

    def _is_query(self, text: str) -> bool:
        """Check if message is a query/question."""
        text_lower = text.lower()

        # Don't classify as query if it matches RFQ patterns
        # (e.g., "Where are you in dollar yen?" is an RFQ, not a query)
        if self.lexicon.matches_rfq(text_lower):
            return False

        # Questions often start with query words or end with ?
        if "?" in text:
            return True

        words = text.split()
        if words and words[0] in self._query_words:
            return True

        return any(qw in text for qw in ["what's the", "where is", "how much"])

    def _is_greeting(self, text: str) -> bool:
        """Check if message is a greeting/social message."""
        # Only if the whole message is a greeting (not part of trade request)
        text_lower = text.lower()

        # Don't classify as greeting if it matches cancel/execute/etc patterns
        if self.lexicon.matches_cancel(text_lower):
            return False
        if self.lexicon.matches_execute(text_lower):
            return False
        if self.lexicon.matches_market(text_lower):
            return False

        words = set(text_lower.split())
        greeting_overlap = words & self._greeting_words

        # High overlap with greeting words and short message
        if greeting_overlap and len(words) <= 4:
            return True

        return False

    def classify_with_context(
        self,
        text: str,
        previous_intent: Optional[TradingIntent] = None,
        phase: Optional[ConversationPhase] = None,
    ) -> IntentResult:
        """Classify intent with conversation context.

        Context helps resolve ambiguous messages like "done" or "yes".

        Args:
            text: Message text
            previous_intent: Intent of previous message in conversation

        Returns:
            IntentResult with context-aware classification
        """
        result = self.classify(text)

        # Context-based adjustments
        if result.intent == TradingIntent.UNCLEAR:
            # "yes" or "ok" after a quote likely means execute
            affirmative = text.lower().strip() in {"yes", "ok", "okay", "yep", "sure", "go ahead"}
            if affirmative and (previous_intent == TradingIntent.RFQ or phase == ConversationPhase.QUOTE_SENT):
                return IntentResult(
                    intent=TradingIntent.EXECUTE_MARKET,
                    confidence=0.7,
                    matched_patterns=["affirmative after quote"],
                    alternatives=[(TradingIntent.UNCLEAR, 0.3)],
                )

        # "done" without explicit price after quote = market execution
        if result.intent == TradingIntent.EXECUTE_AT_PRICE:
            if "done" in text.lower() and "@" not in text and "at" not in text.lower():
                if previous_intent == TradingIntent.RFQ or phase == ConversationPhase.QUOTE_SENT:
                    return IntentResult(
                        intent=TradingIntent.EXECUTE_MARKET,
                        confidence=result.confidence,
                        matched_patterns=result.matched_patterns,
                        alternatives=result.alternatives,
                    )

        # If market execution detected but there is no quote context (pre-quote phase), be conservative
        if result.intent == TradingIntent.EXECUTE_MARKET and phase not in (ConversationPhase.QUOTE_SENT, ConversationPhase.AWAITING_DECISION):
            # Special case: single-token acceptances like 'yours'/'mine' pre-quote -> unclear
            t = text.lower().strip()
            if t in {"yours", "mine", "ok", "okay", "yes", "yep", "sure"}:
                return IntentResult(
                    intent=TradingIntent.UNCLEAR,
                    confidence=0.5,
                    matched_patterns=["acceptance without quote context"],
                    alternatives=[(result.intent, max(0.0, result.confidence - 0.2))],
                )
            # Otherwise demote confidence slightly to avoid false positives
            return IntentResult(
                intent=result.intent,
                confidence=max(0.0, result.confidence - 0.2),
                matched_patterns=result.matched_patterns,
                alternatives=result.alternatives,
            )

        return result


def create_classifier() -> IntentClassifier:
    """Factory function to create a configured IntentClassifier."""
    return IntentClassifier(FXLexicon())
