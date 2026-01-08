"""Tests for synthetic data generator."""

import pytest

from src.data.synthetic_generator import SyntheticDataGenerator, create_generator
from src.orders.models import CurrencyPair, OrderSide


class TestSyntheticDataGenerator:
    """Test cases for SyntheticDataGenerator."""

    @pytest.fixture
    def generator(self):
        """Create generator with fixed seed."""
        return create_generator(seed=42)

    # =========================================================================
    # Basic Generation
    # =========================================================================

    def test_generate_random_conversation(self, generator):
        """Test generating a random conversation."""
        messages = generator.generate_conversation()

        assert len(messages) > 0
        assert all(msg.content for msg in messages)
        assert all(msg.sender for msg in messages)
        assert all(msg.conversation_id for msg in messages)

    def test_generate_specific_template(self, generator):
        """Test generating with specific template."""
        messages = generator.generate_conversation(template_name="rfq_execute")

        # RFQ → Quote → Execute = 3 messages
        assert len(messages) == 3
        assert messages[0].sender.startswith("Client")
        assert messages[1].sender == "Dealer"
        assert messages[2].sender.startswith("Client")

    def test_generate_specific_pair(self, generator):
        """Test generating with specific currency pair."""
        messages = generator.generate_conversation(pair=CurrencyPair.GBPUSD)

        # Should mention cable or GBPUSD somewhere
        all_text = " ".join(msg.content.lower() for msg in messages)
        assert any(
            variant in all_text
            for variant in ["cable", "gbpusd", "gbp/usd", "sterling"]
        )

    def test_generate_specific_size(self, generator):
        """Test generating with specific size."""
        # Use a template that includes size
        messages = generator.generate_conversation(
            template_name="rfq_execute", size=50_000_000
        )

        # Should mention 50 mio/m/million somewhere
        all_text = " ".join(msg.content.lower() for msg in messages)
        assert "50" in all_text

    def test_generate_specific_side(self, generator):
        """Test generating with specific side."""
        messages = generator.generate_conversation(side=OrderSide.BUY)

        # Should have buy-related language
        all_text = " ".join(msg.content.lower() for msg in messages)
        # Buy signals: buy, take, lift, pay, yours
        buy_signals = ["buy", "take", "lift", "pay", "yours"]
        assert any(signal in all_text for signal in buy_signals)

    # =========================================================================
    # Template Coverage
    # =========================================================================

    def test_all_templates_available(self, generator):
        """Test that all templates can be generated."""
        template_names = [t.name for t in generator.conversation_templates]

        for name in template_names:
            messages = generator.generate_conversation(template_name=name)
            assert len(messages) > 0

    def test_rfq_execute_template(self, generator):
        """Test RFQ→Execute flow."""
        messages = generator.generate_conversation(template_name="rfq_execute")

        assert len(messages) == 3
        # First message should be RFQ-like
        assert any(
            word in messages[0].content.lower()
            for word in ["price", "what", "where", "show"]
        )
        # Second should have bid/ask
        assert "/" in messages[1].content or "bid" in messages[1].content.lower()

    def test_rfq_cancel_template(self, generator):
        """Test RFQ→Cancel flow."""
        messages = generator.generate_conversation(template_name="rfq_cancel")

        assert len(messages) == 3
        # Last message should be cancel
        cancel_signals = ["nothing", "cancel", "pass", "no", "leave", "n/d"]
        assert any(
            signal in messages[2].content.lower() for signal in cancel_signals
        )

    def test_direct_execute_template(self, generator):
        """Test direct execution."""
        messages = generator.generate_conversation(template_name="direct_execute")

        assert len(messages) == 1
        # Should have all trade components
        text = messages[0].content.lower()
        # Should mention direction, size, pair, and price
        direction_signals = ["buy", "sell", "take", "give", "lift", "hit"]
        assert any(signal in text for signal in direction_signals)

    def test_market_order_template(self, generator):
        """Test market order flow."""
        messages = generator.generate_conversation(template_name="market_order")

        assert len(messages) == 3
        # Last should be market execution
        market_signals = ["lift", "hit", "yours", "mine", "take"]
        assert any(
            signal in messages[2].content.lower() for signal in market_signals
        )

    # =========================================================================
    # Dataset Generation
    # =========================================================================

    def test_generate_dataset(self, generator):
        """Test generating a dataset."""
        dataset = generator.generate_dataset(num_conversations=20)

        assert len(dataset) == 20
        assert all(isinstance(conv, list) for conv in dataset)
        assert all(len(conv) > 0 for conv in dataset)

    def test_dataset_includes_all_pairs(self, generator):
        """Test dataset covers all currency pairs."""
        dataset = generator.generate_dataset(
            num_conversations=50, include_all_pairs=True
        )

        # Extract all pairs mentioned
        pairs_found = set()
        for conv in dataset:
            all_text = " ".join(msg.content.lower() for msg in conv)
            for pair, variants in generator.PAIR_VARIATIONS.items():
                if any(v.lower() in all_text for v in variants):
                    pairs_found.add(pair)

        # Should have most pairs (at least 7 out of 9)
        assert len(pairs_found) >= 7

    def test_dataset_includes_all_templates(self, generator):
        """Test dataset covers all templates."""
        dataset = generator.generate_dataset(
            num_conversations=30, include_all_templates=True
        )

        # Should have at least as many as templates
        assert len(dataset) == 30

        # Check variety in message counts (different templates have different lengths)
        message_counts = [len(conv) for conv in dataset]
        assert len(set(message_counts)) > 1  # Not all the same

    # =========================================================================
    # Realism Checks
    # =========================================================================

    def test_prices_are_realistic(self, generator):
        """Test that generated prices are in realistic ranges."""
        for _ in range(20):
            messages = generator.generate_conversation(pair=CurrencyPair.EURUSD)

            # Extract any numbers that look like prices
            all_text = " ".join(msg.content for msg in messages)
            # EURUSD should be around 1.05-1.15
            # Look for 4-decimal prices
            import re

            prices = re.findall(r"\b1\.\d{4}\b", all_text)
            for price_str in prices:
                price = float(price_str)
                assert 1.0 < price < 1.3  # Reasonable range for EURUSD

    def test_conversation_ids_consistent(self, generator):
        """Test that messages in same conversation share ID."""
        messages = generator.generate_conversation()

        conv_ids = [msg.conversation_id for msg in messages]
        assert len(set(conv_ids)) == 1  # All same ID

    def test_timestamps_sequential(self, generator):
        """Test that timestamps increase within conversation."""
        messages = generator.generate_conversation(template_name="rfq_execute")

        timestamps = [msg.timestamp for msg in messages]
        assert timestamps == sorted(timestamps)

    # =========================================================================
    # Reproducibility
    # =========================================================================

    def test_seed_makes_reproducible(self):
        """Test that same seed produces same output."""
        gen1 = create_generator(seed=123)
        # Generate first conversation
        conv1 = gen1.generate_conversation()

        # Create new generator with same seed
        gen2 = create_generator(seed=123)
        conv2 = gen2.generate_conversation()

        # Should have same structure
        assert len(conv1) == len(conv2)
        # And same content (message_id will differ due to UUID)
        assert all(
            m1.content == m2.content for m1, m2 in zip(conv1, conv2)
        )
        assert all(
            m1.sender == m2.sender for m1, m2 in zip(conv1, conv2)
        )

    def test_different_seeds_differ(self):
        """Test that different seeds produce different output."""
        gen1 = create_generator(seed=123)
        gen2 = create_generator(seed=456)

        conv1 = gen1.generate_conversation()
        conv2 = gen2.generate_conversation()

        # Should be different (very unlikely to match)
        texts1 = [m.content for m in conv1]
        texts2 = [m.content for m in conv2]
        assert texts1 != texts2


class TestGeneratorIntegration:
    """Integration tests with NLP pipeline."""

    @pytest.fixture
    def generator(self):
        return create_generator(seed=42)

    def test_generated_data_parseable(self, generator):
        """Test that generated conversations can be parsed by NLP pipeline."""
        from src.nlp.pipeline import create_pipeline

        pipeline = create_pipeline()

        # Generate some conversations
        dataset = generator.generate_dataset(num_conversations=10)

        # Parse each message
        for conv in dataset:
            for msg in conv:
                result = pipeline.process_text(
                    text=msg.content,
                    conversation_id=msg.conversation_id,
                    sender=msg.sender,
                )

                # Should get a result with some confidence
                assert result.intent is not None
                assert result.entities is not None

    def test_rfq_conversations_recognized(self, generator):
        """Test that RFQ conversations are recognized as such."""
        from src.nlp.pipeline import create_pipeline
        from src.orders.models import TradingIntent

        pipeline = create_pipeline()

        # Generate RFQ conversations
        rfq_count = 0
        for _ in range(10):
            messages = generator.generate_conversation(template_name="rfq_execute")

            # First message should be RFQ
            result = pipeline.process_text(
                text=messages[0].content,
                conversation_id=messages[0].conversation_id,
                sender=messages[0].sender,
            )

            # Count RFQ intents (should be most of them)
            if result.intent.intent == TradingIntent.RFQ:
                rfq_count += 1

        # Most should be recognized as RFQ (at least 60%)
        assert rfq_count >= 6

    def test_execute_conversations_recognized(self, generator):
        """Test that execution messages are recognized."""
        from src.nlp.pipeline import create_pipeline
        from src.orders.models import TradingIntent

        pipeline = create_pipeline()

        # Generate direct executions
        execute_count = 0
        for _ in range(10):
            messages = generator.generate_conversation(
                template_name="direct_execute"
            )

            result = pipeline.process_text(
                text=messages[0].content,
                conversation_id=messages[0].conversation_id,
                sender=messages[0].sender,
            )

            # Count execute intents (should be most of them)
            if result.intent.intent == TradingIntent.EXECUTE_AT_PRICE:
                execute_count += 1

        # Most should be recognized as EXECUTE (at least 60%)
        assert execute_count >= 6
