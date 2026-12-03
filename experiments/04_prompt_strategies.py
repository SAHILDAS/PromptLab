"""Compare message structures for four prompting strategies with fixed fixtures."""

TASK = "The refund arrived late, but support was helpful."
INSTRUCTION = "Classify the review as positive, negative, or mixed. Return only the label."
EXAMPLES = [
    {"role": "user", "content": "The package arrived early and everything works."},
    {"role": "assistant", "content": "positive"},
    {"role": "user", "content": "Delivery was fast, but the item was broken."},
    {"role": "assistant", "content": "mixed"},
]
SCENARIOS = [
    ("Zero-shot", INSTRUCTION, [], "Mixed sentiment"),
    ("One-shot", INSTRUCTION, EXAMPLES[:2], "mixed"),
    ("Few-shot", INSTRUCTION, EXAMPLES, "mixed"),
    ("Role-based", f"You are a customer feedback analyst. {INSTRUCTION}", [], "mixed"),
]


def main() -> None:
    print("Simulated replies from fixed fixtures. Same review and mock model in each case.")
    for name, instruction, examples, reply in SCENARIOS:
        messages = [
            {"role": "system", "content": instruction},
            *examples,
            {"role": "user", "content": TASK},
        ]
        print(f"\n{name} ({len(examples) // 2} examples)")
        for message in messages:
            print(f"  {message['role']}: {message['content']}")
        print(f"  simulated reply: {reply!r}; exact match: {reply == 'mixed'}")


if __name__ == "__main__":
    main()
