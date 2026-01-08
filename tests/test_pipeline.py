"""Tests for the NLP pipeline."""

import pytest

from src.nlp.pipeline import NLPPipeline, create_pipeline
from src.orders.models import CurrencyPair, OrderSide, TradingIntent, ConversationPhase


class TestNLPPipeline:
    """Test cases for NLPPipeline."""

    @pytest.fixture
    def pipeline(self):
        """Create pipeline instance."""
        return create_pipeline()

    # =========================================================================
    # Basic Message Processing
    # =========================================================================

    def test_process_rfq(self, pipeline):
        """Test processing an RFQ message."""
        result = pipeline.process_text(
            text="Can I get a price in 50 yards cable?",
            conversation_id="test_conv_1",
            sender="ClientA",
        )

        assert result.intent.intent == TradingIntent.RFQ
        assert result.entities.currency_pair == CurrencyPair.GBPUSD
        assert result.entities.amount == 50_000_000_000
        assert result.recommended_action == "wait"  # Wait for quote
        assert result.parse_time_ms > 0

    def test_process_execution(self, pipeline):
        """Test processing an execution message."""
        result = pipeline.process_text(
            text="I'll buy 25 mio fiber at 1.0850",
            conversation_id="test_conv_2",
            sender="ClientB",
        )

        assert result.intent.intent == TradingIntent.EXECUTE_AT_PRICE
        assert result.entities.currency_pair == CurrencyPair.EURUSD
        assert result.entities.amount == 25_000_000
        assert result.entities.side == OrderSide.BUY
        assert result.staged_order is not None

    def test_process_cancel(self, pipeline):
        """Test processing a cancel message."""
        result = pipeline.process_text(
            text="Nothing done, thanks",
            conversation_id="test_conv_3",
            sender="ClientC",
        )

        assert result.intent.intent == TradingIntent.CANCEL
        assert result.recommended_action == "ignore"

    # =========================================================================
    # Conversation State Tracking
    # =========================================================================

    def test_conversation_state_tracking(self, pipeline):
        """Test that conversation state is tracked across messages."""
        conv_id = "state_test"

        # First message - RFQ
        result1 = pipeline.process_text(
            text="Price in 50 yards cable",
            conversation_id=conv_id,
            sender="ClientD",
        )
        assert result1.intent.intent == TradingIntent.RFQ

        # Check state
        state = pipeline.get_conversation_state(conv_id)
        assert state is not None
        assert state.currency_pair == CurrencyPair.GBPUSD
        assert state.amount == 50_000_000_000
        assert state.phase == ConversationPhase.RFQ_RECEIVED

        # Set quote
        pipeline.set_quote(conv_id, 85, 90)

        state = pipeline.get_conversation_state(conv_id)
        assert state.bid_price == 85
        assert state.ask_price == 90
        assert state.phase == ConversationPhase.QUOTE_SENT

        # Second message - execution
        result2 = pipeline.process_text(
            text="Done at 90",
            conversation_id=conv_id,
            sender="ClientD",
        )

        # Should have inherited pair and amount from context
        assert result2.entities.currency_pair == CurrencyPair.GBPUSD
        # Side should be inferred from price matching ask
        assert result2.entities.side == OrderSide.BUY

    def test_entity_accumulation(self, pipeline):
        """Test that entities accumulate across messages."""
        conv_id = "accumulation_test"

        # First message - just pair and size
        pipeline.process_text(
            text="50 yards cable",
            conversation_id=conv_id,
            sender="ClientE",
        )

        # Second message - just price and direction
        result = pipeline.process_text(
            text="I'll buy at 85",
            conversation_id=conv_id,
            sender="ClientE",
        )

        # Should have accumulated pair and amount from first message
        state = pipeline.get_conversation_state(conv_id)
        assert state.currency_pair == CurrencyPair.GBPUSD
        assert state.amount == 50_000_000_000
        assert state.side == OrderSide.BUY

    # =========================================================================
    # Order Staging
    # =========================================================================

    def test_order_staged_for_complete_execution(self, pipeline):
        """Test that complete execution request creates staged order."""
        result = pipeline.process_text(
            text="I'll buy 25 mio EUR/USD at 1.0850",
            conversation_id="stage_test",
            sender="ClientF",
        )

        assert result.recommended_action == "stage"
        assert result.staged_order is not None
        assert result.staged_order.currency_pair == CurrencyPair.EURUSD
        assert result.staged_order.side == OrderSide.BUY
        assert result.staged_order.amount == 25_000_000

    def test_clarification_for_incomplete(self, pipeline):
        """Test that incomplete request triggers clarification."""
        result = pipeline.process_text(
            text="I'll buy at 1.0850",  # Missing pair and amount
            conversation_id="clarify_test",
            sender="ClientG",
        )

        assert result.recommended_action == "clarify"
        assert result.clarification_needed is not None
        assert result.staged_order is None

    # =========================================================================
    # Authority Levels
    # =========================================================================

    def test_authority_level_for_high_confidence(self, pipeline):
        """Test authority level 2 for high confidence parse."""
        result = pipeline.process_text(
            text="I'll buy 10 mio EUR/USD at 1.0850",
            conversation_id="auth_test",
            sender="ClientH",
        )

        # With all fields present and clear, should be Level 2
        assert result.authority_level >= 2

    def test_authority_level_for_low_confidence(self, pipeline):
        """Test authority level 1 for low confidence parse."""
        result = pipeline.process_text(
            text="maybe 10?",
            conversation_id="low_conf_test",
            sender="ClientI",
        )

        assert result.authority_level == 1

    # =========================================================================
    # Reset Conversation
    # =========================================================================

    def test_reset_conversation(self, pipeline):
        """Test resetting a conversation."""
        conv_id = "reset_test"

        # Build up some state
        pipeline.process_text(
            text="50 yards cable",
            conversation_id=conv_id,
            sender="ClientJ",
        )
        pipeline.set_quote(conv_id, 85, 90)

        state = pipeline.get_conversation_state(conv_id)
        assert state.currency_pair is not None
        assert state.bid_price is not None

        # Reset
        pipeline.reset_conversation(conv_id)

        state = pipeline.get_conversation_state(conv_id)
        assert state.phase == ConversationPhase.IDLE
        assert state.bid_price is None
        assert state.ask_price is None


class TestPipelineEdgeCases:
    """Test edge cases and error handling."""

    @pytest.fixture
    def pipeline(self):
        return create_pipeline()

    def test_empty_message(self, pipeline):
        """Test handling of empty message."""
        result = pipeline.process_text(
            text="",
            conversation_id="empty_test",
            sender="Client",
        )

        assert result.intent.intent == TradingIntent.UNCLEAR
        assert result.recommended_action in ("ignore", "clarify")

    def test_very_long_message(self, pipeline):
        """Test handling of very long message."""
        long_text = "Can I get a price in cable " * 100

        result = pipeline.process_text(
            text=long_text,
            conversation_id="long_test",
            sender="Client",
        )

        # Should still extract the intent
        assert result.intent.intent == TradingIntent.RFQ

    def test_special_characters(self, pipeline):
        """Test handling of special characters."""
        result = pipeline.process_text(
            text="Price in 50m EUR/USD @#$%^&*()",
            conversation_id="special_test",
            sender="Client",
        )

        assert result.entities.currency_pair == CurrencyPair.EURUSD
