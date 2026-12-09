"""Text clean-up before Chatterbox speaks it. No heavy imports, so it loads fast.

1. Pronunciations: pronunciations.txt in your workspace, one rule per line:
       Nguyen -> Win
   Whole words or phrases only, case-insensitive. A capital first letter in the
   script stays capital in the replacement. Lines starting with # are comments.
2. Numbers to words: $18,000 -> eighteen thousand dollars, 25% -> twenty-five
   percent, 2024 -> twenty twenty-four, 30th -> thirtieth, 10-20 -> ten to twenty.
"""

import re
from pathlib import Path


ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
        "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
        "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
SCALES = [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")]


# ---------- pronunciations ----------

def load_pronunciations(path) -> list[tuple[str, str]]:
    path = Path(path) if path else None
    if not path or not path.exists():
        return []
    rules = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "->" not in line:
            continue
        src, dst = (s.strip() for s in line.split("->", 1))
        if src and dst:
            rules.append((src, dst))
    # Longest first, so longer phrases win over single words.
    return sorted(rules, key=lambda r: -len(r[0]))


def apply_pronunciations(text: str, rules: list[tuple[str, str]]) -> str:
    for src, dst in rules:
        pat = re.compile(r"(?<!\w)" + re.escape(src) + r"(?!\w)", re.IGNORECASE)

        def repl(m, dst=dst):
            if m.group(0)[:1].isupper() and dst[:1].islower():
                return dst[:1].upper() + dst[1:]
            return dst
        text = pat.sub(repl, text)
    return text


# ---------- numbers ----------

def int_words(n: int) -> str:
    if n < 0:
        return "minus " + int_words(-n)
    if n < 20:
        return ONES[n]
    if n < 100:
        t, o = divmod(n, 10)
        return TENS[t] + ("-" + ONES[o] if o else "")
    if n < 1000:
        h, r = divmod(n, 100)
        return ONES[h] + " hundred" + (" " + int_words(r) if r else "")
    for value, name in SCALES:
        if n >= value:
            q, r = divmod(n, value)
            return int_words(q) + " " + name + (" " + int_words(r) if r else "")
    return str(n)


def year_words(n: int) -> str:
    hi, lo = divmod(n, 100)
    if lo == 0:
        return int_words(n) if n % 1000 == 0 else int_words(hi) + " hundred"
    if hi == 20 and lo < 10:
        return "two thousand " + int_words(lo)
    return int_words(hi) + " " + (("oh " + int_words(lo)) if lo < 10 else int_words(lo))


def ordinal_words(n: int) -> str:
    w = int_words(n)
    irregular = {"one": "first", "two": "second", "three": "third", "five": "fifth",
                 "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
    head, sep, last = w.rpartition("-") if "-" in w.split(" ")[-1] else w.rpartition(" ")
    if last in irregular:
        last = irregular[last]
    elif last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last += "th"
    return head + sep + last


def decimal_words(s: str) -> str:
    s = s.replace(",", "")
    if "." in s:
        whole, frac = s.split(".", 1)
        return int_words(int(whole or 0)) + " point " + " ".join(ONES[int(d)] for d in frac)
    return int_words(int(s))


NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"


def numbers_to_words(text: str) -> str:
    # $1.5 million, $18,000, $12.50
    def money(m):
        amount, scale = m.group(1), m.group(2)
        if scale:
            return f"{decimal_words(amount)} {scale.lower()} dollars"
        clean = amount.replace(",", "")
        if "." in clean:
            d, c = clean.split(".", 1)
            c = int((c + "0")[:2])
            d = int(d or 0)
            out = f"{int_words(d)} dollar{'s' if d != 1 else ''}"
            return out + (f" and {int_words(c)} cent{'s' if c != 1 else ''}" if c else "")
        n = int(clean)
        return f"{int_words(n)} dollar{'s' if n != 1 else ''}"
    text = re.sub(r"\$(" + NUM + r")(?:\s+(million|billion|trillion|thousand))?(?!\w)",
                  money, text, flags=re.IGNORECASE)
    # 25% -> twenty-five percent
    text = re.sub(r"(" + NUM + r")\s?%", lambda m: decimal_words(m.group(1)) + " percent", text)
    # 30th, 1st, 22nd
    text = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: ordinal_words(int(m.group(1))), text)
    # ranges: 10-20 -> ten to twenty (not form names like 1099-C)
    text = re.sub(r"\b(\d+)\s?(?:-|–)\s?(\d+)\b",
                  lambda m: f"{m.group(1)} to {m.group(2)}", text)

    # years 1100 to 2099 when written without a comma
    def plain(m):
        s = m.group(0)
        if re.fullmatch(r"(1[1-9]|20)\d\d", s):
            return year_words(int(s))
        return decimal_words(s)
    text = re.sub(r"(?<![\w.,])(" + NUM + r")(?![\w])", plain, text)
    return text


def prepare(text: str, pronunciations: bool = True, numbers: bool = True,
            pron_path=None) -> str:
    """Pronunciation rules first (so they can fix things like 1099-C), then numbers."""
    if pronunciations:
        text = apply_pronunciations(text, load_pronunciations(pron_path))
    if numbers:
        text = numbers_to_words(text)
    return " ".join(text.split())
