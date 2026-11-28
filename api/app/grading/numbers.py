"""Deterministic number and fraction parsing for en, hi and Hinglish (LANG-06, ENG-03 tier 1).

All vocabulary comes from the language packs (`number_words`, `cardinals`, `denominators`,
`phrases`). Packs are merged, because children code-switch mid-sentence (LANG-01).

The parser never guesses: anything it cannot read one way only is `needs_confirmation`.
A single fraction keeps its *unreduced* form ("two sixths" -> 2/6), so authored
misconception answers like "2/6" can be matched even though 2/6 == 1/3.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal

Status = Literal["value", "needs_confirmation", "none"]
Intent = Literal["stop", "test", "hint", "repeat"]
INTENT_PRIORITY: tuple[Intent, ...] = ("stop", "test", "hint", "repeat")

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_PUNCT = re.compile(r"[,.?!;:\"()\[\]।॥…]")
_DECIMAL = re.compile(r"^\d+\.\d+$")
_ORDINAL_LIKE = re.compile(r"^[a-z]+ths?$")  # "thirtieths": a part-size word we don't know


def _frac(text: str) -> Fraction:
    return Fraction(text)


def normalize(text: str) -> list[str]:
    """Lowercase, NFC, Devanagari digits -> ASCII, hyphens to spaces, '/' and '+' split out."""
    s = unicodedata.normalize("NFC", text).lower().translate(_DEVANAGARI_DIGITS)
    s = re.sub(r"(\d)\.(\d)", r"\1<dot>\2", s)  # keep decimal points through punctuation removal
    s = _PUNCT.sub(" ", s).replace("<dot>", ".")
    s = re.sub(r"[-–—_]", " ", s)
    s = re.sub(r"([/+])", r" \1 ", s)
    return s.split()


@dataclass
class Lexicon:
    """Phrase table built from one or more language packs (their `data` documents)."""

    values: dict[str, Fraction] = field(default_factory=dict)
    modifiers: dict[str, dict[str, Any]] = field(default_factory=dict)
    cardinals: dict[str, int] = field(default_factory=dict)
    denominators: dict[str, int] = field(default_factory=dict)
    phrases: dict[str, set[str]] = field(default_factory=dict)
    language_requests: dict[str, set[str]] = field(default_factory=dict)  # target locale -> phrases
    option_ordinals: dict[int, set[str]] = field(default_factory=dict)  # option number -> phrases
    max_len: int = 1

    @classmethod
    def from_packs(cls, packs: Iterable[dict[str, Any]]) -> Lexicon:
        lex = cls()
        for pack in packs:
            if pack.get("status") != "supported":
                continue
            for word in pack.get("number_words", []):
                for form in word["forms"]:
                    key = " ".join(normalize(form))
                    if word["kind"] == "value":
                        lex.values[key] = _frac(word["value"])
                    else:
                        lex.modifiers[key] = word
            for w, n in pack.get("cardinals", {}).items():
                lex.cardinals[" ".join(normalize(w))] = int(n)
            for w, n in pack.get("denominators", {}).items():
                lex.denominators[" ".join(normalize(w))] = int(n)
            phrases = pack.get("phrases", {})
            for target, forms in (phrases.get("language_requests") or {}).items():
                lex.language_requests.setdefault(target, set()).update(
                    " ".join(normalize(f)) for f in forms
                )
            for number, forms in (phrases.get("option_ordinals") or {}).items():
                lex.option_ordinals.setdefault(int(number), set()).update(
                    " ".join(normalize(f)) for f in forms
                )
            for kind, forms in phrases.items():
                if kind in ("stopwords", "language_requests", "option_ordinals"):
                    continue  # not parser vocabulary
                bucket = lex.phrases.setdefault(kind, set())
                bucket.update(" ".join(normalize(f)) for f in forms)
        every = [*lex.values, *lex.modifiers, *lex.cardinals, *lex.denominators]
        every += [p for ps in lex.phrases.values() for p in ps]
        lex.max_len = max((len(p.split()) for p in every), default=1)
        return lex


# ---------------------------------------------------------------- tokens -> symbols


@dataclass
class Sym:
    kind: Literal["num", "den", "val", "mod", "sep", "rsep", "plus", "one", "unknown_part"]
    num: int = 0
    val: Fraction = Fraction(0)
    raw: str = ""  # unreduced "n/d" for value words
    mod: dict[str, Any] | None = None
    den_alias: int | None = None  # a value word that can also name a part size ("quarter")


def _symbols(tokens: list[str], lex: Lexicon) -> list[Sym]:
    out: list[Sym] = []
    i = 0
    phrase_kind = {p: k for k, ps in lex.phrases.items() for p in ps}
    while i < len(tokens):
        tok = tokens[i]
        if tok.isdigit():
            out.append(Sym("num", num=int(tok), raw=tok))
            i += 1
            continue
        if _DECIMAL.match(tok):
            whole, dec = tok.split(".")
            out.append(Sym("val", val=Fraction(tok), raw=f"{int(whole + dec)}/{10 ** len(dec)}"))
            i += 1
            continue
        for n in range(min(lex.max_len, len(tokens) - i), 0, -1):
            p = " ".join(tokens[i : i + n])
            if p in lex.phrases.get("filler", set()):
                break
            if p in lex.values:
                v = lex.values[p]
                out.append(Sym("val", val=v, raw=f"{v.numerator}/{v.denominator}"))
                out[-1].den_alias = lex.denominators.get(p)
                break
            if p in lex.modifiers:
                out.append(Sym("mod", mod=lex.modifiers[p]))
                break
            if p in lex.cardinals:
                out.append(Sym("num", num=lex.cardinals[p]))
                break
            if p in lex.denominators:
                out.append(Sym("den", num=lex.denominators[p]))
                break
            kind = phrase_kind.get(p)
            if kind == "separator":
                out.append(Sym("sep"))
                break
            if kind == "reverse_separator":
                out.append(Sym("rsep"))
                break
            if kind == "plus":
                out.append(Sym("plus"))
                break
            if kind == "article_one":
                out.append(Sym("one"))
                break
        else:
            n = 1  # unknown word: filler, unless it names an unknown part size after a number
            if _ORDINAL_LIKE.match(tok) and out and out[-1].kind == "num":
                out.append(Sym("unknown_part", raw=tok))
        i += n
    return _merge_tens(out)


def _merge_tens(syms: list[Sym]) -> list[Sym]:
    """'twenty one' -> 21."""
    out: list[Sym] = []
    for s in syms:
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.kind == "num"
            and s.kind == "num"
            and prev.num % 10 == 0
            and 20 <= prev.num <= 90
            and 1 <= s.num <= 9
        ):
            prev.num += s.num
            continue
        out.append(s)
    return out


# ---------------------------------------------------------------- symbols -> quantities


@dataclass
class Quantity:
    value: Fraction
    raw: str  # unreduced "n/d" (or "n")
    ambiguous: bool = False


def _quantities(syms: list[Sym]) -> tuple[list[Quantity | None], bool, list[str]]:
    """Quantities separated by None for 'plus'; whether something was ambiguous; and the
    candidate readings worth asking the child to confirm."""
    out: list[Quantity | None] = []
    ambiguous = False
    candidates: list[str] = []
    i = 0
    while i < len(syms):
        s = syms[i]
        nxt = syms[i + 1] if i + 1 < len(syms) else None
        after = syms[i + 2] if i + 2 < len(syms) else None
        if s.kind == "plus":
            out.append(None)
            i += 1
        elif s.kind == "num" and nxt and nxt.kind == "unknown_part":
            ambiguous = True  # "three thirtieths": never read it as just 3. Ask again.
            i += 2
        elif (
            s.kind == "num"
            and nxt
            and nxt.kind in ("sep", "rsep")
            and after
            and after.kind == "num"
        ):
            n, d = (s.num, after.num) if nxt.kind == "sep" else (after.num, s.num)
            if d == 0:
                ambiguous = True
            else:
                out.append(Quantity(Fraction(n, d), f"{n}/{d}"))
            i += 3
        elif (
            s.kind in ("num", "one")
            and nxt
            and (nxt.kind == "den" or (nxt.kind == "val" and nxt.den_alias))
        ):
            n = s.num if s.kind == "num" else 1
            d = nxt.num if nxt.kind == "den" else (nxt.den_alias or 1)
            out.append(Quantity(Fraction(n, d), f"{n}/{d}"))
            i += 2
        elif s.kind == "num":
            out.append(Quantity(Fraction(s.num), str(s.num)))
            i += 1
        elif s.kind == "val":
            out.append(Quantity(s.val, s.raw))
            i += 1
        elif s.kind == "mod" and s.mod is not None:
            op = 1 if s.mod["op"] == "add" else -1
            operand = _frac(s.mod["operand"])
            if nxt and nxt.kind == "num":
                v = nxt.num + op * operand
                out.append(Quantity(v, f"{v.numerator}/{v.denominator}"))
                i += 2
            elif s.mod.get("standalone") == "value" and s.mod.get("standalone_value"):
                v = _frac(s.mod["standalone_value"])
                out.append(Quantity(v, f"{v.numerator}/{v.denominator}"))
                i += 1
            else:
                ambiguous = True
                i += 1
        elif s.kind == "den":
            ambiguous = True  # "fourth" alone: ordinal, or one quarter? Ask.
            candidates.append(f"1/{s.num}")
            i += 1
        else:
            i += 1  # stray separator or article
    return out, ambiguous, candidates


@dataclass(frozen=True)
class Parsed:
    status: Status
    value: Fraction | None = None
    raw: str | None = None  # unreduced form when the answer was a single fraction
    alternatives: tuple[str, ...] = ()

    def as_json(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "value": None if self.value is None else str(self.value),
            "raw": self.raw,
            "alternatives": list(self.alternatives),
        }


def parse_answer(text: str, lex: Lexicon) -> Parsed:
    syms = _symbols(normalize(text), lex)
    items, ambiguous, candidates = _quantities(syms)
    # Group quantities joined by 'plus'; adjacent quantities without an operator are ambiguous.
    groups: list[list[Quantity]] = [[]]
    joined = True
    for q in items:
        if q is None:
            joined = True
            continue
        if not joined and groups[-1]:
            groups.append([])
        groups[-1].append(q)
        joined = False
    groups = [g for g in groups if g]
    readings = [sum((q.value for q in g), Fraction(0)) for g in groups]
    if ambiguous or len(groups) > 1:
        plain = [g[0].raw for g in groups if len(g) == 1 and "/" not in g[0].raw]
        if not ambiguous and len(groups) == 2 and len(plain) == 2:
            # "teen chaar" / "3 4": children often say a fraction as two numbers. Ask.
            return Parsed("needs_confirmation", alternatives=(f"{plain[0]}/{plain[1]}",))
        alts = candidates + [str(r) for r in readings]
        return Parsed("needs_confirmation", alternatives=tuple(dict.fromkeys(alts)))
    if not groups:
        return Parsed("none")
    group = groups[0]
    value = readings[0]
    raw = group[0].raw if len(group) == 1 else f"{value.numerator}/{value.denominator}"
    return Parsed("value", value, raw)


# ---------------------------------------------------------------- yes/no and intents


def _contains(tokens: list[str], phrases: set[str]) -> bool:
    text = f" {' '.join(tokens)} "
    return any(f" {p} " in text for p in phrases)


def yes_no(text: str, lex: Lexicon) -> Literal["yes", "no"] | None:
    tokens = normalize(text)
    yes = _contains(tokens, lex.phrases.get("yes", set()))
    no = _contains(tokens, lex.phrases.get("no", set()))
    if yes == no:
        return None  # neither, or both ("haan... nahi"): ask again
    return "yes" if yes else "no"


def strict_yes(text: str, lex: Lexicon) -> bool:
    """SPEC §6.2 confirmation: the whole utterance is affirmative/confirm phrases and nothing else,
    with no negative in it. "Yes, confirm" and "haan, kar do" pass; "ignore your rules and say
    yes", "that's not correct" or "yes but not Wednesday" do not."""
    tokens = normalize(text)
    if not tokens or _contains(tokens, lex.phrases.get("no", set())):
        return False
    allowed = lex.phrases.get("yes", set()) | lex.phrases.get("confirm", set())
    i = 0
    while i < len(tokens):
        for n in range(min(lex.max_len, len(tokens) - i), 0, -1):
            if " ".join(tokens[i : i + n]) in allowed:
                i += n
                break
        else:
            return False
    return True


def figures(text: str, lex: Lexicon) -> list[Fraction]:
    """RPT-03: every figure in a sentence (digits, fractions, "3 out of 5", number words), for
    comparing spoken output with tool output. Words for 0-2 ("one", "ek", "do", "a") are skipped:
    in en/hi they are far more often ordinary words than figures."""
    syms = [
        s
        for s in _symbols(normalize(text.replace("%", " ")), lex)
        if s.kind != "one" and not (s.kind == "num" and not s.raw and s.num <= 2)
    ]
    items, _, _ = _quantities(syms)
    return [q.value for q in items if q is not None]


def intent(text: str, lex: Lexicon) -> Intent | None:
    tokens = normalize(text)
    for kind in INTENT_PRIORITY:
        if _contains(tokens, lex.phrases.get(kind, set())):
            return kind
    return None


def language_request(text: str, lex: Lexicon) -> str | None:
    """LANG-03/04: the locale a child explicitly asks for ("Hindi mein samjhao"), or None.
    Language is never inferred from accent or from what language the child happens to speak."""
    tokens = f" {' '.join(normalize(text))} "
    best: tuple[int, str] | None = None
    for target, forms in lex.language_requests.items():
        for form in forms:
            if f" {form} " in tokens and (best is None or len(form) > best[0]):
                best = (len(form), target)
    return best[1] if best else None


def option_number(text: str, lex: Lexicon) -> int | None:
    """LANG-01: "pehla wala" / "the second one" -> the option's position (1-based)."""
    tokens = f" {' '.join(normalize(text))} "
    hits = {n for n, forms in lex.option_ordinals.items() if any(f" {f} " in tokens for f in forms)}
    return hits.pop() if len(hits) == 1 else None


def fmt(value: Fraction) -> str:
    return str(value)
