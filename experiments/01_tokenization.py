"""Show the tokens and IDs of a reversible UTF-8 byte tokenizer."""

SAMPLES = ("Hello, world!", "Hola, mundo!", "你好，世界！", "নমস্কার বিশ্ব!")


def main() -> None:
    print("UTF-8 byte tokenizer demo (one token per byte)")
    for sample in SAMPLES:
        token_ids = list(sample.encode("utf-8"))
        tokens = [f"{token_id:02x}" for token_id in token_ids]
        assert bytes(token_ids).decode("utf-8") == sample
        print(f"{sample!r}: {len(token_ids)} tokens")
        print(f"  tokens (hex bytes): {tokens}")
        print(f"  token IDs: {token_ids}")


if __name__ == "__main__":
    main()
