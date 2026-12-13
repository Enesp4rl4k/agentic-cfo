"""Plain Turkish text for the narratives a person reads on a page.

A narrative is written once (by a template or by a language model) and shown as text, not as markdown and not
as a log line. This is the deterministic step after the writer, so what reaches the page does not depend on how
well a model followed the prompt:

- no markup: `**bold**`, `*italic*`, `# heading` marks are dropped, the words stay;
- no severity tags: `[CRITICAL]` is said as `Kritik`, in words;
- months as words (`2026-11` is `Kasım 2026`);
- Turkish number format: `₺62,500` is `₺62.500`, `%60.0` is `%60,0`, `1,234.50 USD` is `1.234,50 USD`.

A number already in Turkish format (`62.500`, `60,5`) is left alone: only the unambiguous English shapes change.
"""
from __future__ import annotations

import re

SEVERITY_TR: dict[str, str] = {
    "critical": "Kritik",
    "high": "Yüksek",
    "medium": "Orta",
    "low": "Düşük",
    "warning": "Uyarı",
    "info": "Bilgi",
}

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)([^*\n]+?)(?<!\s)\*(?![\w*])")
_HEADING_MARK = re.compile(r"^[ \t]*#{1,6}[ \t]+", re.MULTILINE)
_TAG = re.compile(r"\[\s*(critical|high|medium|low|warning|info)\s*\]", re.IGNORECASE)
# 1,234 / 1,234,567.89: groups of three after commas, an optional English decimal part
_EN_THOUSANDS = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d,])")
# 60.0 / 5.25: one or two decimals; three digits after a dot read as a Turkish thousands group and are left
# 2026-11 (not 2026-11-25): a month the way the Turkish text says it
_ISO_MONTH = re.compile(r"(?<![\d-])(\d{4})-(0[1-9]|1[0-2])(?![\d-])")
_AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
_EN_DECIMAL = re.compile(r"(?<![\d.,])(\d+)\.(\d{1,2})(?![\d.,])")


def severity_label(severity: str | None) -> str:
    """`critical` -> `Kritik`; an unknown word is returned as written."""
    word = (severity or "").strip()
    return SEVERITY_TR.get(word.lower(), word)


def _swap(match: re.Match[str]) -> str:
    return match.group(0).translate(str.maketrans(",.", ".,"))


def _tag_label(match: re.Match[str]) -> str:
    return severity_label(match.group(1)) + ":"


def plain_turkish(text: str | None) -> str:
    """The narrative as plain Turkish text (see the module docstring). Line breaks are kept."""
    if not text:
        return ""
    out = _BOLD.sub(r"\1", text)
    out = _ITALIC.sub(r"\1", out)
    out = _HEADING_MARK.sub("", out)
    out = _TAG.sub(_tag_label, out)
    out = _ISO_MONTH.sub(lambda m: f"{_AYLAR[int(m.group(2)) - 1]} {m.group(1)}", out)
    out = _EN_THOUSANDS.sub(_swap, out)
    out = _EN_DECIMAL.sub(lambda m: f"{m.group(1)},{m.group(2)}", out)
    return out
