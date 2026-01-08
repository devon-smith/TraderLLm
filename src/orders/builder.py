"""Order builder - constructs orders from NLP parse results."""

from typing import Optional
from uuid import uuid4

from src.nlp.context import ConversationState
from src.orders.models import (
    FXSpotOrder,
    FXTradeEntities,
    OrderStatus,
    ParseResult,
    StagedOrder,
)


class OrderBuilder:
    """Builds staged orders from NLP parsing output."""

    def build_from_parse_result(
        self,
        result: ParseResult,
        conversation_id: str,
        client_name: str,
        client_firm: Optional[str] = None,
    ) -> Optional[StagedOrder]:
        """Build a staged order from a parse result.

        Args:
            result: NLP parse result
            conversation_id: Conversation identifier
            client_name: Client name
            client_firm: Client firm name

        Returns:
            StagedOrder if order can be built, None otherwise
        """
        if result.staged_order is None:
            return None

        return StagedOrder(
            order_id=str(uuid4()),
            conversation_id=conversation_id,
            client_name=client_name,
            client_firm=client_firm,
            order=result.staged_order,
            confidence_score=result.overall_confidence,
            authority_level=result.authority_level,
            raw_message=result.raw_message,
            status=OrderStatus.STAGED,
        )

    def build_from_entities(
        self,
        entities: FXTradeEntities,
        state: ConversationState,
        raw_message: str,
        confidence: float,
        authority_level: int,
    ) -> Optional[StagedOrder]:
        """Build a staged order from entities and conversation state.

        Merges entity data with conversation state, with entities taking priority.

        Args:
            entities: Extracted entities
            state: Conversation state
            raw_message: Original message text
            confidence: Overall confidence score
            authority_level: Authority level (1, 2, or 3)

        Returns:
            StagedOrder if sufficient data, None otherwise
        """
        # Merge entities with state
        pair = entities.currency_pair or state.currency_pair
        amount = entities.amount or state.amount
        side = entities.side or state.side
        price = entities.price

        # Validate minimum required fields
        if not all([pair, amount, side]):
            return None

        # Build the spot order
        order = FXSpotOrder(
            currency_pair=pair,
            side=side,
            amount=amount,
            price=price,
        )

        # Build staged order
        return StagedOrder(
            order_id=str(uuid4()),
            conversation_id=state.conversation_id,
            client_name=state.client_name,
            client_firm=state.client_firm,
            order=order,
            confidence_score=confidence,
            authority_level=authority_level,
            raw_message=raw_message,
            status=OrderStatus.STAGED,
        )


def create_order_builder() -> OrderBuilder:
    """Factory function to create an OrderBuilder."""
    return OrderBuilder()
