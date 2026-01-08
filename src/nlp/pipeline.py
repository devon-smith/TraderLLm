"""Main NLP pipeline orchestrating all components."""

import time
from typing import Optional

from src.nlp.confidence import ConfidenceScorer, create_confidence_scorer
from src.nlp.context import ConversationManager, ConversationState, create_conversation_manager
from src.nlp.entities import EntityExtractor, create_extractor
from src.nlp.fx_lexicon import FXLexicon
from src.nlp.intent import IntentClassifier, create_classifier
from src.orders.models import (
    ChatMessage,
    ConversationPhase,
    FXSpotOrder,
    FXTradeEntities,
    ParseResult,
    TradingIntent,
)


class NLPPipeline:
    """Main NLP pipeline for processing trading messages.

    Orchestrates:
    1. Text normalization
    2. Entity extraction
    3. Intent classification
    4. Conversation state update
    5. Confidence scoring
    6. Order staging decision
    """

    def __init__(
        self,
        lexicon: Optional[FXLexicon] = None,
        extractor: Optional[EntityExtractor] = None,
        classifier: Optional[IntentClassifier] = None,
        conversation_manager: Optional[ConversationManager] = None,
        confidence_scorer: Optional[ConfidenceScorer] = None,
    ):
        """Initialize pipeline with components.

        All components are optional - defaults will be created if not provided.
        """
        self.lexicon = lexicon or FXLexicon()
        self.extractor = extractor or create_extractor()
        self.classifier = classifier or create_classifier()
        self.conversations = conversation_manager or create_conversation_manager()
        self.scorer = confidence_scorer or create_confidence_scorer()

    def process_message(
        self,
        message: ChatMessage,
    ) -> ParseResult:
        """Process a single trading message.

        Args:
            message: Chat message to process

        Returns:
            ParseResult with complete parse output
        """
        start_time = time.perf_counter()

        # Get or create conversation state
        state = self.conversations.get_or_create(
            conversation_id=message.conversation_id,
            client_id=message.sender,
            client_name=message.sender,
            client_firm=message.sender_firm,
        )

        # Get context from conversation
        context_entities = state.get_entities_snapshot()
        previous_intent = self.conversations.get_previous_intent(message.conversation_id)

        # 1. Normalize text
        normalized = self._normalize_text(message.content)

        # 2. Extract entities (with context for co-reference)
        entities = self.extractor.extract_with_side_inference(normalized, context_entities)

        # 3. Classify intent (with context awareness)
        intent = self.classifier.classify_with_context(
            normalized,
            previous_intent,
            phase=state.phase,
        )

        # 4. Update conversation state
        state.update_from_entities(entities)
        new_phase = self.conversations.process_intent(
            message.conversation_id,
            intent.intent,
            entities,
        )

        # 5. Calculate confidence and determine action
        confidence = self.scorer.calculate(intent, entities, state)

        # 6. Build order if appropriate
        staged_order = None
        if confidence.recommended_action == "stage":
            staged_order = self._build_order(entities, state)

        # Calculate parse time
        parse_time_ms = (time.perf_counter() - start_time) * 1000

        # Build result
        result = ParseResult(
            raw_message=message.content,
            normalized_message=normalized,
            intent=intent,
            entities=entities,
            authority_level=confidence.authority_level,
            recommended_action=confidence.recommended_action,
            clarification_needed=confidence.clarification_reason,
            staged_order=staged_order,
            parse_time_ms=parse_time_ms,
        )

        # Store result in message and add to conversation
        message.parse_result = result
        state.add_message(message)

        return result

    def process_text(
        self,
        text: str,
        conversation_id: str,
        sender: str = "client",
        sender_firm: Optional[str] = None,
    ) -> ParseResult:
        """Convenience method to process raw text.

        Creates a ChatMessage internally.

        Args:
            text: Message text
            conversation_id: Conversation identifier
            sender: Sender name/ID
            sender_firm: Sender firm

        Returns:
            ParseResult
        """
        message = ChatMessage(
            conversation_id=conversation_id,
            sender=sender,
            sender_firm=sender_firm,
            content=text,
            is_from_client=True,
        )
        return self.process_message(message)

    def _normalize_text(self, text: str) -> str:
        """Normalize input text for processing.

        - Lowercase
        - Strip whitespace
        - Normalize common abbreviations
        """
        normalized = text.lower().strip()

        # Normalize common abbreviations
        replacements = {
            " u ": " you ",  # Only replace standalone "u"
            "pls": "please",
            "thx": "thanks",
            "asap": "as soon as possible",
            " yr ": " your ",
            " ur ": " your ",
        }

        for old, new in replacements.items():
            normalized = normalized.replace(old, new)

        return normalized

    def _build_order(
        self,
        entities: FXTradeEntities,
        state: ConversationState,
    ) -> Optional[FXSpotOrder]:
        """Build an FX order from entities and state.

        Returns None if insufficient information.
        """
        # Merge entities with state (entities take priority)
        pair = entities.currency_pair or state.currency_pair
        amount = entities.amount or state.amount
        side = entities.side or state.side
        price = entities.price

        # Validate we have minimum required fields
        if not all([pair, amount, side]):
            return None

        return FXSpotOrder(
            currency_pair=pair,
            side=side,
            amount=amount,
            price=price,
        )

    def get_conversation_state(
        self,
        conversation_id: str,
    ) -> Optional[ConversationState]:
        """Get the current state of a conversation."""
        return self.conversations.get(conversation_id)

    def set_quote(
        self,
        conversation_id: str,
        bid: float,
        ask: float,
    ) -> None:
        """Set quote prices for a conversation.

        Call this after sending a quote to the client.
        """
        state = self.conversations.get(conversation_id)
        if state:
            state.set_quote(bid, ask)
            state.transition_to(ConversationPhase.QUOTE_SENT)

    def reset_conversation(
        self,
        conversation_id: str,
    ) -> None:
        """Reset a conversation for a new trade."""
        state = self.conversations.get(conversation_id)
        if state:
            state.reset_for_new_trade()


def create_pipeline(
    quote_validity_seconds: int = 30,
    level_2_threshold: float = 0.70,
    level_3_threshold: float = 0.95,
) -> NLPPipeline:
    """Factory function to create a configured NLPPipeline.

    Args:
        quote_validity_seconds: How long quotes remain valid
        level_2_threshold: Confidence threshold for Level 2 staging
        level_3_threshold: Confidence threshold for Level 3 auto-execution

    Returns:
        Configured NLPPipeline
    """
    lexicon = FXLexicon()

    return NLPPipeline(
        lexicon=lexicon,
        extractor=EntityExtractor(lexicon),
        classifier=IntentClassifier(lexicon),
        conversation_manager=create_conversation_manager(quote_validity_seconds),
        confidence_scorer=create_confidence_scorer(level_2_threshold, level_3_threshold),
    )
