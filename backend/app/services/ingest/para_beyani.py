"""Lines of a sheet that talk about a currency: which of them STATE it, which are only a mention.

Only an explicit statement may SET a row's currency (`sayfalar._sayfa_para_birimi`). Here, strictly:

- a HEADER line (above the table) states it when a label (`cells._PARA_BIRIMI_ALANI`: "Para Birimi", "Hesap Para Birimi",
  "Döviz Cinsi", "Currency", ...) is followed directly by ONE code and the rest of that line holds no second currency code and no
  number; or when the whole line is "Tüm tutarlar USD cinsindendir" / "All amounts in USD". A header line that has such a label
  but is looser ("Hesap No: 123 Para Birimi: USD Bakiye: 1.000,00", "Currency: USD/TRY 35,12") is only a MENTION;
- a line BELOW the last movement row never states anything. It is a mention only when the WHOLE line is `<currency label>:
  <code>` (one code, nothing else); any other line there is ignored.

A mention sets nothing: if its code is not the currency the rows would otherwise get, the rows wait (`currency_unreadable`).
"""
from __future__ import annotations

import re

from app.services.ingest.cells import _ALAN_DEGERLERI, _PARA_BIRIMI_ALANI
from app.services.ingest.dosya_sinyalleri import metindeki_para

_KOD = r"([A-Za-z₺$€£]{1,12})"
_CUMLELER = (
    re.compile(rf"\s*t[üu]m\s+tutarlar\s+{_KOD}\s+cinsindendir\.?\s*", re.IGNORECASE),
    re.compile(rf"\s*all\s+amounts\s+(?:are\s+)?in\s+{_KOD}\.?\s*", re.IGNORECASE),
)
# The labels of a named currency column, plus the account-level ones: a line that is nothing but one of these and a code.
_ETIKET_VE_KOD = re.compile(
    r"\s*(?:hesap\s+para\s+birimi|account\s+currency|para\s+birimi|para\s+cinsi|d[oö]viz\s+cinsi|d[oö]viz\s+kodu|d[oö]viz\s+t[üu]r[üu]"
    rf"|d[oö]viz|kur\s+cinsi|currency\s+code|currency|ccy|pb|para)\s*[:=;\-]?\s*{_KOD}\s*",
    re.IGNORECASE,
)


def _kod(ham: str) -> str | None:
    return _ALAN_DEGERLERI.get(ham.strip().upper())


def baslik_beyani(satir: str) -> tuple[str | None, str | None]:
    """(statement, mention) of one header line, each an ISO code or None: the line STATES a currency (strict) or only mentions it."""
    for kalip in _CUMLELER:
        if (m := kalip.fullmatch(satir)) and (kod := _kod(m.group(1))):
            return kod, None
    if (m := _PARA_BIRIMI_ALANI.search(satir)) and (kod := _kod(m.group(1))):
        kalan = f"{satir[:m.start()]} {satir[m.end():]}"
        if not re.search(r"\d", kalan) and not metindeki_para(kalan):
            return kod, None
        return None, kod
    return None, None


def alt_satir_anmasi(satir: str) -> str | None:
    """The code of a line below the table that is NOTHING but `<currency label>: <code>`; None for every other line."""
    m = _ETIKET_VE_KOD.fullmatch(satir)
    return _kod(m.group(1)) if m else None
