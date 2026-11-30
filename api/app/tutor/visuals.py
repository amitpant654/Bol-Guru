"""Deterministic diagrams of fractions explicitly present in the served prompt.

No answer keys, external images, or model-generated material are used.
"""

import re
from typing import TypedDict


class FractionPart(TypedDict):
    numerator: int
    denominator: int


class FractionVisual(TypedDict):
    fractions: list[FractionPart]
    caption: str


def fraction_visual(text: str, locale: str) -> FractionVisual | None:
    parts: list[FractionPart] = []
    for match in re.finditer(r"(?<![\w/.-])(\d+)\s*/\s*(\d+)(?![\w/])", text):
        numerator, denominator = map(int, match.groups())
        if 0 <= numerator <= denominator and 1 <= denominator <= 24:
            part = FractionPart(numerator=numerator, denominator=denominator)
            if part not in parts:
                parts.append(part)
        if len(parts) == 4:
            break
    if not parts:
        return None
    descriptions = [
        (
            f"{p['numerator']}/{p['denominator']}: "
            f"{p['denominator']} बराबर हिस्सों में से {p['numerator']} रंगे हैं।"
        )
        if locale == "hi-IN"
        else (
            f"{p['numerator']}/{p['denominator']}: "
            f"{p['numerator']} of {p['denominator']} equal pieces are shaded."
        )
        for p in parts
    ]
    intro = (
        "हर पट्टी एक बराबर पूरा है।"
        if locale == "hi-IN"
        else "Each bar represents one whole of the same size."
    )
    return FractionVisual(fractions=parts, caption=" ".join([intro, *descriptions]))
