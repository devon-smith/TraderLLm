#!/usr/bin/env python3
"""
End-to-end test of production FX trading system.

Tests:
1. Multi-message conversation parsing
2. OANDA live quote fetching
3. 2-tier NLP (rules + LLM)
4. Order staging and execution
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.nlp.hybrid_pipeline import create_hybrid_pipeline
from src.integrations.oanda_client import create_oanda_client
from src.orders.models import CurrencyPair, OrderSide
from src.config import get_config


async def test_multi_message_conversation():
    """Test complex multi-message conversation."""
    print("\n" + "=" * 80)
    print("TEST 1: Multi-Message Portfolio Manager Conversation")
    print("=" * 80)

    pipeline = create_hybrid_pipeline()

    # Simulate PM ↔ Trader conversation
    conversation_id = "pm_conversation_001"

    messages = [
        ("PM", "Hey, what's your market in cable?"),
        ("Trader", "1.2580/85"),  # This would be entered by you manually
        ("PM", "Can you do 50?"),
        ("Trader", "50 what - million or billion?"),
        ("PM", "Yards"),
        ("Trader", "Yes, 50 yards at 85"),
        ("PM", "Done"),
    ]

    for i, (sender, text) in enumerate(messages, 1):
        print(f"\n[Message {i}] {sender}: {text}")

        result = await pipeline.process_message(
            text=text,
            conversation_id=conversation_id,
            sender=sender,
        )

        print(f"  Intent: {result.intent.intent.value} ({result.intent.confidence:.2%})")
        print(f"  Tier Used: {getattr(result, 'tier_used', 'tier1')}")

        if result.entities.currency_pair:
            print(f"  Pair: {result.entities.currency_pair.value}")
        if result.entities.amount:
            print(f"  Amount: ${result.entities.amount:,.0f}")
        if result.entities.side:
            print(f"  Side: {result.entities.side.value}")
        if result.entities.price:
            print(f"  Price: {result.entities.price}")

        if hasattr(result, 'llm_reasoning') and result.llm_reasoning:
            print(f"  LLM Reasoning: {result.llm_reasoning[:100]}...")

        if result.recommended_action == "stage":
            print(f"  ✅ ORDER READY TO STAGE!")

    # Show statistics
    print("\n" + "-" * 80)
    print("Pipeline Statistics:")
    stats = pipeline.get_stats()
    for key, value in stats.items():
        if isinstance(value, float):
            if 'rate' in key:
                print(f"  {key}: {value:.2%}")
            elif 'cost' in key:
                print(f"  {key}: ${value:.4f}")
            else:
                print(f"  {key}: {value:.2f}")
        else:
            print(f"  {key}: {value}")


async def test_oanda_quotes():
    """Test fetching real quotes from OANDA."""
    print("\n" + "=" * 80)
    print("TEST 2: Real OANDA Market Data")
    print("=" * 80)

    config = get_config()

    if not config.features.enable_oanda_trading:
        print("❌ OANDA trading disabled in config")
        return

    try:
        client = create_oanda_client()

        # Test pairs
        test_pairs = [
            CurrencyPair.EURUSD,
            CurrencyPair.GBPUSD,
            CurrencyPair.USDJPY,
        ]

        for pair in test_pairs:
            print(f"\n{pair.value}:")
            quote = await client.get_quote(pair)

            print(f"  Bid: {quote.bid}")
            print(f"  Ask: {quote.ask}")
            print(f"  Spread: {quote.spread_pips} pips")
            print(f"  Quoted: {quote.timestamp}")

        # Get account summary
        print("\nAccount Summary:")
        account = await client.get_account_summary()
        print(f"  Balance: ${account['balance']:,.2f} {account['currency']}")
        print(f"  Margin Available: ${account['margin_available']:,.2f}")
        print(f"  Open Trades: {account['open_trade_count']}")
        print(f"  P&L: ${account['pl']:,.2f}")

    except Exception as e:
        print(f"❌ OANDA Error: {e}")
        print("\nMake sure you have:")
        print("1. Valid OANDA API key in .env")
        print("2. Valid account ID in .env")
        print("3. Internet connection")


async def test_simulated_trade():
    """Test simulated end-to-end trade flow."""
    print("\n" + "=" * 80)
    print("TEST 3: Simulated Trade Execution")
    print("=" * 80)

    pipeline = create_hybrid_pipeline()
    oanda = create_oanda_client()

    conversation_id = "trade_simulation_001"

    # Step 1: PM requests quote
    print("\n[1] PM: Can I get a price in 100 mio EUR/USD?")
    result = await pipeline.process_message(
        text="Can I get a price in 100 mio EUR/USD?",
        conversation_id=conversation_id,
        sender="PM_JohnDoe",
    )

    print(f"  Parsed: {result.entities.currency_pair.value if result.entities.currency_pair else 'N/A'}")
    print(f"  Amount: ${result.entities.amount:,.0f}" if result.entities.amount else "  Amount: N/A")

    # Step 2: Fetch live quote from OANDA
    if result.entities.currency_pair:
        print("\n[2] Fetching live quote from OANDA...")
        try:
            quote = await oanda.get_quote(result.entities.currency_pair)
            print(f"  Market: {quote.bid:.5f}/{quote.ask:.5f}")
            print(f"  Spread: {quote.spread_pips} pips")

            # Step 3: PM executes
            print(f"\n[3] PM: I'll buy at {quote.ask}")
            result = await pipeline.process_message(
                text=f"I'll buy at {quote.ask}",
                conversation_id=conversation_id,
                sender="PM_JohnDoe",
            )

            print(f"  Intent: {result.intent.intent.value}")
            print(f"  Confidence: {result.intent.confidence:.2%}")
            print(f"  Action: {result.recommended_action}")

            if result.recommended_action == "stage":
                print("\n  ✅ ORDER STAGED FOR CONFIRMATION")
                print(f"     Pair: {result.entities.currency_pair.value if result.entities.currency_pair else 'N/A'}")
                print(f"     Side: {result.entities.side.value if result.entities.side else 'N/A'}")
                print(f"     Amount: ${result.entities.amount:,.0f}" if result.entities.amount else "     Amount: N/A")
                print(f"     Price: {result.entities.price}")
                print(f"     Authority Level: {result.authority_level}")

                if result.authority_level >= 2:
                    print("\n  ⚠️  LEVEL 2: Requires human confirmation before execution")
                else:
                    print("\n  ⚠️  LEVEL 1: Requires manual review")

        except Exception as e:
            print(f"❌ Error: {e}")


async def test_ambiguous_resolution():
    """Test LLM's ability to resolve ambiguities."""
    print("\n" + "=" * 80)
    print("TEST 4: Ambiguity Resolution (LLM)")
    print("=" * 80)

    pipeline = create_hybrid_pipeline()
    conversation_id = "ambiguity_test_001"

    # Case 1: Ambiguous price "at 85"
    messages = [
        "What's your market in cable?",
        "I'll buy at 85",  # Ambiguous: 1.2585 or 0.85?
    ]

    for msg in messages:
        print(f"\nMessage: {msg}")
        result = await pipeline.process_message(
            text=msg,
            conversation_id=conversation_id,
            sender="PM",
        )

        print(f"  Intent: {result.intent.intent.value}")
        print(f"  Tier: {getattr(result, 'tier_used', 'tier1')}")

        if result.entities.price:
            print(f"  ✅ Resolved Price: {result.entities.price}")
            if hasattr(result, 'ambiguities_resolved'):
                print(f"  Ambiguities: {result.ambiguities_resolved}")


async def main():
    """Run all tests."""
    print("""
╔══════════════════════════════════════════════════════════════════════════════╗
║                                                                              ║
║                     TraderLLM End-to-End Test Suite                         ║
║                    Production FX Trading with 2-Tier NLP                    ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
    """)

    # Configuration check
    config = get_config()
    print("Configuration:")
    print(f"  OpenAI Model: {config.openai.model}")
    print(f"  OANDA Environment: {config.oanda.environment}")
    print(f"  LLM Fallback: {'Enabled' if config.features.enable_llm_fallback else 'Disabled'}")
    print(f"  OANDA Trading: {'Enabled' if config.features.enable_oanda_trading else 'Disabled'}")

    try:
        # Run tests
        await test_multi_message_conversation()
        await test_oanda_quotes()
        await test_simulated_trade()
        await test_ambiguous_resolution()

        print("\n" + "=" * 80)
        print("✅ All tests completed!")
        print("=" * 80)

    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
