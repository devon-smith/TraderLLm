"""Main entry point for TraderLLM."""
def demo_otc():
    """Demo OTC quote creation, state update, and server-side quote announce."""
    from src.nlp.pipeline import create_pipeline
    from src.orders.otc_client import OtcClient

    print("=" * 60)
    print("OTC Quote + Server-side Rendering Demo")
    print("=" * 60)

    pipeline = create_pipeline()
    conversation_id = "otc_demo_1"

    # Choose a default pair and notional
    pair = "EURUSD"
    notional = 5_000_000

    # Create a fresh quote from the mock OTC provider
    otc = OtcClient()
    quote = otc.create_quote(pair=pair, notional=notional, client_account="demo-otc", ttl_seconds=15)

    # Update conversation state with quote prices and meta
    pipeline.set_quote(conversation_id, bid=quote.bid, ask=quote.ask)
    state = pipeline.get_conversation_state(conversation_id)
    if state:
        state.currency_pair = state.currency_pair or None  # leave as-is if set elsewhere
        state.quote_id = quote.quote_id
        state.quote_version = quote.quote_version

    # Call server-side quote announce endpoint to render price text safely
    import urllib.request, json as _json
    payload = _json.dumps({"conversation_id": conversation_id}).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8000/v1/messages/quote_announce",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
            print("Server-rendered quote message:")
            print("  ", data.get("text"))
            print("  Fresh:", data.get("fresh"), "Age(s):", data.get("quote_age_seconds"))
    except Exception as e:
        print("Failed to call quote_announce (ensure server is running):", e)

    print("\n" + "=" * 60)


import argparse
import asyncio
from datetime import datetime
from typing import Optional


def demo_pipeline():
    """Run a demo of the NLP pipeline."""
    from src.nlp.pipeline import create_pipeline

    print("=" * 60)
    print("TraderLLM NLP Pipeline Demo")
    print("=" * 60)

    pipeline = create_pipeline()
    conversation_id = "demo_conv_1"

    # Demo messages
    demo_messages = [
        "Can I get a price in 50 yards cable?",
        "Done at 85. I'll take it.",
    ]

    print("\nProcessing demo messages...")
    print("-" * 60)

    for msg in demo_messages:
        print(f"\n[Client]: {msg}")

        result = pipeline.process_text(
            text=msg,
            conversation_id=conversation_id,
            sender="ClientA",
            sender_firm="HedgeFundX",
        )

        print(f"  Intent: {result.intent.intent.value} ({result.intent.confidence:.0%})")
        print(f"  Entities:")
        if result.entities.currency_pair:
            print(f"    - Pair: {result.entities.currency_pair.value}")
        if result.entities.amount:
            print(f"    - Amount: {result.entities.amount:,.0f}")
        if result.entities.side:
            print(f"    - Side: {result.entities.side.value}")
        if result.entities.price:
            print(f"    - Price: {result.entities.price}")

        print(f"  Action: {result.recommended_action}")
        print(f"  Authority Level: {result.authority_level}")
        print(f"  Parse Time: {result.parse_time_ms:.2f}ms")

        if result.staged_order:
            print(f"  Staged Order: {result.staged_order}")

        if result.clarification_needed:
            print(f"  Clarification: {result.clarification_needed}")

        # Simulate setting a quote after RFQ
        if result.intent.intent.value == "rfq":
            print("\n  [Trader sets quote: 85/90]")
            pipeline.set_quote(conversation_id, 85, 90)

    print("\n" + "=" * 60)


def demo_lexicon():
    """Demo the FX lexicon."""
    from src.nlp.fx_lexicon import FXLexicon

    print("=" * 60)
    print("FX Lexicon Demo")
    print("=" * 60)

    lexicon = FXLexicon()

    # Test pair normalization
    test_pairs = ["cable", "fiber", "aussie", "EUR/USD", "guppy"]
    print("\nPair Normalization:")
    for alias in test_pairs:
        pair = lexicon.normalize_pair(alias)
        print(f"  {alias} -> {pair.value if pair else 'None'}")

    # Test size parsing
    test_sizes = ["50 yards", "25 mio", "100m", "5 bucks", "10k"]
    print("\nSize Parsing:")
    for size_str in test_sizes:
        size = lexicon.parse_size(size_str)
        print(f"  {size_str} -> {size:,.0f}" if size else f"  {size_str} -> None")

    # Test direction
    test_directions = ["I'll buy", "hit the bid", "lift the offer", "I'm a seller"]
    print("\nDirection Detection:")
    for text in test_directions:
        side, conf = lexicon.parse_direction(text)
        print(f"  {text} -> {side.value if side else 'None'} ({conf:.0%})")

    print("\n" + "=" * 60)


def run_server():
    """Run the FastAPI dashboard server."""
    from src.dashboard.app import run_server as start_server
    print("Starting TraderLLM Dashboard...")
    print("API docs available at http://127.0.0.1:8000/docs")
    start_server()


def interactive_mode():
    """Run interactive REPL for testing."""
    from src.nlp.pipeline import create_pipeline

    print("=" * 60)
    print("TraderLLM Interactive Mode")
    print("Type 'quit' to exit, 'reset' to start new conversation")
    print("=" * 60)

    pipeline = create_pipeline()
    conversation_id = f"interactive_{datetime.now().strftime('%H%M%S')}"

    while True:
        try:
            user_input = input("\n[You]: ").strip()

            if user_input.lower() == "quit":
                break
            elif user_input.lower() == "reset":
                conversation_id = f"interactive_{datetime.now().strftime('%H%M%S')}"
                print("  [New conversation started]")
                continue
            elif user_input.lower() == "quote":
                try:
                    bid = float(input("  Bid: "))
                    ask = float(input("  Ask: "))
                    pipeline.set_quote(conversation_id, bid, ask)
                    print(f"  [Quote set: {bid}/{ask}]")
                except ValueError:
                    print("  [Invalid quote values]")
                continue
            elif not user_input:
                continue

            result = pipeline.process_text(
                text=user_input,
                conversation_id=conversation_id,
                sender="interactive_user",
            )

            print(f"\n  Intent: {result.intent.intent.value} ({result.intent.confidence:.0%})")

            if result.entities.currency_pair:
                print(f"  Pair: {result.entities.currency_pair.value}")
            if result.entities.amount:
                print(f"  Amount: {result.entities.amount:,.0f}")
            if result.entities.side:
                print(f"  Side: {result.entities.side.value}")

            print(f"  Action: {result.recommended_action} (Level {result.authority_level})")

            if result.staged_order:
                print(f"  Order: {result.staged_order}")

            if result.clarification_needed:
                print(f"  Clarification: {result.clarification_needed}")

        except KeyboardInterrupt:
            print("\n\nExiting...")
            break
        except Exception as e:
            print(f"  Error: {e}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="TraderLLM - NLP-powered FX trading assistant"
    )
    parser.add_argument(
        "command",
        choices=["server", "demo", "lexicon", "interactive", "demo-otc"],
        default="demo",
        nargs="?",
        help="Command to run (default: demo)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Server host (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Server port (default: 8000)",
    )

    args = parser.parse_args()

    if args.command == "server":
        run_server()
    elif args.command == "demo":
        demo_pipeline()
    elif args.command == "lexicon":
        demo_lexicon()
    elif args.command == "interactive":
        interactive_mode()
    elif args.command == "demo-otc":
        demo_otc()


if __name__ == "__main__":
    main()
