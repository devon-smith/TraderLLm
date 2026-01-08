"""FX trading lexicon - maps jargon to canonical forms."""

import re
from dataclasses import dataclass
from typing import Optional
import math

from src.orders.models import CurrencyPair, OrderSide


# =============================================================================
# CURRENCY PAIR ALIASES
# =============================================================================

# Maps aliases/slang to canonical CurrencyPair
PAIR_ALIASES: dict[str, CurrencyPair] = {
    # GBPUSD - "Cable" (transatlantic cable)
    "cable": CurrencyPair.GBPUSD,
    "the cable": CurrencyPair.GBPUSD,
    "sterling": CurrencyPair.GBPUSD,
    "sterling dollar": CurrencyPair.GBPUSD,
    "pound dollar": CurrencyPair.GBPUSD,
    "gbp": CurrencyPair.GBPUSD,
    "gbp/usd": CurrencyPair.GBPUSD,
    "gbpusd": CurrencyPair.GBPUSD,

    # EURUSD - "Fiber" (fiber optic cables)
    "fiber": CurrencyPair.EURUSD,
    "fibre": CurrencyPair.EURUSD,
    "the fiber": CurrencyPair.EURUSD,
    "euro": CurrencyPair.EURUSD,
    "euro dollar": CurrencyPair.EURUSD,
    "eur": CurrencyPair.EURUSD,
    "eur/usd": CurrencyPair.EURUSD,
    "eurusd": CurrencyPair.EURUSD,

    # USDJPY - "Gopher"
    "gopher": CurrencyPair.USDJPY,
    "yen": CurrencyPair.USDJPY,
    "dollar yen": CurrencyPair.USDJPY,
    "usd yen": CurrencyPair.USDJPY,
    "jpy": CurrencyPair.USDJPY,
    "usd/jpy": CurrencyPair.USDJPY,
    "usdjpy": CurrencyPair.USDJPY,

    # AUDUSD - "Aussie"
    "aussie": CurrencyPair.AUDUSD,
    "the aussie": CurrencyPair.AUDUSD,
    "australian": CurrencyPair.AUDUSD,
    "aud": CurrencyPair.AUDUSD,
    "aud/usd": CurrencyPair.AUDUSD,
    "audusd": CurrencyPair.AUDUSD,

    # NZDUSD - "Kiwi"
    "kiwi": CurrencyPair.NZDUSD,
    "the kiwi": CurrencyPair.NZDUSD,
    "nzd": CurrencyPair.NZDUSD,
    "nzd/usd": CurrencyPair.NZDUSD,
    "nzdusd": CurrencyPair.NZDUSD,

    # USDCAD - "Loonie"
    "loonie": CurrencyPair.USDCAD,
    "the loonie": CurrencyPair.USDCAD,
    "cad": CurrencyPair.USDCAD,
    "dollar cad": CurrencyPair.USDCAD,
    "usd/cad": CurrencyPair.USDCAD,
    "usdcad": CurrencyPair.USDCAD,

    # USDCHF - "Swissy"
    "swissy": CurrencyPair.USDCHF,
    "swiss": CurrencyPair.USDCHF,
    "dollar swiss": CurrencyPair.USDCHF,
    "chf": CurrencyPair.USDCHF,
    "usd/chf": CurrencyPair.USDCHF,
    "usdchf": CurrencyPair.USDCHF,

    # EURGBP - "Chunnel"
    "chunnel": CurrencyPair.EURGBP,
    "euro sterling": CurrencyPair.EURGBP,
    "eur/gbp": CurrencyPair.EURGBP,
    "eurgbp": CurrencyPair.EURGBP,

    # EURJPY - "Yuppy"
    "yuppy": CurrencyPair.EURJPY,
    "euro yen": CurrencyPair.EURJPY,
    "eur/jpy": CurrencyPair.EURJPY,
    "eurjpy": CurrencyPair.EURJPY,

    # GBPJPY - "Guppy" or "Beast" (high volatility)
    "guppy": CurrencyPair.GBPJPY,
    "geppy": CurrencyPair.GBPJPY,
    "beast": CurrencyPair.GBPJPY,
    "pound yen": CurrencyPair.GBPJPY,
    "gbp/jpy": CurrencyPair.GBPJPY,
    "gbpjpy": CurrencyPair.GBPJPY,

    # EURCHF
    "euro swiss": CurrencyPair.EURCHF,
    "eur/chf": CurrencyPair.EURCHF,
    "eurchf": CurrencyPair.EURCHF,

    # GBPCHF
    "pound swiss": CurrencyPair.GBPCHF,
    "gbp/chf": CurrencyPair.GBPCHF,
    "gbpchf": CurrencyPair.GBPCHF,

    # AUDJPY
    "aussie yen": CurrencyPair.AUDJPY,
    "aud/jpy": CurrencyPair.AUDJPY,
    "audjpy": CurrencyPair.AUDJPY,

    # EURAUD
    "euro aussie": CurrencyPair.EURAUD,
    "eur/aud": CurrencyPair.EURAUD,
    "euraud": CurrencyPair.EURAUD,

    # GBPAUD
    "pound aussie": CurrencyPair.GBPAUD,
    "gbp/aud": CurrencyPair.GBPAUD,
    "gbpaud": CurrencyPair.GBPAUD,

    # AUDNZD
    "aussie kiwi": CurrencyPair.AUDNZD,
    "aud/nzd": CurrencyPair.AUDNZD,
    "audnzd": CurrencyPair.AUDNZD,

    # NZDJPY
    "kiwi yen": CurrencyPair.NZDJPY,
    "nzd/jpy": CurrencyPair.NZDJPY,
    "nzdjpy": CurrencyPair.NZDJPY,

    # CADJPY
    "loonie yen": CurrencyPair.CADJPY,
    "cad/jpy": CurrencyPair.CADJPY,
    "cadjpy": CurrencyPair.CADJPY,

    # CHFJPY
    "swiss yen": CurrencyPair.CHFJPY,
    "chf/jpy": CurrencyPair.CHFJPY,
    "chfjpy": CurrencyPair.CHFJPY,
}


# =============================================================================
# SIZE MULTIPLIERS
# =============================================================================

# Maps size terms to multipliers
SIZE_MULTIPLIERS: dict[str, float] = {
    # Billions
    "yard": 1_000_000_000,
    "yards": 1_000_000_000,
    "bio": 1_000_000_000,
    "bn": 1_000_000_000,
    "billion": 1_000_000_000,
    "b": 1_000_000_000,

    # Millions
    "mio": 1_000_000,
    "mm": 1_000_000,
    "m": 1_000_000,
    "mil": 1_000_000,
    "million": 1_000_000,
    "buck": 1_000_000,
    "bucks": 1_000_000,

    # Thousands
    "k": 1_000,
    "thousand": 1_000,

    # Standard FX lots
    "lot": 100_000,
    "lots": 100_000,
    "standard": 100_000,
    "mini": 10_000,
    "micro": 1_000,
}


# =============================================================================
# DIRECTION INDICATORS
# =============================================================================

# Words indicating BUY intent
BUY_SIGNALS: set[str] = {
    "buy",
    "buying",
    "bought",
    "bid",
    "pay",
    "paid",
    "paying",
    "take",
    "taking",
    "lift",
    "lifting",
    "lifted",
    "lift the offer",
    "take the offer",
    "long",
    "yours",          # "Yours" = I'll buy at your offer
    "i'll take",
    "i take",
    "give me",
}

# Words indicating SELL intent
SELL_SIGNALS: set[str] = {
    "sell",
    "selling",
    "sold",
    "offer",
    "give",
    "giving",
    "hit",
    "hitting",
    "hit the bid",
    "short",
    "mine",           # "Mine" = I'll sell at your bid
    "given",
    "i'll give",
    "i give",
}

# Ambiguous terms that need context
DIRECTION_AMBIGUOUS: set[str] = {
    "done",           # Confirms a trade, direction from context
    "agreed",
    "confirmed",
    "working",
}


# =============================================================================
# PRICE TERMS
# =============================================================================

PRICE_TERMS: dict[str, float] = {
    "pip": 0.0001,       # 4th decimal (2nd for JPY pairs)
    "pips": 0.0001,
    "point": 0.0001,
    "points": 0.0001,
    "figure": 0.01,      # "Big figure" = 100 pips
    "big figure": 0.01,
    "handle": 1.0,       # Full integer change
}

# JPY pairs have 2 decimal pip value
JPY_PAIRS: set[CurrencyPair] = {
    CurrencyPair.USDJPY,
    CurrencyPair.EURJPY,
    CurrencyPair.GBPJPY,
    CurrencyPair.AUDJPY,
    CurrencyPair.NZDJPY,
    CurrencyPair.CADJPY,
    CurrencyPair.CHFJPY,
}


# =============================================================================
# INTENT PATTERNS
# =============================================================================

RFQ_PATTERNS: list[str] = [
    r"price\s+(?:in|on|for)",
    r"can\s+(?:i|we)\s+get\s+(?:a\s+)?price",
    r"what'?s?\s+(?:your|the)\s+(?:price|market)",
    r"what'?s?\s+\w+\??$",  # "What's cable?" "What's fiber?" etc.
    r"show\s+(?:me|us)",
    r"where\s+(?:are\s+you|is\s+the\s+market|are\s+you\s+in)",
    r"where\s+is",
    r"quote\s+(?:me|for)",
    r"looking\s+for\s+(?:a\s+)?price",
    r"need\s+(?:a\s+)?price",
    r"interested\s+in",
]

EXECUTE_PATTERNS: list[str] = [
    r"\bdone\b",
    r"\bagreed?\b",
    r"\bconfirm(?:ed)?\b",
    r"i'?ll\s+(?:pay|take|buy|sell|give)",
    r"(?:buy|sell)\s+(?:it|them)",
    r"execute",
    r"fill\s+(?:me|it)",
]

MARKET_PATTERNS: list[str] = [
    r"lift\s+(?:the\s+)?(?:offer|ask)",
    r"hit\s+(?:the\s+)?bid",
    r"take\s+(?:the\s+)?offer",
    r"at\s+(?:the\s+)?market",
    r"market\s+order",
    r"\byours\b",  # Standalone "yours" means buy
    r"\bmine\b",   # Standalone "mine" means sell
    r"yours\s+(?:at|for)",
    r"mine\s+(?:at|for)",
]

CANCEL_PATTERNS: list[str] = [
    r"nothing\s+done",
    r"\bcancel\b",
    r"\boff\b",
    r"\bpass\b",
    r"no\s+(?:thanks|thank\s+you)",
    r"not\s+interested",
    r"leave\s+it",
    r"never\s*mind",
    r"n/?d",  # "N/D" = nothing done
]

AMEND_PATTERNS: list[str] = [
    r"\bchange\b",
    r"make\s+it",
    r"instead",
    r"modify",
    r"adjust",
    r"revise",
    r"actually",
    r"scratch\s+that",
]


# =============================================================================
# QUOTE PARSING
# =============================================================================

# Pattern for two-way quote: "85/90" or "85 / 90" or "85-90"
TWO_WAY_QUOTE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*[/\-]\s*(\d+(?:\.\d+)?)"
)

# Pattern for bid/offer format: "bid 85 offer 90"
BID_OFFER_PATTERN = re.compile(
    r"bid\s+(\d+(?:\.\d+)?)\s+(?:offer|ask)\s+(\d+(?:\.\d+)?)",
    re.IGNORECASE
)


# =============================================================================
# FX LEXICON CLASS
# =============================================================================

@dataclass
class QuoteResult:
    """Result of parsing a two-way quote."""
    bid: float
    ask: float
    is_pips: bool = True  # True if values are pips, False if full prices


class FXLexicon:
    """FX trading lexicon for normalizing jargon to canonical forms."""

    def __init__(self):
        """Initialize the lexicon."""
        # Build reverse lookup for fast pair matching
        self._pair_lookup = {k.lower(): v for k, v in PAIR_ALIASES.items()}

        # Compile regex patterns
        self._rfq_patterns = [re.compile(p, re.IGNORECASE) for p in RFQ_PATTERNS]
        self._execute_patterns = [re.compile(p, re.IGNORECASE) for p in EXECUTE_PATTERNS]
        self._market_patterns = [re.compile(p, re.IGNORECASE) for p in MARKET_PATTERNS]
        self._cancel_patterns = [re.compile(p, re.IGNORECASE) for p in CANCEL_PATTERNS]
        self._amend_patterns = [re.compile(p, re.IGNORECASE) for p in AMEND_PATTERNS]

        # Size pattern: number + optional multiplier
        self._size_pattern = re.compile(
            r"(\d+(?:\.\d+)?)\s*(yards?|bio|bn|billions?|mio|mm|m|mil|millions?|bucks?|k|thousands?|lots?|standard|mini|micro)",
            re.IGNORECASE
        )

    def normalize_pair(self, text: str) -> Optional[CurrencyPair]:
        """Convert alias/slang to canonical CurrencyPair.

        Args:
            text: Text that might contain a currency pair reference

        Returns:
            CurrencyPair if found, None otherwise
        """
        text_lower = text.lower().strip()

        # Direct lookup
        if text_lower in self._pair_lookup:
            return self._pair_lookup[text_lower]

        # Check if any alias is contained in the text
        for alias, pair in self._pair_lookup.items():
            # Use word boundaries to avoid partial matches
            if re.search(rf"\b{re.escape(alias)}\b", text_lower):
                return pair

        return None

    def reconstruct_price(
        self,
        shorthand: float,
        pair: Optional[CurrencyPair] = None,
        reference_price: Optional[float] = None,
    ) -> Optional[float]:
        """Reconstruct a full price from shorthand pips using context.

        If pair is a JPY pair, treat shorthand as 2-decimal pips (e.g., 85 -> 0.85).
        Otherwise, treat shorthand as 4-decimal pips (e.g., 85 -> 0.0085).

        Uses the reference_price's big figure/handle if provided; otherwise returns None.
        """
        if reference_price is None:
            return None

        if pair in JPY_PAIRS if pair is not None else False:
            handle = math.floor(reference_price)
            return handle + (shorthand / 100.0)
        else:
            big_figure = math.floor(reference_price * 100.0) / 100.0
            return big_figure + (shorthand / 10000.0)

    def parse_size(self, text: str) -> Optional[float]:
        """Parse size expression like '50 yards' or '25 mio'.

        Args:
            text: Text containing size expression

        Returns:
            Size in base units (e.g., 50_000_000_000 for "50 yards")
        """
        match = self._size_pattern.search(text.lower())
        if match:
            amount = float(match.group(1))
            multiplier_text = match.group(2)

            if multiplier_text:
                multiplier = SIZE_MULTIPLIERS.get(multiplier_text.lower(), 1)
            else:
                # No multiplier specified - default depends on context
                # For FX, assume millions if no unit specified and number < 1000
                if amount < 1000:
                    multiplier = 1_000_000
                else:
                    multiplier = 1

            return amount * multiplier

        return None

    def parse_direction(self, text: str) -> tuple[Optional[OrderSide], float]:
        """Detect buy/sell direction from text.

        Args:
            text: Message text

        Returns:
            Tuple of (OrderSide or None, confidence 0.0-1.0)
        """
        text_lower = text.lower()

        # Sort signals by length (longest first) to match compound phrases before single words
        buy_signals_sorted = sorted(BUY_SIGNALS, key=len, reverse=True)
        sell_signals_sorted = sorted(SELL_SIGNALS, key=len, reverse=True)

        buy_count = sum(1 for signal in buy_signals_sorted if signal in text_lower)
        sell_count = sum(1 for signal in sell_signals_sorted if signal in text_lower)

        # Check for compound phrases first
        if "lift the offer" in text_lower or "take the offer" in text_lower:
            return OrderSide.BUY, 0.9
        if "hit the bid" in text_lower:
            return OrderSide.SELL, 0.9

        if buy_count > 0 and sell_count == 0:
            confidence = min(0.5 + (buy_count * 0.2), 1.0)
            return OrderSide.BUY, confidence
        elif sell_count > 0 and buy_count == 0:
            confidence = min(0.5 + (sell_count * 0.2), 1.0)
            return OrderSide.SELL, confidence
        elif buy_count > sell_count:
            # Mixed signals, go with majority but lower confidence
            return OrderSide.BUY, 0.4
        elif sell_count > buy_count:
            return OrderSide.SELL, 0.4

        return None, 0.0

    def parse_two_way_quote(self, text: str) -> Optional[QuoteResult]:
        """Parse two-way quote like '85/90' or 'bid 85 offer 90'.

        Args:
            text: Text containing quote

        Returns:
            QuoteResult with bid/ask, or None
        """
        # Try "85/90" format
        match = TWO_WAY_QUOTE_PATTERN.search(text)
        if match:
            bid_str = match.group(1)
            ask_str = match.group(2)
            bid = float(bid_str)
            ask = float(ask_str)

            # Handle shorthand ask price (e.g., "1.0850/55" -> bid=1.0850, ask=1.0855)
            # Shorthand is when: bid has decimal point AND ask is 2 digits without decimal
            if '.' in bid_str and '.' not in ask_str and len(ask_str) <= 2 and bid >= 1.0:
                # Ask is in shorthand - need to expand using bid as reference
                # Get the integer part and most of decimal from bid
                bid_formatted = f"{bid:.4f}"  # Format to 4 decimals
                # Extract everything except last 2 digits
                prefix = bid_formatted[:-2]  # e.g., "1.08" from "1.0850"
                # Append the ask shorthand
                ask_expanded = prefix + f"{int(ask):02d}"  # e.g., "1.08" + "55" = "1.0855"
                ask = float(ask_expanded)

            # If values < 1000, likely pips; otherwise full prices
            is_pips = bid < 1000 and ask < 1000
            return QuoteResult(bid=bid, ask=ask, is_pips=is_pips)

        # Try "bid X offer Y" format
        match = BID_OFFER_PATTERN.search(text)
        if match:
            bid = float(match.group(1))
            ask = float(match.group(2))
            is_pips = bid < 1000 and ask < 1000
            return QuoteResult(bid=bid, ask=ask, is_pips=is_pips)

        return None

    def parse_single_price(self, text: str) -> Optional[float]:
        """Extract a single price from text.

        Args:
            text: Text containing price

        Returns:
            Price as float, or None
        """
        # Match price patterns like "1.2585" or "85" or "at 1.2585"
        # Avoid matching sizes by looking for price context
        price_pattern = re.compile(
            r"(?:at|@|price|done|agreed)\s*(\d+(?:\.\d+)?)",
            re.IGNORECASE
        )
        match = price_pattern.search(text)
        if match:
            return float(match.group(1))

        # Fallback: find any decimal number that looks like a price
        decimal_pattern = re.compile(r"\b(\d\.\d{2,5})\b")
        match = decimal_pattern.search(text)
        if match:
            return float(match.group(1))

        return None

    def get_pip_value(self, pair: CurrencyPair) -> float:
        """Get pip value for a currency pair.

        Args:
            pair: Currency pair

        Returns:
            Pip value (0.0001 for most pairs, 0.01 for JPY pairs)
        """
        if pair in JPY_PAIRS:
            return 0.01
        return 0.0001

    def matches_rfq(self, text: str) -> list[str]:
        """Check if text matches RFQ patterns.

        Returns:
            List of matched pattern strings
        """
        return [p.pattern for p in self._rfq_patterns if p.search(text)]

    def matches_execute(self, text: str) -> list[str]:
        """Check if text matches execution patterns."""
        return [p.pattern for p in self._execute_patterns if p.search(text)]

    def matches_market(self, text: str) -> list[str]:
        """Check if text matches market order patterns."""
        return [p.pattern for p in self._market_patterns if p.search(text)]

    def matches_cancel(self, text: str) -> list[str]:
        """Check if text matches cancellation patterns."""
        return [p.pattern for p in self._cancel_patterns if p.search(text)]

    def matches_amend(self, text: str) -> list[str]:
        """Check if text matches amendment patterns."""
        return [p.pattern for p in self._amend_patterns if p.search(text)]
