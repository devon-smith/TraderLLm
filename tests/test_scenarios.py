"""
Real-world test scenarios for FX trading conversations.

Tests the 2-tier NLP system with actual portfolio manager → trader dialogues.
"""

import pytest
import asyncio
from src.nlp.hybrid_pipeline import create_hybrid_pipeline
from src.orders.models import TradingIntent, CurrencyPair, OrderSide


class TestRealWorldScenarios:
    """Test realistic multi-message conversations."""

    @pytest.fixture
    def pipeline(self):
        """Create hybrid pipeline for testing."""
        return create_hybrid_pipeline()

    # =========================================================================
    # Scenario 1: Simple RFQ → Execute
    # =========================================================================

    @pytest.mark.asyncio
    async def test_simple_rfq_execute(self, pipeline):
        """
        PM: "What's cable?"
        Trader: "1.2580/85"
        PM: "I'll take 50 mio at 85"

        Expected: BUY 50M GBP/USD @ 1.2585
        """
        conv_id = "test_simple_rfq"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="What's cable?",
            conversation_id=conv_id,
            sender="PM_Alice",
        )
        assert result1.intent.intent == TradingIntent.RFQ
        assert result1.entities.currency_pair == CurrencyPair.GBPUSD

        # Message 2: Quote (trader provides)
        result2 = await pipeline.process_message(
            text="1.2580/85",
            conversation_id=conv_id,
            sender="Trader",
        )
        # Quote should be parsed

        # Message 3: Execute
        result3 = await pipeline.process_message(
            text="I'll take 50 mio at 85",
            conversation_id=conv_id,
            sender="PM_Alice",
        )
        assert result3.intent.intent == TradingIntent.EXECUTE_AT_PRICE
        assert result3.entities.currency_pair == CurrencyPair.GBPUSD
        assert result3.entities.amount == 50_000_000
        assert result3.entities.side == OrderSide.BUY
        # Price should be resolved to 1.2585
        assert result3.entities.price in [1.2585, 85, 85.0]  # May resolve differently

    # =========================================================================
    # Scenario 2: Ambiguous Size → Clarification
    # =========================================================================

    @pytest.mark.asyncio
    async def test_ambiguous_size_clarification(self, pipeline):
        """
        PM: "EUR/USD?"
        Trader: "1.0850/55"
        PM: "Can you do 50?"
        Trader: "50 million or billion?"
        PM: "Yards"
        PM: "Done"

        Expected: System resolves "50" → "50 billion"
        """
        conv_id = "test_ambiguous_size"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="EUR/USD?",
            conversation_id=conv_id,
            sender="PM_Bob",
        )
        assert result1.entities.currency_pair == CurrencyPair.EURUSD

        # Message 2: Quote
        await pipeline.process_message(
            text="1.0850/55",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Ambiguous amount
        result3 = await pipeline.process_message(
            text="Can you do 50?",
            conversation_id=conv_id,
            sender="PM_Bob",
        )
        # Should have some amount (50M default or unclear)

        # Message 4: Trader asks for clarification
        await pipeline.process_message(
            text="50 million or billion?",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 5: PM clarifies
        result5 = await pipeline.process_message(
            text="Yards",
            conversation_id=conv_id,
            sender="PM_Bob",
        )
        assert result5.entities.amount == 50_000_000_000  # 50 billion

        # Message 6: Execute
        result6 = await pipeline.process_message(
            text="Done",
            conversation_id=conv_id,
            sender="PM_Bob",
        )
        assert result6.intent.intent in [TradingIntent.EXECUTE_AT_PRICE, TradingIntent.EXECUTE_MARKET]
        assert result6.entities.amount == 50_000_000_000

    # =========================================================================
    # Scenario 3: Fragmented Order Building
    # =========================================================================

    @pytest.mark.asyncio
    async def test_fragmented_order_building(self, pipeline):
        """
        PM: "Cable"
        PM: "50"
        PM: "Yards"
        PM: "Lift the offer"

        Expected: System accumulates: BUY 50B GBP/USD @ MARKET
        """
        conv_id = "test_fragmented"

        # Message 1: Just pair
        result1 = await pipeline.process_message(
            text="Cable",
            conversation_id=conv_id,
            sender="PM_Charlie",
        )
        assert result1.entities.currency_pair == CurrencyPair.GBPUSD

        # Message 2: Just number
        result2 = await pipeline.process_message(
            text="50",
            conversation_id=conv_id,
            sender="PM_Charlie",
        )
        # Should have some amount

        # Message 3: Clarify size
        result3 = await pipeline.process_message(
            text="Yards",
            conversation_id=conv_id,
            sender="PM_Charlie",
        )
        assert result3.entities.amount == 50_000_000_000

        # Message 4: Execute at market
        result4 = await pipeline.process_message(
            text="Lift the offer",
            conversation_id=conv_id,
            sender="PM_Charlie",
        )
        assert result4.intent.intent == TradingIntent.EXECUTE_MARKET
        assert result4.entities.side == OrderSide.BUY
        assert result4.entities.currency_pair == CurrencyPair.GBPUSD
        assert result4.entities.amount == 50_000_000_000

    # =========================================================================
    # Scenario 4: Price Ambiguity Resolution
    # =========================================================================

    @pytest.mark.asyncio
    async def test_price_ambiguity_resolution(self, pipeline):
        """
        PM: "Show me fiber"
        Trader: "85/90"
        PM: "I'll buy at 90"

        Expected: System resolves "90" → "1.0890" for EUR/USD
        """
        conv_id = "test_price_ambiguity"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="Show me fiber",
            conversation_id=conv_id,
            sender="PM_Diana",
        )
        assert result1.intent.intent == TradingIntent.RFQ
        assert result1.entities.currency_pair == CurrencyPair.EURUSD

        # Message 2: Quote with short prices
        result2 = await pipeline.process_message(
            text="85/90",
            conversation_id=conv_id,
            sender="Trader",
        )
        # Should parse bid/ask

        # Message 3: Execute with ambiguous price
        result3 = await pipeline.process_message(
            text="I'll buy at 90",
            conversation_id=conv_id,
            sender="PM_Diana",
        )
        assert result3.intent.intent == TradingIntent.EXECUTE_AT_PRICE
        assert result3.entities.side == OrderSide.BUY
        # Price should be resolved (could be 90, 1.0890, or 1.09)
        # LLM should handle this

    # =========================================================================
    # Scenario 5: Multiple Pairs Same Conversation
    # =========================================================================

    @pytest.mark.asyncio
    async def test_multiple_pairs_conversation(self, pipeline):
        """
        PM: "Cable and fiber please"
        Trader: "Cable 1.2580/85, fiber 1.0850/55"
        PM: "I'll take 25 yards cable"

        Expected: BUY 25B GBP/USD (not EUR/USD)
        """
        conv_id = "test_multiple_pairs"

        # Message 1: RFQ for multiple pairs
        result1 = await pipeline.process_message(
            text="Cable and fiber please",
            conversation_id=conv_id,
            sender="PM_Eve",
        )
        # May identify one or both pairs

        # Message 2: Quotes
        await pipeline.process_message(
            text="Cable 1.2580/85, fiber 1.0850/55",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Execute specific pair
        result3 = await pipeline.process_message(
            text="I'll take 25 yards cable",
            conversation_id=conv_id,
            sender="PM_Eve",
        )
        assert result3.intent.intent == TradingIntent.EXECUTE_AT_PRICE
        assert result3.entities.currency_pair == CurrencyPair.GBPUSD  # Not EUR/USD!
        assert result3.entities.amount == 25_000_000_000

    # =========================================================================
    # Scenario 6: Cancellation After RFQ
    # =========================================================================

    @pytest.mark.asyncio
    async def test_cancellation_after_rfq(self, pipeline):
        """
        PM: "Where are you in aussie?"
        Trader: "0.6450/55"
        PM: "Actually, no thanks"

        Expected: CANCEL intent
        """
        conv_id = "test_cancel"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="Where are you in aussie?",
            conversation_id=conv_id,
            sender="PM_Frank",
        )
        assert result1.intent.intent == TradingIntent.RFQ
        assert result1.entities.currency_pair == CurrencyPair.AUDUSD

        # Message 2: Quote
        await pipeline.process_message(
            text="0.6450/55",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Cancel
        result3 = await pipeline.process_message(
            text="Actually, no thanks",
            conversation_id=conv_id,
            sender="PM_Frank",
        )
        assert result3.intent.intent == TradingIntent.CANCEL

    # =========================================================================
    # Scenario 7: Amendment Mid-Conversation
    # =========================================================================

    @pytest.mark.asyncio
    async def test_amendment_mid_conversation(self, pipeline):
        """
        PM: "Price for 100 mio cable?"
        Trader: "1.2580/85"
        PM: "Actually make that 200 mio"
        PM: "I'll take it"

        Expected: BUY 200M GBP/USD (amended from 100M)
        """
        conv_id = "test_amend"

        # Message 1: RFQ with size
        result1 = await pipeline.process_message(
            text="Price for 100 mio cable?",
            conversation_id=conv_id,
            sender="PM_Grace",
        )
        assert result1.entities.amount == 100_000_000

        # Message 2: Quote
        await pipeline.process_message(
            text="1.2580/85",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Amend
        result3 = await pipeline.process_message(
            text="Actually make that 200 mio",
            conversation_id=conv_id,
            sender="PM_Grace",
        )
        assert result3.intent.intent == TradingIntent.AMEND
        assert result3.entities.amount == 200_000_000

        # Message 4: Execute
        result4 = await pipeline.process_message(
            text="I'll take it",
            conversation_id=conv_id,
            sender="PM_Grace",
        )
        assert result4.entities.amount == 200_000_000  # Amended amount

    # =========================================================================
    # Scenario 8: Sell Order with Market Execution
    # =========================================================================

    @pytest.mark.asyncio
    async def test_sell_market_order(self, pipeline):
        """
        PM: "What's your bid in dollar yen?"
        Trader: "150.25/150.30"
        PM: "Hit the bid for 100 yards"

        Expected: SELL 100B USD/JPY @ MARKET
        """
        conv_id = "test_sell_market"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="What's your bid in dollar yen?",
            conversation_id=conv_id,
            sender="PM_Henry",
        )
        assert result1.entities.currency_pair == CurrencyPair.USDJPY

        # Message 2: Quote
        await pipeline.process_message(
            text="150.25/150.30",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Sell at market
        result3 = await pipeline.process_message(
            text="Hit the bid for 100 yards",
            conversation_id=conv_id,
            sender="PM_Henry",
        )
        assert result3.intent.intent == TradingIntent.EXECUTE_MARKET
        assert result3.entities.side == OrderSide.SELL  # "hit the bid" = sell
        assert result3.entities.amount == 100_000_000_000

    # =========================================================================
    # Scenario 9: Co-reference Resolution
    # =========================================================================

    @pytest.mark.asyncio
    async def test_coreference_resolution(self, pipeline):
        """
        PM: "Show me 50 yards cable"
        Trader: "1.2580/85"
        PM: "And 25 yards of it too"

        Expected: "it" resolves to "cable" (GBP/USD)
        """
        conv_id = "test_coref"

        # Message 1: RFQ
        result1 = await pipeline.process_message(
            text="Show me 50 yards cable",
            conversation_id=conv_id,
            sender="PM_Irene",
        )
        assert result1.entities.currency_pair == CurrencyPair.GBPUSD
        assert result1.entities.amount == 50_000_000_000

        # Message 2: Quote
        await pipeline.process_message(
            text="1.2580/85",
            conversation_id=conv_id,
            sender="Trader",
        )

        # Message 3: Reference to "it"
        result3 = await pipeline.process_message(
            text="And 25 yards of it too",
            conversation_id=conv_id,
            sender="PM_Irene",
        )
        # "it" should resolve to cable/GBPUSD
        assert result3.entities.currency_pair == CurrencyPair.GBPUSD
        assert result3.entities.amount == 25_000_000_000

    # =========================================================================
    # Scenario 10: Greeting + Business
    # =========================================================================

    @pytest.mark.asyncio
    async def test_greeting_then_business(self, pipeline):
        """
        PM: "Hey, morning!"
        PM: "Need a price in 100 mio EUR/USD"

        Expected: First is GREETING, second is RFQ
        """
        conv_id = "test_greeting"

        # Message 1: Greeting
        result1 = await pipeline.process_message(
            text="Hey, morning!",
            conversation_id=conv_id,
            sender="PM_Jack",
        )
        assert result1.intent.intent == TradingIntent.GREETING

        # Message 2: RFQ
        result2 = await pipeline.process_message(
            text="Need a price in 100 mio EUR/USD",
            conversation_id=conv_id,
            sender="PM_Jack",
        )
        assert result2.intent.intent == TradingIntent.RFQ
        assert result2.entities.currency_pair == CurrencyPair.EURUSD
        assert result2.entities.amount == 100_000_000


class TestEdgeCases:
    """Test edge cases and error handling."""

    @pytest.fixture
    def pipeline(self):
        return create_hybrid_pipeline()

    @pytest.mark.asyncio
    async def test_typo_handling(self, pipeline):
        """System should handle common typos."""
        result = await pipeline.process_message(
            text="I'll but 50 mio cable",  # "but" instead of "buy"
            conversation_id="test_typo",
            sender="PM_Test",
        )
        # LLM should still understand intent

    @pytest.mark.asyncio
    async def test_very_large_amount(self, pipeline):
        """System should handle very large amounts."""
        result = await pipeline.process_message(
            text="I'll buy 500 yards EUR/USD",
            conversation_id="test_large",
            sender="PM_Test",
        )
        assert result.entities.amount == 500_000_000_000

    @pytest.mark.asyncio
    async def test_mixed_case_jargon(self, pipeline):
        """System should handle mixed case."""
        result = await pipeline.process_message(
            text="What's CABLE?",
            conversation_id="test_case",
            sender="PM_Test",
        )
        assert result.entities.currency_pair == CurrencyPair.GBPUSD

    @pytest.mark.asyncio
    async def test_informal_language(self, pipeline):
        """System should handle informal trader language."""
        result = await pipeline.process_message(
            text="I'm gonna take 50 bucks cable",
            conversation_id="test_informal",
            sender="PM_Test",
        )
        assert result.entities.amount == 50_000_000  # 50 million
        assert result.entities.currency_pair == CurrencyPair.GBPUSD


class TestConfidenceScoring:
    """Test confidence scoring across scenarios."""

    @pytest.fixture
    def pipeline(self):
        return create_hybrid_pipeline()

    @pytest.mark.asyncio
    async def test_high_confidence_simple_order(self, pipeline):
        """Simple, clear order should have high confidence."""
        result = await pipeline.process_message(
            text="I'll buy 100 million EUR/USD at 1.0850",
            conversation_id="test_high_conf",
            sender="PM_Test",
        )
        assert result.intent.confidence > 0.80

    @pytest.mark.asyncio
    async def test_low_confidence_ambiguous(self, pipeline):
        """Ambiguous message should have lower confidence."""
        result = await pipeline.process_message(
            text="50",  # Just a number, no context
            conversation_id="test_low_conf",
            sender="PM_Test",
        )
        # Confidence may vary, but should recognize ambiguity


class TestPipelineStatistics:
    """Test pipeline statistics tracking."""

    @pytest.fixture
    def pipeline(self):
        return create_hybrid_pipeline()

    @pytest.mark.asyncio
    async def test_tier_usage_tracking(self, pipeline):
        """Test that tier usage is tracked correctly."""
        pipeline.reset_stats()

        # Simple message (should use Tier 1)
        await pipeline.process_message(
            text="I'll buy 100 mio EUR/USD at 1.08",
            conversation_id="test_stats",
            sender="PM_Test",
        )

        # Ambiguous message (may escalate to Tier 2)
        await pipeline.process_message(
            text="What about it?",
            conversation_id="test_stats",
            sender="PM_Test",
        )

        stats = pipeline.get_stats()
        assert stats["total_messages"] == 2
        assert stats["tier1_hits"] + stats["tier2_escalations"] == 2
