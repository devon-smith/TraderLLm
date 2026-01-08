"""Confidence scoring for NLP parsing results."""

from dataclasses import dataclass
from typing import Literal, Optional

from src.orders.models import (
    ConversationPhase,
    FXTradeEntities,
    IntentResult,
    TradingIntent,
)
from src.nlp.context import ConversationState


@dataclass
class ConfidenceScore:
    """Comprehensive confidence score for a parse result."""

    # Component scores (0.0 - 1.0)
    intent_confidence: float
    entity_confidence: float
    context_confidence: float

    # Overall score
    overall: float

    # Risk factors
    size_risk: float  # Higher for larger trades
    quote_staleness: float  # Higher if quote is old

    # Decision
    authority_level: Literal[1, 2, 3]
    recommended_action: Literal["stage", "clarify", "ignore", "wait"]

    # If clarification needed
    clarification_reason: Optional[str] = None


class ConfidenceScorer:
    """Calculates confidence scores and authority recommendations."""

    # Authority thresholds
    LEVEL_2_THRESHOLD = 0.70  # Stage for confirmation
    LEVEL_3_THRESHOLD = 0.95  # Autonomous execution

    # Size risk thresholds (in base currency units)
    SIZE_LOW = 10_000_000       # 10M
    SIZE_MEDIUM = 100_000_000   # 100M
    SIZE_HIGH = 500_000_000     # 500M

    # Maximum size for Level 3 autonomous execution
    LEVEL_3_MAX_SIZE = 10_000_000  # 10M

    def __init__(
        self,
        level_2_threshold: float = 0.70,
        level_3_threshold: float = 0.95,
        level_3_max_size: float = 10_000_000,
    ):
        """Initialize scorer with configurable thresholds.

        Args:
            level_2_threshold: Minimum confidence for Level 2 (stage)
            level_3_threshold: Minimum confidence for Level 3 (auto)
            level_3_max_size: Maximum size for Level 3 execution
        """
        self.level_2_threshold = level_2_threshold
        self.level_3_threshold = level_3_threshold
        self.level_3_max_size = level_3_max_size

    def calculate(
        self,
        intent: IntentResult,
        entities: FXTradeEntities,
        state: Optional[ConversationState] = None,
    ) -> ConfidenceScore:
        """Calculate comprehensive confidence score.

        Args:
            intent: Intent classification result
            entities: Extracted entities
            state: Conversation state for context

        Returns:
            ConfidenceScore with all components and recommendation
        """
        # Calculate component scores
        intent_conf = intent.confidence
        entity_conf = self._calculate_entity_confidence(entities)
        context_conf = self._calculate_context_confidence(intent, entities, state)

        # Calculate risk factors
        size_risk = self._calculate_size_risk(entities.amount)
        quote_staleness = self._calculate_quote_staleness(state)

        # Weighted overall score
        # Intent: 35%, Entity: 45%, Context: 20%
        overall = (
            intent_conf * 0.35 +
            entity_conf * 0.45 +
            context_conf * 0.20
        )

        # Apply risk adjustments
        risk_multiplier = 1.0 - (size_risk * 0.15) - (quote_staleness * 0.10)
        adjusted = overall * risk_multiplier

        # Determine authority level and action
        authority, action, clarification = self._determine_authority(
            adjusted,
            intent,
            entities,
            state,
        )

        return ConfidenceScore(
            intent_confidence=intent_conf,
            entity_confidence=entity_conf,
            context_confidence=context_conf,
            overall=adjusted,
            size_risk=size_risk,
            quote_staleness=quote_staleness,
            authority_level=authority,
            recommended_action=action,
            clarification_reason=clarification,
        )

    def _calculate_entity_confidence(self, entities: FXTradeEntities) -> float:
        """Calculate confidence from entity extraction quality."""
        scores = []

        if entities.pair_confidence > 0:
            scores.append(entities.pair_confidence)

        if entities.amount_confidence > 0:
            scores.append(entities.amount_confidence)

        if entities.side_confidence > 0:
            scores.append(entities.side_confidence)

        if entities.price_confidence > 0:
            scores.append(entities.price_confidence)

        if not scores:
            return 0.3  # Baseline for no entities

        # Average of available scores
        avg = sum(scores) / len(scores)

        # Bonus for completeness (having all key fields)
        completeness = len(scores) / 4  # 4 main entity types
        bonus = completeness * 0.1

        return min(avg + bonus, 1.0)

    def _calculate_context_confidence(
        self,
        intent: IntentResult,
        entities: FXTradeEntities,
        state: Optional[ConversationState],
    ) -> float:
        """Calculate confidence based on conversation context.

        Higher if the request fits naturally in the conversation flow.
        """
        if state is None:
            return 0.5  # Neutral if no context

        confidence = 0.7  # Base context confidence

        # Check phase-intent coherence
        phase = state.phase
        intent_type = intent.intent

        # RFQ makes sense in IDLE
        if intent_type == TradingIntent.RFQ:
            if phase in (ConversationPhase.IDLE, ConversationPhase.CANCELLED):
                confidence += 0.2
            elif phase == ConversationPhase.QUOTE_SENT:
                confidence -= 0.1  # Unusual but not impossible

        # Execution makes sense after quote
        elif intent_type in (TradingIntent.EXECUTE_AT_PRICE, TradingIntent.EXECUTE_MARKET):
            if phase == ConversationPhase.QUOTE_SENT:
                confidence += 0.2
                # Extra boost if quote is fresh
                if state.is_quote_valid():
                    confidence += 0.1
            elif phase == ConversationPhase.IDLE:
                confidence -= 0.1  # Direct execution without RFQ

        # Cancel makes sense after quote
        elif intent_type == TradingIntent.CANCEL:
            if phase in (ConversationPhase.QUOTE_SENT, ConversationPhase.RFQ_RECEIVED):
                confidence += 0.1

        # Check entity consistency with state
        if state.currency_pair and entities.currency_pair:
            if state.currency_pair != entities.currency_pair:
                # Switching pairs mid-conversation is suspicious
                confidence -= 0.2

        return max(0.0, min(confidence, 1.0))

    def _calculate_size_risk(self, amount: Optional[float]) -> float:
        """Calculate risk factor based on trade size.

        Returns 0.0 (low risk) to 1.0 (high risk).
        """
        if amount is None:
            return 0.3  # Medium risk for unknown size

        if amount < self.SIZE_LOW:
            return 0.1
        elif amount < self.SIZE_MEDIUM:
            return 0.4
        elif amount < self.SIZE_HIGH:
            return 0.7
        else:
            return 1.0

    def _calculate_quote_staleness(
        self,
        state: Optional[ConversationState],
    ) -> float:
        """Calculate risk from quote age.

        Returns 0.0 (fresh) to 1.0 (very stale).
        """
        if state is None:
            return 0.5

        age = state.get_quote_age_seconds()
        if age is None:
            return 0.3  # No quote yet

        if age < 10:
            return 0.0  # Very fresh
        elif age < 30:
            return 0.2
        elif age < 60:
            return 0.5
        elif age < 120:
            return 0.7
        else:
            return 1.0  # Very stale

    def _determine_authority(
        self,
        confidence: float,
        intent: IntentResult,
        entities: FXTradeEntities,
        state: Optional[ConversationState],
    ) -> tuple[Literal[1, 2, 3], Literal["stage", "clarify", "ignore", "wait"], Optional[str]]:
        """Determine authority level and recommended action.

        Returns:
            Tuple of (authority_level, action, clarification_reason)
        """
        # Non-execution intents don't need staging
        if intent.intent not in (
            TradingIntent.EXECUTE_AT_PRICE,
            TradingIntent.EXECUTE_MARKET,
        ):
            if intent.intent == TradingIntent.RFQ:
                return 1, "wait", None  # Wait for trade desk to quote
            elif intent.intent == TradingIntent.CANCEL:
                return 1, "ignore", None  # Acknowledge but no action
            elif intent.intent == TradingIntent.QUERY:
                return 1, "wait", None  # Need human response
            else:
                return 1, "ignore", None

        # If market execute but no fresh quote context, require clarification
        if intent.intent == TradingIntent.EXECUTE_MARKET:
            if state is None or not state.is_quote_valid():
                return 1, "clarify", "No fresh quote context for market execution"

        # Check entity completeness for execution
        if not entities.is_complete_for_execution:
            missing = entities.missing_fields
            return 1, "clarify", f"Missing: {', '.join(missing)}"

        # Check for dangerous situations
        if entities.side is None:
            return 1, "clarify", "Trade direction (buy/sell) not clear"

        # Size check for Level 3
        if entities.amount and entities.amount > self.level_3_max_size:
            # Large trades require confirmation regardless of confidence
            if confidence >= self.level_2_threshold:
                return 2, "stage", None
            else:
                return 1, "clarify", "Large trade with low confidence"

        # Confidence-based authority
        if confidence >= self.level_3_threshold:
            return 3, "stage", None  # Auto-execute eligible

        if confidence >= self.level_2_threshold:
            return 2, "stage", None  # Stage for confirmation

        # Below threshold
        if intent.confidence < 0.5:
            return 1, "clarify", "Intent unclear"
        else:
            return 1, "clarify", f"Low overall confidence: {confidence:.0%}"


def create_confidence_scorer(
    level_2_threshold: float = 0.70,
    level_3_threshold: float = 0.95,
) -> ConfidenceScorer:
    """Factory function to create a ConfidenceScorer."""
    return ConfidenceScorer(
        level_2_threshold=level_2_threshold,
        level_3_threshold=level_3_threshold,
    )
