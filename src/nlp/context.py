"""Conversation state management for trading dialogues."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from src.orders.models import (
    ChatMessage,
    ConversationPhase,
    CurrencyPair,
    FXTradeEntities,
    OrderSide,
    TradingIntent,
)


@dataclass
class ConversationState:
    """State for a single trading conversation."""

    conversation_id: str
    client_id: str
    client_name: str
    client_firm: Optional[str] = None

    # Current phase
    phase: ConversationPhase = ConversationPhase.IDLE

    # Accumulated trade details (built over conversation)
    currency_pair: Optional[CurrencyPair] = None
    amount: Optional[float] = None
    side: Optional[OrderSide] = None

    # Quote details (if quote has been provided)
    bid_price: Optional[float] = None
    ask_price: Optional[float] = None
    quote_timestamp: Optional[datetime] = None
    quote_valid_seconds: int = 30  # Quote validity window
    quote_id: Optional[str] = None
    quote_version: int = 0

    # Execution details
    executed_price: Optional[float] = None
    executed_at: Optional[datetime] = None

    # Message history
    messages: list[ChatMessage] = field(default_factory=list)

    # Staged order reference
    staged_order_id: Optional[str] = None

    # Timestamps
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    last_message_at: Optional[datetime] = None

    def update_from_entities(self, entities: FXTradeEntities) -> None:
        """Update state with newly extracted entities.

        Only updates if new value is present and has higher confidence.
        """
        if entities.currency_pair:
            self.currency_pair = entities.currency_pair

        if entities.amount:
            self.amount = entities.amount

        if entities.side:
            self.side = entities.side

        if entities.bid_price:
            self.bid_price = entities.bid_price
            self.quote_timestamp = datetime.now()
            self.quote_version += 1

        if entities.ask_price:
            self.ask_price = entities.ask_price
            self.quote_timestamp = datetime.now()
            self.quote_version += 1

        self.updated_at = datetime.now()

    def set_quote(self, bid: float, ask: float) -> None:
        """Set the current quote prices."""
        self.bid_price = bid
        self.ask_price = ask
        self.quote_timestamp = datetime.now()
        self.quote_version += 1
        self.updated_at = datetime.now()

    def is_quote_valid(self) -> bool:
        """Check if the current quote is still valid."""
        if self.quote_timestamp is None:
            return False

        age = datetime.now() - self.quote_timestamp
        return age.total_seconds() < self.quote_valid_seconds

    def get_quote_age_seconds(self) -> Optional[float]:
        """Get the age of the current quote in seconds."""
        if self.quote_timestamp is None:
            return None
        return (datetime.now() - self.quote_timestamp).total_seconds()

    def transition_to(self, new_phase: ConversationPhase) -> None:
        """Transition to a new conversation phase."""
        self.phase = new_phase
        self.updated_at = datetime.now()

    def add_message(self, message: ChatMessage) -> None:
        """Add a message to the conversation history."""
        self.messages.append(message)
        self.last_message_at = message.timestamp
        self.updated_at = datetime.now()

    def is_ready_for_execution(self) -> bool:
        """Check if we have all required fields for execution."""
        return all([
            self.currency_pair is not None,
            self.amount is not None,
            self.side is not None,
        ])

    @property
    def missing_for_execution(self) -> list[str]:
        """List fields needed for execution but missing."""
        missing = []
        if self.currency_pair is None:
            missing.append("currency_pair")
        if self.amount is None:
            missing.append("amount")
        if self.side is None:
            missing.append("side")
        return missing

    def get_entities_snapshot(self) -> FXTradeEntities:
        """Get current accumulated entities as FXTradeEntities."""
        return FXTradeEntities(
            currency_pair=self.currency_pair,
            amount=self.amount,
            side=self.side,
            bid_price=self.bid_price,
            ask_price=self.ask_price,
            # Set moderate confidence for accumulated context
            pair_confidence=0.8 if self.currency_pair else 0.0,
            amount_confidence=0.8 if self.amount else 0.0,
            side_confidence=0.8 if self.side else 0.0,
        )

    def reset_for_new_trade(self) -> None:
        """Reset trade-specific fields for a new trade in same conversation."""
        self.phase = ConversationPhase.IDLE
        self.side = None
        self.bid_price = None
        self.ask_price = None
        self.quote_timestamp = None
        self.executed_price = None
        self.executed_at = None
        self.staged_order_id = None
        # Keep currency_pair and amount as they might be reused
        self.updated_at = datetime.now()


class ConversationManager:
    """Manages conversation state across multiple clients."""

    def __init__(self, quote_validity_seconds: int = 30):
        """Initialize manager.

        Args:
            quote_validity_seconds: How long quotes remain valid
        """
        self._conversations: dict[str, ConversationState] = {}
        self._quote_validity = quote_validity_seconds

    def get_or_create(
        self,
        conversation_id: str,
        client_id: str,
        client_name: str,
        client_firm: Optional[str] = None,
    ) -> ConversationState:
        """Get existing or create new conversation state.

        Args:
            conversation_id: Unique conversation identifier
            client_id: Client identifier
            client_name: Client display name
            client_firm: Client firm name

        Returns:
            ConversationState for this conversation
        """
        if conversation_id not in self._conversations:
            self._conversations[conversation_id] = ConversationState(
                conversation_id=conversation_id,
                client_id=client_id,
                client_name=client_name,
                client_firm=client_firm,
                quote_valid_seconds=self._quote_validity,
            )
        return self._conversations[conversation_id]

    def get(self, conversation_id: str) -> Optional[ConversationState]:
        """Get conversation state by ID."""
        return self._conversations.get(conversation_id)

    def update_phase(
        self,
        conversation_id: str,
        new_phase: ConversationPhase,
    ) -> None:
        """Transition conversation to new phase."""
        if conversation_id in self._conversations:
            self._conversations[conversation_id].transition_to(new_phase)

    def process_intent(
        self,
        conversation_id: str,
        intent: TradingIntent,
        entities: FXTradeEntities,
    ) -> ConversationPhase:
        """Process intent and update conversation phase.

        Args:
            conversation_id: Conversation to update
            intent: Classified intent
            entities: Extracted entities

        Returns:
            New conversation phase
        """
        state = self._conversations.get(conversation_id)
        if not state:
            return ConversationPhase.IDLE

        # Update entities
        state.update_from_entities(entities)

        # Determine phase transition based on intent
        new_phase = self._determine_phase_transition(state, intent)
        state.transition_to(new_phase)

        return new_phase

    def _determine_phase_transition(
        self,
        state: ConversationState,
        intent: TradingIntent,
    ) -> ConversationPhase:
        """Determine the appropriate phase transition.

        State machine for conversation flow:
        - IDLE + RFQ -> RFQ_RECEIVED
        - RFQ_RECEIVED + (bot sends quote) -> QUOTE_SENT
        - QUOTE_SENT + EXECUTE -> EXECUTING
        - QUOTE_SENT + CANCEL -> CANCELLED
        - EXECUTING + (execution done) -> COMPLETED
        """
        current = state.phase

        if intent == TradingIntent.RFQ:
            return ConversationPhase.RFQ_RECEIVED

        elif intent == TradingIntent.CANCEL:
            return ConversationPhase.CANCELLED

        elif intent in (TradingIntent.EXECUTE_AT_PRICE, TradingIntent.EXECUTE_MARKET):
            if current in (ConversationPhase.QUOTE_SENT, ConversationPhase.AWAITING_DECISION):
                return ConversationPhase.EXECUTING
            elif current == ConversationPhase.RFQ_RECEIVED:
                # Direct execution without explicit quote
                return ConversationPhase.EXECUTING
            else:
                # Execution request without prior RFQ - might be returning client
                return ConversationPhase.EXECUTING

        elif intent == TradingIntent.AMEND:
            # Stay in current phase but with updated parameters
            return current

        elif intent == TradingIntent.CONFIRM:
            if current == ConversationPhase.EXECUTING:
                return ConversationPhase.COMPLETED
            return current

        elif intent in (TradingIntent.GREETING, TradingIntent.QUERY):
            # Social messages don't change phase
            return current

        return current

    def get_active_conversations(self) -> list[ConversationState]:
        """Get all conversations with recent activity."""
        cutoff = datetime.now() - timedelta(hours=1)
        return [
            c for c in self._conversations.values()
            if c.last_message_at and c.last_message_at > cutoff
        ]

    def get_conversations_by_phase(
        self,
        phase: ConversationPhase,
    ) -> list[ConversationState]:
        """Get all conversations in a specific phase."""
        return [
            c for c in self._conversations.values()
            if c.phase == phase
        ]

    def cleanup_stale(self, max_age_hours: int = 24) -> int:
        """Remove stale conversations.

        Args:
            max_age_hours: Remove conversations older than this

        Returns:
            Number of conversations removed
        """
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        stale_ids = [
            cid for cid, state in self._conversations.items()
            if state.updated_at < cutoff
        ]

        for cid in stale_ids:
            del self._conversations[cid]

        return len(stale_ids)

    def get_previous_intent(
        self,
        conversation_id: str,
    ) -> Optional[TradingIntent]:
        """Get the intent of the previous client message.

        Useful for context-aware intent classification.
        """
        state = self._conversations.get(conversation_id)
        if not state or len(state.messages) < 1:
            return None

        # Find the most recent client message with a parsed result
        for msg in reversed(state.messages):
            if msg.is_from_client and msg.parse_result:
                return msg.parse_result.intent.intent

        return None


def create_conversation_manager(
    quote_validity_seconds: int = 30,
) -> ConversationManager:
    """Factory function to create a ConversationManager."""
    return ConversationManager(quote_validity_seconds)
