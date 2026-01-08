"""Configuration management for TraderLLM."""

import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field
from dotenv import load_dotenv


# Load environment variables
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(env_path)


class OpenAIConfig(BaseModel):
    """OpenAI API configuration."""

    api_key: str = Field(..., description="OpenAI API key")
    model: str = Field(default="gpt-4-turbo-preview", description="Model to use")
    max_tokens: int = Field(default=500, description="Max tokens in response")
    temperature: float = Field(default=0.0, description="Temperature (0=deterministic)")


class OANDAConfig(BaseModel):
    """OANDA API configuration."""

    api_key: str = Field(..., description="OANDA API token")
    account_id: str = Field(..., description="OANDA account ID")
    environment: str = Field(default="practice", description="practice or live")
    base_url: str = Field(default="", description="Auto-set based on environment")

    def __init__(self, **data):
        super().__init__(**data)
        # Set base URL based on environment
        if self.environment == "live":
            self.base_url = "https://api-fxtrade.oanda.com"
        else:
            self.base_url = "https://api-fxpractice.oanda.com"


class TradingConfig(BaseModel):
    """Trading system configuration."""

    max_trade_size_usd: float = Field(default=1_000_000, description="Max trade size")
    confidence_threshold_auto: float = Field(default=0.95, description="Level 3")
    confidence_threshold_confirm: float = Field(default=0.70, description="Level 2")
    quote_validity_seconds: int = Field(default=15, description="Quote TTL")


class FeatureFlags(BaseModel):
    """Feature flags for gradual rollout."""

    enable_llm_fallback: bool = Field(default=True)
    enable_oanda_trading: bool = Field(default=True)
    enable_auto_execution: bool = Field(default=False)


class Config(BaseModel):
    """Main application configuration."""

    openai: OpenAIConfig
    oanda: OANDAConfig
    trading: TradingConfig
    features: FeatureFlags

    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables."""
        return cls(
            openai=OpenAIConfig(
                api_key=os.getenv("OPENAI_API_KEY", ""),
                model=os.getenv("LLM_MODEL", "gpt-4-turbo-preview"),
                max_tokens=int(os.getenv("LLM_MAX_TOKENS", "500")),
                temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
            ),
            oanda=OANDAConfig(
                api_key=os.getenv("OANDA_API_KEY", ""),
                account_id=os.getenv("OANDA_ACCOUNT_ID", ""),
                environment=os.getenv("OANDA_ENVIRONMENT", "practice"),
            ),
            trading=TradingConfig(
                max_trade_size_usd=float(os.getenv("MAX_TRADE_SIZE_USD", "1000000")),
                confidence_threshold_auto=float(
                    os.getenv("CONFIDENCE_THRESHOLD_AUTO", "0.95")
                ),
                confidence_threshold_confirm=float(
                    os.getenv("CONFIDENCE_THRESHOLD_CONFIRM", "0.70")
                ),
                quote_validity_seconds=int(os.getenv("QUOTE_VALIDITY_SECONDS", "15")),
            ),
            features=FeatureFlags(
                enable_llm_fallback=os.getenv("ENABLE_LLM_FALLBACK", "true").lower()
                == "true",
                enable_oanda_trading=os.getenv("ENABLE_OANDA_TRADING", "true").lower()
                == "true",
                enable_auto_execution=os.getenv("ENABLE_AUTO_EXECUTION", "false").lower()
                == "true",
            ),
        )


# Global config instance
_config: Optional[Config] = None


def get_config() -> Config:
    """Get global configuration instance."""
    global _config
    if _config is None:
        _config = Config.from_env()
    return _config


def reload_config():
    """Reload configuration from environment."""
    global _config
    _config = Config.from_env()
    return _config
