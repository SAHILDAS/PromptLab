"""Explore temperature and nucleus (top-p) sampling with toy logits."""

from collections import Counter
from math import exp
from random import Random


def softmax(logits: list[float], temperature: float) -> list[float]:
    if temperature <= 0:
        raise ValueError("Temperature must be positive for softmax.")
    peak = max(logits)
    weights = [exp((logit - peak) / temperature) for logit in logits]
    total = sum(weights)
    return [weight / total for weight in weights]


def top_p(probabilities: list[float], threshold: float) -> list[float]:
    if not 0 < threshold <= 1:
        raise ValueError("Top-p must be in (0, 1].")
    if threshold == 1:
        return probabilities.copy()
    kept = [0.0] * len(probabilities)
    mass = 0.0
    for index in sorted(range(len(probabilities)), key=probabilities.__getitem__, reverse=True):
        kept[index] = probabilities[index]
        mass += probabilities[index]
        if mass >= threshold:
            break
    return [probability / mass for probability in kept]


def main() -> None:
    tokens = ["cat", "dog", "fox", "owl"]
    logits = [3.0, 2.0, 1.0, 0.0]
    print(f"Simulated logits: {dict(zip(tokens, logits))}")
    for temperature, threshold in [(0.5, 1.0), (1.0, 1.0), (2.0, 1.0), (1.0, 0.8)]:
        probabilities = top_p(softmax(logits, temperature), threshold)
        draws = Random(42).choices(tokens, weights=probabilities, k=1000)
        print(f"Temperature {temperature}, top-p {threshold}")
        print("  probabilities:", dict(zip(tokens, map(lambda value: round(value, 3), probabilities))))
        print("  sample counts:", dict(Counter(draws)))


if __name__ == "__main__":
    main()
