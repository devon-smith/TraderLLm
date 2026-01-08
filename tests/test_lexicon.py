"""Tests for FX lexicon."""

import pytest

from src.nlp.fx_lexicon import FXLexicon
from src.orders.models import CurrencyPair, OrderSide


class TestFXLexicon:
    """Test cases for FXLexicon."""

    @pytest.fixture
    def lexicon(self):
        """Create lexicon instance."""
        return FXLexicon()

    # =========================================================================
    # Currency Pair Normalization
    # =========================================================================

    @pytest.mark.parametrize("alias,expected", [
        # Common slang
        ("cable", CurrencyPair.GBPUSD),
        ("fiber", CurrencyPair.EURUSD),
        ("fibre", CurrencyPair.EURUSD),
        ("aussie", CurrencyPair.AUDUSD),
        ("kiwi", CurrencyPair.NZDUSD),
        ("loonie", CurrencyPair.USDCAD),
        ("swissy", CurrencyPair.USDCHF),
        ("gopher", CurrencyPair.USDJPY),
        ("chunnel", CurrencyPair.EURGBP),
        ("guppy", CurrencyPair.GBPJPY),

        # Standard codes
        ("EURUSD", CurrencyPair.EURUSD),
        ("EUR/USD", CurrencyPair.EURUSD),
        ("gbpusd", CurrencyPair.GBPUSD),
        ("GBP/USD", CurrencyPair.GBPUSD),
        ("usdjpy", CurrencyPair.USDJPY),

        # Partial matches in text
        ("price in cable", CurrencyPair.GBPUSD),
        ("50 yards of fiber", CurrencyPair.EURUSD),
    ])
    def test_normalize_pair(self, lexicon, alias, expected):
        """Test currency pair normalization."""
        result = lexicon.normalize_pair(alias)
        assert result == expected

    def test_normalize_pair_unknown(self, lexicon):
        """Test unknown pair returns None."""
        assert lexicon.normalize_pair("unknown") is None
        assert lexicon.normalize_pair("xyz") is None

    # =========================================================================
    # Size Parsing
    # =========================================================================

    @pytest.mark.parametrize("text,expected", [
        # Billions (yards)
        ("50 yards", 50_000_000_000),
        ("2 yard", 2_000_000_000),
        ("1 bio", 1_000_000_000),

        # Millions
        ("25 mio", 25_000_000),
        ("100 m", 100_000_000),
        ("50 mm", 50_000_000),
        ("10 bucks", 10_000_000),

        # Thousands
        ("500k", 500_000),

        # Lots
        ("10 lots", 1_000_000),

        # Mixed text
        ("need 50 mio in cable", 50_000_000),
        ("price for 25 yards please", 25_000_000_000),
    ])
    def test_parse_size(self, lexicon, text, expected):
        """Test size parsing."""
        result = lexicon.parse_size(text)
        assert result == expected

    def test_parse_size_no_match(self, lexicon):
        """Test size parsing with no size."""
        assert lexicon.parse_size("no size here") is None

    # =========================================================================
    # Direction Detection
    # =========================================================================

    @pytest.mark.parametrize("text,expected_side", [
        # Buy signals
        ("I'll buy", OrderSide.BUY),
        ("buying 50", OrderSide.BUY),
        ("I'll pay", OrderSide.BUY),
        ("lift the offer", OrderSide.BUY),
        ("take it", OrderSide.BUY),

        # Sell signals
        ("I'll sell", OrderSide.SELL),
        ("selling 25", OrderSide.SELL),
        ("hit the bid", OrderSide.SELL),
        ("I'll give", OrderSide.SELL),
    ])
    def test_parse_direction(self, lexicon, text, expected_side):
        """Test direction detection."""
        side, confidence = lexicon.parse_direction(text)
        assert side == expected_side
        assert confidence > 0.5

    def test_parse_direction_no_signal(self, lexicon):
        """Test direction with no clear signal."""
        side, confidence = lexicon.parse_direction("what's your price?")
        assert side is None
        assert confidence == 0.0

    # =========================================================================
    # Two-Way Quote Parsing
    # =========================================================================

    @pytest.mark.parametrize("text,expected_bid,expected_ask", [
        ("85/90", 85, 90),
        ("85 / 90", 85, 90),
        ("1.2585/1.2590", 1.2585, 1.2590),
        ("bid 85 offer 90", 85, 90),
        ("we're 85/90 in 50", 85, 90),
    ])
    def test_parse_two_way_quote(self, lexicon, text, expected_bid, expected_ask):
        """Test two-way quote parsing."""
        quote = lexicon.parse_two_way_quote(text)
        assert quote is not None
        assert quote.bid == expected_bid
        assert quote.ask == expected_ask

    def test_parse_two_way_quote_no_match(self, lexicon):
        """Test quote parsing with no quote."""
        assert lexicon.parse_two_way_quote("no quote here") is None

    # =========================================================================
    # Single Price Parsing
    # =========================================================================

    @pytest.mark.parametrize("text,expected", [
        ("done at 1.2585", 1.2585),
        ("agreed at 85", 85),
        ("@ 1.2585", 1.2585),
        ("price 1.2590", 1.2590),
    ])
    def test_parse_single_price(self, lexicon, text, expected):
        """Test single price parsing."""
        result = lexicon.parse_single_price(text)
        assert result == expected

    # =========================================================================
    # Intent Pattern Matching
    # =========================================================================

    def test_matches_rfq(self, lexicon):
        """Test RFQ pattern matching."""
        assert len(lexicon.matches_rfq("can I get a price in cable?")) > 0
        assert len(lexicon.matches_rfq("what's your market?")) > 0
        assert len(lexicon.matches_rfq("show me 50 mio fiber")) > 0
        assert len(lexicon.matches_rfq("random text")) == 0

    def test_matches_execute(self, lexicon):
        """Test execute pattern matching."""
        assert len(lexicon.matches_execute("done at 85")) > 0
        assert len(lexicon.matches_execute("agreed")) > 0
        assert len(lexicon.matches_execute("I'll pay for 50")) > 0
        assert len(lexicon.matches_execute("what's your price?")) == 0

    def test_matches_cancel(self, lexicon):
        """Test cancel pattern matching."""
        assert len(lexicon.matches_cancel("nothing done")) > 0
        assert len(lexicon.matches_cancel("cancel that")) > 0
        assert len(lexicon.matches_cancel("pass")) > 0
        assert len(lexicon.matches_cancel("done at 85")) == 0

    def test_matches_market(self, lexicon):
        """Test market order pattern matching."""
        assert len(lexicon.matches_market("lift the offer")) > 0
        assert len(lexicon.matches_market("hit the bid")) > 0
        assert len(lexicon.matches_market("at market")) > 0
