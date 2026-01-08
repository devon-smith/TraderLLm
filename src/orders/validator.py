"""Order validation - pre-flight checks before execution."""

from dataclasses import dataclass, field
from typing import Optional

from src.orders.models import CurrencyPair, FXSpotOrder, StagedOrder


@dataclass
class ValidationResult:
    """Result of order validation."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    requires_override: bool = False


@dataclass
class LimitsConfig:
    """Configuration for order limits."""

    # Per-trade size limits (in base currency)
    max_trade_size: float = 500_000_000  # 500M default max
    min_trade_size: float = 10_000       # 10K minimum

    # Per-trade limits by pair (overrides default)
    pair_limits: dict[CurrencyPair, float] = field(default_factory=dict)

    # Allowed pairs (empty = all allowed)
    allowed_pairs: set[CurrencyPair] = field(default_factory=set)

    # Blocked pairs
    blocked_pairs: set[CurrencyPair] = field(default_factory=set)

    # Warning thresholds
    large_trade_warning: float = 100_000_000  # Warn for trades > 100M


class OrderValidator:
    """Validates orders before staging or execution."""

    def __init__(self, config: Optional[LimitsConfig] = None):
        """Initialize validator with configuration.

        Args:
            config: Limits configuration. Uses defaults if None.
        """
        self.config = config or LimitsConfig()

    def validate(self, order: StagedOrder) -> ValidationResult:
        """Validate a staged order.

        Runs all validation checks and returns combined result.

        Args:
            order: Staged order to validate

        Returns:
            ValidationResult with errors and warnings
        """
        result = ValidationResult(is_valid=True)

        # Run all checks
        self._check_size_limits(order.order, result)
        self._check_pair_allowed(order.order, result)
        self._check_price_sanity(order.order, result)
        self._check_confidence(order, result)

        # Any errors = invalid
        result.is_valid = len(result.errors) == 0

        # Warnings trigger override requirement
        result.requires_override = len(result.warnings) > 0

        return result

    def validate_order(self, order: FXSpotOrder) -> ValidationResult:
        """Validate an FX order directly (without staged wrapper).

        Args:
            order: FX spot order to validate

        Returns:
            ValidationResult
        """
        result = ValidationResult(is_valid=True)

        self._check_size_limits(order, result)
        self._check_pair_allowed(order, result)
        self._check_price_sanity(order, result)

        result.is_valid = len(result.errors) == 0
        result.requires_override = len(result.warnings) > 0

        return result

    def _check_size_limits(self, order: FXSpotOrder, result: ValidationResult) -> None:
        """Check order size against limits."""
        amount = order.amount
        pair = order.currency_pair

        # Minimum size
        if amount < self.config.min_trade_size:
            result.errors.append(
                f"Trade size {amount:,.0f} below minimum {self.config.min_trade_size:,.0f}"
            )

        # Maximum size (check pair-specific first, then default)
        max_size = self.config.pair_limits.get(pair, self.config.max_trade_size)

        if amount > max_size:
            result.errors.append(
                f"Trade size {amount:,.0f} exceeds maximum {max_size:,.0f} for {pair.value}"
            )

        # Warning for large trades
        if amount > self.config.large_trade_warning:
            result.warnings.append(
                f"Large trade: {amount:,.0f} {pair.value} (>{self.config.large_trade_warning:,.0f})"
            )

    def _check_pair_allowed(self, order: FXSpotOrder, result: ValidationResult) -> None:
        """Check if currency pair is allowed."""
        pair = order.currency_pair

        # Check blocked list
        if pair in self.config.blocked_pairs:
            result.errors.append(f"Trading in {pair.value} is blocked")
            return

        # Check allowed list (if specified)
        if self.config.allowed_pairs and pair not in self.config.allowed_pairs:
            result.errors.append(f"{pair.value} is not in allowed pairs list")

    def _check_price_sanity(self, order: FXSpotOrder, result: ValidationResult) -> None:
        """Check if price looks reasonable."""
        if order.price is None:
            return  # Market order, no price to check

        price = order.price
        pair = order.currency_pair

        # Basic sanity checks based on pair
        # These are very rough bounds - real implementation would use market data

        pair_ranges = {
            CurrencyPair.EURUSD: (0.8, 1.5),
            CurrencyPair.GBPUSD: (1.0, 2.0),
            CurrencyPair.USDJPY: (80, 200),
            CurrencyPair.USDCHF: (0.7, 1.3),
            CurrencyPair.AUDUSD: (0.5, 1.0),
            CurrencyPair.USDCAD: (1.0, 1.6),
            CurrencyPair.NZDUSD: (0.4, 0.9),
        }

        if pair in pair_ranges:
            min_price, max_price = pair_ranges[pair]
            if price < min_price or price > max_price:
                result.warnings.append(
                    f"Price {price} for {pair.value} outside typical range "
                    f"({min_price}-{max_price})"
                )

    def _check_confidence(self, staged: StagedOrder, result: ValidationResult) -> None:
        """Check confidence score for warnings."""
        if staged.confidence_score < 0.7:
            result.warnings.append(
                f"Low confidence score: {staged.confidence_score:.0%}"
            )

        if staged.authority_level == 1:
            result.warnings.append("Authority level 1 - manual review recommended")


def create_validator(config: Optional[LimitsConfig] = None) -> OrderValidator:
    """Factory function to create an OrderValidator."""
    return OrderValidator(config)


def create_default_limits() -> LimitsConfig:
    """Create default limits configuration for FX spot."""
    return LimitsConfig(
        max_trade_size=500_000_000,
        min_trade_size=10_000,
        large_trade_warning=100_000_000,
    )
