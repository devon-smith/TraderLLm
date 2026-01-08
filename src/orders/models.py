"""Core data models for FX trading."""

from datetime import datetime
from enum import Enum
from typing import Literal, Optional, List, Any
from uuid import uuid4

from pydantic import BaseModel, Field


class CurrencyPair(str, Enum):
    """Supported FX currency pairs (majors and major crosses)."""

    # Majors (vs USD)
    EURUSD = "EURUSD"
    GBPUSD = "GBPUSD"
    USDJPY = "USDJPY"
    USDCHF = "USDCHF"
    AUDUSD = "AUDUSD"
    USDCAD = "USDCAD"
    NZDUSD = "NZDUSD"

    # Major crosses
    EURGBP = "EURGBP"
    EURJPY = "EURJPY"
    GBPJPY = "GBPJPY"
    EURCHF = "EURCHF"
    GBPCHF = "GBPCHF"
    AUDJPY = "AUDJPY"
    EURAUD = "EURAUD"
    GBPAUD = "GBPAUD"
    AUDNZD = "AUDNZD"
    NZDJPY = "NZDJPY"
    CADJPY = "CADJPY"
    CHFJPY = "CHFJPY"


class OrderSide(str, Enum):
    """Trade direction."""

    BUY = "BUY"
    SELL = "SELL"


class TradingIntent(str, Enum):
    """Classified intent of a trading message."""

    RFQ = "rfq"                      # Request for quote: "Price in 50 cable?"
    EXECUTE_AT_PRICE = "execute"     # Execute at price: "Done at 85"
    EXECUTE_MARKET = "market"        # Market order: "Lift the offer"
    CANCEL = "cancel"                # Cancel/pass: "Nothing done"
    AMEND = "amend"                  # Modify: "Make it 25 instead"
    CONFIRM = "confirm"              # Confirmation: "Confirming 50 at 1.2585"
    QUERY = "query"                  # Question: "What's the spread?"
    GREETING = "greeting"            # Social: "Hi", "Thanks"
    UNCLEAR = "unclear"              # Could not classify


class OrderStatus(str, Enum):
    """Order lifecycle status."""

    STAGED = "staged"                # Awaiting trader confirmation
    CONFIRMED = "confirmed"          # Trader approved, pending execution
    EXECUTING = "executing"          # Sent to execution venue
    EXECUTED = "executed"            # Fully filled
    PARTIALLY_FILLED = "partial"     # Partially executed
    CANCELLED = "cancelled"          # Cancelled before execution
    REJECTED = "rejected"            # Rejected by validation or venue
    FAILED = "failed"                # Execution failed


class ConversationPhase(str, Enum):
    """Current phase of a trading conversation."""

    IDLE = "idle"                    # No active trade discussion
    RFQ_RECEIVED = "rfq_received"    # Client requested quote
    QUOTE_SENT = "quote_sent"        # We sent a price
    AWAITING_DECISION = "awaiting"   # Waiting for client response
    EXECUTING = "executing"          # Trade being executed
    COMPLETED = "completed"          # Trade done
    CANCELLED = "cancelled"          # Trade cancelled


class FXTradeEntities(BaseModel):
    """Extracted entities from a trading message."""

    currency_pair: Optional[CurrencyPair] = None
    amount: Optional[float] = None           # Notional in base currency
    side: Optional[OrderSide] = None
    price: Optional[float] = None            # Single price (limit or execution)
    bid_price: Optional[float] = None        # Bid side of two-way quote
    ask_price: Optional[float] = None        # Ask side of two-way quote

    # Confidence per field (0.0 - 1.0)
    pair_confidence: float = 0.0
    amount_confidence: float = 0.0
    side_confidence: float = 0.0
    price_confidence: float = 0.0

    @property
    def is_complete_for_rfq(self) -> bool:
        """Check if we have enough for an RFQ."""
        return self.currency_pair is not None and self.amount is not None

    @property
    def is_complete_for_execution(self) -> bool:
        """Check if we have enough for order execution."""
        return all([
            self.currency_pair is not None,
            self.amount is not None,
            self.side is not None,
        ])

    @property
    def missing_fields(self) -> list[str]:
        """List fields needed for execution but not yet extracted."""
        missing = []
        if self.currency_pair is None:
            missing.append("currency_pair")
        if self.amount is None:
            missing.append("amount")
        if self.side is None:
            missing.append("side")
        return missing


class FXSpotOrder(BaseModel):
    """FX Spot order details."""

    currency_pair: CurrencyPair
    side: OrderSide
    amount: float = Field(gt=0, description="Notional amount in base currency")
    price: Optional[float] = Field(default=None, description="Limit price (None for market)")

    def __str__(self) -> str:
        price_str = f" @ {self.price}" if self.price else " @ MKT"
        return f"{self.side.value} {self.amount:,.0f} {self.currency_pair.value}{price_str}"


class StagedOrder(BaseModel):
    """Order staged for trader confirmation."""

    # Identifiers
    order_id: str = Field(default_factory=lambda: str(uuid4()))
    conversation_id: str

    # Client info
    client_name: str
    client_firm: Optional[str] = None

    # Order details
    order: FXSpotOrder

    # NLP metadata
    confidence_score: float = Field(ge=0.0, le=1.0)
    authority_level: Literal[1, 2, 3]
    raw_message: str

    # Status tracking
    status: OrderStatus = OrderStatus.STAGED
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    # Execution details (populated after execution)
    executed_price: Optional[float] = None
    executed_at: Optional[datetime] = None
    execution_venue: Optional[str] = None

    def confirm(self) -> None:
        """Mark order as confirmed by trader."""
        self.status = OrderStatus.CONFIRMED
        self.updated_at = datetime.now()

    def reject(self) -> None:
        """Mark order as rejected by trader."""
        self.status = OrderStatus.REJECTED
        self.updated_at = datetime.now()

    def execute(self, price: float, venue: str = "MOCK") -> None:
        """Mark order as executed."""
        self.status = OrderStatus.EXECUTED
        self.executed_price = price
        self.executed_at = datetime.now()
        self.execution_venue = venue
        self.updated_at = datetime.now()


class IntentResult(BaseModel):
    """Result of intent classification."""

    intent: TradingIntent
    confidence: float = Field(ge=0.0, le=1.0)
    matched_patterns: list[str] = Field(default_factory=list)
    alternatives: list[tuple[TradingIntent, float]] = Field(default_factory=list)


class ParseResult(BaseModel):
    """Complete result of NLP parsing."""

    # Input
    raw_message: str
    normalized_message: str

    # Classification
    intent: IntentResult
    entities: FXTradeEntities

    # Decision
    authority_level: Literal[1, 2, 3]
    recommended_action: Literal["stage", "clarify", "ignore", "wait"]
    clarification_needed: Optional[str] = None

    # If staging
    staged_order: Optional[FXSpotOrder] = None

    # Metadata
    parse_time_ms: float = 0.0
    conversation_state: Optional[Any] = None  # ConversationState (avoid circular import)

    # Hybrid pipeline metadata (optional)
    tier_used: Optional[str] = None  # "tier1_rules", "tier2_llm", etc.
    llm_reasoning: Optional[str] = None
    ambiguities_resolved: Optional[List[str]] = None
    tier1_confidence: Optional[float] = None
    tier2_confidence: Optional[float] = None

    @property
    def overall_confidence(self) -> float:
        """Combined confidence score."""
        entity_scores = [
            self.entities.pair_confidence,
            self.entities.amount_confidence,
            self.entities.side_confidence,
        ]
        valid_scores = [s for s in entity_scores if s > 0]

        if not valid_scores:
            return self.intent.confidence * 0.5

        entity_avg = sum(valid_scores) / len(valid_scores)
        return (self.intent.confidence * 0.4) + (entity_avg * 0.6)


class ChatMessage(BaseModel):
    """A message in a trading conversation."""

    message_id: str = Field(default_factory=lambda: str(uuid4()))
    conversation_id: str
    sender: str
    sender_firm: Optional[str] = None
    content: str
    timestamp: datetime = Field(default_factory=datetime.now)
    is_from_client: bool = True

    # NLP results (populated after parsing)
    parse_result: Optional[ParseResult] = None
