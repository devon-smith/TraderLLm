#!/usr/bin/env python3
"""CLI tool for generating synthetic FX trading conversations."""

import argparse
import json
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.data.synthetic_generator import create_generator


def main():
    """Generate synthetic trading conversations."""
    parser = argparse.ArgumentParser(
        description="Generate synthetic FX trading conversations"
    )
    parser.add_argument(
        "-n",
        "--num-conversations",
        type=int,
        default=100,
        help="Number of conversations to generate (default: 100)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("synthetic_data.json"),
        help="Output file path (default: synthetic_data.json)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducibility",
    )
    parser.add_argument(
        "--format",
        choices=["json", "jsonl", "text"],
        default="json",
        help="Output format (default: json)",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON output",
    )
    parser.add_argument(
        "--template",
        type=str,
        default=None,
        help="Generate only specific template (e.g., rfq_execute)",
    )

    args = parser.parse_args()

    # Create generator
    generator = create_generator(seed=args.seed)

    print(f"Generating {args.num_conversations} conversations...")

    # Generate dataset
    if args.template:
        # Generate only specific template
        dataset = [
            generator.generate_conversation(template_name=args.template)
            for _ in range(args.num_conversations)
        ]
    else:
        # Generate diverse dataset
        dataset = generator.generate_dataset(
            num_conversations=args.num_conversations,
            include_all_pairs=True,
            include_all_templates=True,
        )

    print(f"Generated {len(dataset)} conversations")

    # Convert to serializable format
    data = []
    for conv in dataset:
        conv_data = {
            "conversation_id": conv[0].conversation_id,
            "messages": [
                {
                    "content": msg.content,
                    "sender": msg.sender,
                    "timestamp": msg.timestamp.isoformat(),
                    "is_from_client": msg.is_from_client,
                }
                for msg in conv
            ],
        }
        data.append(conv_data)

    # Write output
    args.output.parent.mkdir(parents=True, exist_ok=True)

    if args.format == "json":
        # Single JSON file
        with open(args.output, "w") as f:
            if args.pretty:
                json.dump(data, f, indent=2)
            else:
                json.dump(data, f)
        print(f"Written to {args.output}")

    elif args.format == "jsonl":
        # JSON lines format
        with open(args.output, "w") as f:
            for conv in data:
                f.write(json.dumps(conv) + "\n")
        print(f"Written {len(data)} lines to {args.output}")

    elif args.format == "text":
        # Human-readable text format
        with open(args.output, "w") as f:
            for i, conv in enumerate(data, 1):
                f.write(f"=== Conversation {i}: {conv['conversation_id']} ===\n")
                for msg in conv["messages"]:
                    f.write(f"[{msg['timestamp']}] {msg['sender']}: {msg['content']}\n")
                f.write("\n")
        print(f"Written to {args.output}")

    # Print statistics
    print("\nDataset Statistics:")
    print(f"  Total conversations: {len(data)}")
    print(f"  Total messages: {sum(len(c['messages']) for c in data)}")
    print(f"  Avg messages per conversation: {sum(len(c['messages']) for c in data) / len(data):.1f}")

    # Template distribution
    template_dist = {}
    for conv in data:
        # Infer template from message count and patterns
        num_msgs = len(conv["messages"])
        if num_msgs == 1:
            template_dist["direct_execute"] = template_dist.get("direct_execute", 0) + 1
        elif num_msgs == 3:
            if "cancel" in conv["messages"][-1]["content"].lower() or "nothing" in conv["messages"][-1]["content"].lower():
                template_dist["rfq_cancel"] = template_dist.get("rfq_cancel", 0) + 1
            elif "lift" in conv["messages"][-1]["content"].lower() or "hit" in conv["messages"][-1]["content"].lower():
                template_dist["market_order"] = template_dist.get("market_order", 0) + 1
            else:
                template_dist["rfq_execute"] = template_dist.get("rfq_execute", 0) + 1
        elif num_msgs == 4:
            template_dist["accumulation"] = template_dist.get("accumulation", 0) + 1
        elif num_msgs == 5:
            template_dist["amend_size"] = template_dist.get("amend_size", 0) + 1

    print("\nTemplate Distribution:")
    for template, count in sorted(template_dist.items()):
        print(f"  {template}: {count}")


if __name__ == "__main__":
    main()
