"""Configuration management for TraderLLM."""

from dataclasses import dataclass, field
from typing import Optional
import os


@dataclass
class NLPConfig:
    """NLP pipeline configuration."""

    # Confidence thresholds
    level_2_threshold: float = 0.70
    level_3_threshold: float = 0.95

    # Quote validity
    quote_validity_seconds: int = 30


@dataclass
class OrderConfig:
    """Order management configuration."""

    # Size limits
    max_trade_size: float = 500_000_000
    min_trade_size: float = 10_000
    level_3_max_size: float = 10_000_000

    # Timeout
    order_timeout_seconds: int = 300


@dataclass
class ServerConfig:
    """Dashboard server configuration."""

    host: str = "127.0.0.1"
    port: int = 8000
    debug: bool = False


@dataclass
class Config:
    """Main configuration container."""

    nlp: NLPConfig = field(default_factory=NLPConfig)
    orders: OrderConfig = field(default_factory=OrderConfig)
    server: ServerConfig = field(default_factory=ServerConfig)


def load_config() -> Config:
    """Load configuration from environment or defaults."""
    return Config(
        nlp=NLPConfig(
            level_2_threshold=float(os.getenv("LEVEL_2_THRESHOLD", "0.70")),
            level_3_threshold=float(os.getenv("LEVEL_3_THRESHOLD", "0.95")),
            quote_validity_seconds=int(os.getenv("QUOTE_VALIDITY_SECONDS", "30")),
        ),
        orders=OrderConfig(
            max_trade_size=float(os.getenv("MAX_TRADE_SIZE", "500000000")),
            min_trade_size=float(os.getenv("MIN_TRADE_SIZE", "10000")),
            level_3_max_size=float(os.getenv("LEVEL_3_MAX_SIZE", "10000000")),
            order_timeout_seconds=int(os.getenv("ORDER_TIMEOUT_SECONDS", "300")),
        ),
        server=ServerConfig(
            host=os.getenv("SERVER_HOST", "127.0.0.1"),
            port=int(os.getenv("SERVER_PORT", "8000")),
            debug=os.getenv("DEBUG", "false").lower() == "true",
        ),
    )


# Global config instance
_config: Optional[Config] = None


def get_config() -> Config:
    """Get the global configuration instance."""
    global _config
    if _config is None:
        _config = load_config()
    return _config
