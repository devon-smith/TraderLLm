"""Tests for intent classification."""

import pytest

from src.nlp.intent import IntentClassifier
from src.nlp.fx_lexicon import FXLexicon
from src.orders.models import TradingIntent


class TestIntentClassifier:
    """Test cases for IntentClassifier."""

    @pytest.fixture
    def classifier(self):
        """Create classifier instance."""
        return IntentClassifier(FXLexicon())

    # =========================================================================
    # RFQ Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Can I get a price in 50 yards cable?",
        "What's your market in fiber?",
        "Show me 25 mio EUR/USD",
        "Price for 100 mio aussie please",
        "Where are you in dollar yen?",
        "Need a price in 50 mio cable",
    ])
    def test_classify_rfq(self, classifier, message):
        """Test RFQ intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.RFQ
        assert result.confidence > 0.6

    # =========================================================================
    # Execute Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Done at 85",
        "Agreed at 1.2585",
        "Done",
        "I'll take it at 85",
        "I'll pay for 50",
        "Confirmed",
    ])
    def test_classify_execute(self, classifier, message):
        """Test execute intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.EXECUTE_AT_PRICE
        assert result.confidence > 0.6

    # =========================================================================
    # Market Order Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Lift the offer",
        "Hit the bid",
        "Take the offer",
        "At market",
        "Yours at market",
    ])
    def test_classify_market(self, classifier, message):
        """Test market order intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.EXECUTE_MARKET
        assert result.confidence > 0.6

    # =========================================================================
    # Cancel Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Nothing done",
        "Cancel that",
        "Pass",
        "No thanks",
        "Leave it",
        "N/D",
    ])
    def test_classify_cancel(self, classifier, message):
        """Test cancel intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.CANCEL
        assert result.confidence > 0.6

    # =========================================================================
    # Amend Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Change the size to 25",
        "Make it 50 instead",
        "Actually make that 100 mio",
        "Modify to 25 yards",
    ])
    def test_classify_amend(self, classifier, message):
        """Test amend intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.AMEND
        assert result.confidence > 0.5

    # =========================================================================
    # Greeting Intent
    # =========================================================================

    @pytest.mark.parametrize("message", [
        "Hi",
        "Hello",
        "Thanks",
        "Cheers",
    ])
    def test_classify_greeting(self, classifier, message):
        """Test greeting intent classification."""
        result = classifier.classify(message)
        assert result.intent == TradingIntent.GREETING

    # =========================================================================
    # Context-Aware Classification
    # =========================================================================

    def test_yes_after_rfq_is_execute(self, classifier):
        """Test that 'yes' after RFQ is interpreted as execute."""
        result = classifier.classify_with_context(
            "yes",
            previous_intent=TradingIntent.RFQ,
        )
        assert result.intent == TradingIntent.EXECUTE_MARKET

    def test_ok_after_rfq_is_execute(self, classifier):
        """Test that 'ok' after RFQ is interpreted as execute."""
        result = classifier.classify_with_context(
            "ok",
            previous_intent=TradingIntent.RFQ,
        )
        assert result.intent == TradingIntent.EXECUTE_MARKET

    def test_done_after_rfq_is_market(self, classifier):
        """Test that 'done' without price after RFQ is market order."""
        result = classifier.classify_with_context(
            "done",
            previous_intent=TradingIntent.RFQ,
        )
        assert result.intent == TradingIntent.EXECUTE_MARKET

    # =========================================================================
    # Alternatives
    # =========================================================================

    def test_provides_alternatives(self, classifier):
        """Test that classification provides alternatives."""
        result = classifier.classify("done at 85")
        assert len(result.matched_patterns) > 0

    # =========================================================================
    # Unclear Intent
    # =========================================================================

    def test_unclear_for_ambiguous(self, classifier):
        """Test unclear intent for ambiguous messages."""
        result = classifier.classify("what?")
        # Could be query or unclear
        assert result.intent in (TradingIntent.QUERY, TradingIntent.UNCLEAR)
