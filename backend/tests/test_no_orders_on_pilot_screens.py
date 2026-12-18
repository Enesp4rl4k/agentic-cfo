"""The weekly view and the cash route state facts; a sentence on them never gives an order.

Pilot rehearsal 5 (2026-12-18): "Güncel ekstreyi yükleyin", "Faturaların kimin ödeyeceği sorusunu yanıtlayın",
"Ödemeyi konuş", "Bu haftanın en önemli tek eylemi" were still on the two screens that are the pilot. The text
these screens read from the server is scanned here for imperative verb forms ("-yın/-in" endings of the verbs the
product uses). A button or link label ("Yeni ekstre yükle") is not a sentence and is not scanned.
"""
from __future__ import annotations

import ast
import pathlib
import re

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
SERVICES = APP / "services"

# Modules whose literals reach "Bu hafta" or "Nakit rotası".
SCREEN_MODULES = (
    sorted(SERVICES.glob("briefing_*.py"))
    + sorted(SERVICES.glob("monday_*.py"))
    + sorted(SERVICES.glob("radar_*.py"))
    + sorted(SERVICES.glob("weekly_*.py"))
    + [APP / "core" / "currency_totals.py", SERVICES / "cash_radar.py", SERVICES / "gap_proposals.py", SERVICES / "morning_brief.py"]
)

IMPERATIVE = re.compile(
    r"\b(yükleyin|yanıtlayın|cevaplayın|seçin|girin|onaylayın|belirleyin|kontrol edin|bakın|arayın|işaretleyin|ekleyin|"
    r"çalıştırın|gönderin|bırakın|açın|deneyin|yenileyin|bekleyin|başlatın|güncelleyin|düzeltin|tamamlayın|"
    r"değerlendirin|inceleyin|uzlaştırın|müzakere edin|yapın|verin|belirtin|söyleyin|yazın|tıklayın|kullanın|"
    r"kaydedin|doğrulayın|paylaşın|teyit edin|hatırlatın|konuşun|erteleyin|öne çekin|görüşün|ödeyin|tahsil edin|"
    r"hesaplayın|hesaplatın|bağlayın|tanımlayın|karşılaştırın|gözden geçirin)\b",
    re.IGNORECASE,
)
IMPERATIVE_STEM = re.compile(r"\b(Ödemeyi konuş|Tahsilatı öne çek|en önemli tek eylem)", re.IGNORECASE)


def _literals(path: pathlib.Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and n.body and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)}
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings]


def test_weekly_view_and_cash_route_sentences_give_no_orders() -> None:
    found = [f"{p.name}:{line} {text[:90]!r}"
             for p in SCREEN_MODULES if p.exists()
             for line, text in _literals(p)
             if IMPERATIVE.search(text) or IMPERATIVE_STEM.search(text)]
    assert not found, "Bu hafta / Nakit rotası cümleleri emir vermez, olguyu söyler:\n  " + "\n  ".join(found)


def test_the_guard_sees_an_order() -> None:
    assert IMPERATIVE.search("Güncel ekstreyi yükleyin.")
    assert IMPERATIVE.search("Faturaların kimin ödeyeceği sorusunu yanıtlayın")
    assert not IMPERATIVE.search("Bülten, son banka ekstresi yüklendikten sonra hazırlanır.")
