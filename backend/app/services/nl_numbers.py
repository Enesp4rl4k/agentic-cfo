"""Reads the numbers of a what-if question written in Turkish. What can be read in two ways is asked, never guessed.

The number rule (`parse_number`):
- a dot followed by exactly three digits is a thousands dot: "1.500" is 1500, "1.500.000" is 1500000;
- a comma is the decimal comma: "100,50" is 100.5; a dot followed by one or two digits is a decimal dot: "1.5" is 1.5;
- "1,500" (one comma, three digits) is 1500 to one writer and 1.5 to another: ambiguous;
- before "bin / milyon / milyar" the three-digit case is ambiguous with a dot as well ("1.500 milyon").

`read_question` returns the parameters it is sure of and, per parameter it is not sure of, the question to ask.
Matching runs on an ASCII-folded copy of the same length, so a match's position is its position in the original.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

_FOLD = str.maketrans("İIıŞşĞğÜüÖöÇçÂâÎîÛû’‘´`", "iiissgguuooccaaiiuu''''")
_END = r"(?![a-z0-9])"
_NUM = r"(?:\d{1,3}(?:\s\d{3})+(?:,\d+)?(?![\d.,]*\d)|\d+(?:[.,]\d+)*)"
_PLAIN = r"\d+(?:[.,]\d+)*"          # without the "100 000" form: "ROAS 3 100 bin" is two numbers
_SCALE = re.compile(
    r"\s*(?:(?P<mr>milyar(?:lik|a|i)?|mlr)|(?P<mn>milyon(?:luk|a|u)?|mln|mio|mn)|(?P<bin>bin(?:lik|e|i)?|k))(?:'[a-z]+)?" + _END
)
_SCALE_VALUE = {"mr": Decimal(10**9), "mn": Decimal(10**6), "bin": Decimal(1000)}
_LIRA = re.compile(r"\s*(?:tl|try|lira|₺)(?P<suffix>'?[a-z]{0,6})" + _END)
_FOREIGN = re.compile(r"\s*(?:(?:dolar|usd|euro|avro|eur|sterlin|gbp)[a-z']*|[$€£])")
_PERSON = re.compile(
    r"\s*(?:(?:yeni|ek|ilave|daha|adet|tane)\s+)*(?P<noun>muhendis|kisi|calisan|personel|eleman|developer|yazilimci|satis|hire)"
    r"(?P<suffix>[a-z]*)"
)
_MONTH = re.compile(r"\s*ay(?:da|dan|lik|a|i|in|lar)?" + _END)
_TIMES = re.compile(r"\s*(?:kat(?:ina|i)?|x)" + _END)
_NEXT = re.compile(rf"(?<![\d.,]){_NUM}")
_STEP = re.compile(rf"\s+({_NUM})")
_HALF = re.compile(r"\s*bucuk")
_BARE_M = re.compile(r"\s*m" + _END)
_TO_SUFFIX = re.compile(r"'?(?:y?[ae]|[sy]?[iu]n[ae])" + _END)     # "%80'ine", "10'a": up or down TO it, not by it
_NUMBER_WORDS = frozenset(
    ["yarim", "bucuk", "iki", "uc", "dort", "bes", "alti", "yedi", "sekiz", "dokuz", "on", "yirmi", "otuz", "kirk", "elli",
     "altmis", "yetmis", "seksen", "doksan", "yuz", "bin", "milyon", "milyar", "eksi", "arti"]
)
_ROAS = re.compile(
    rf"roas(?:'?[a-z]{{1,3}})?\s*(?:=|:|of|olarak)?\s*(?P<a>{_PLAIN})(?:\s*x{_END})?|(?P<b>{_PLAIN})\s*x?\s*roas"
)
_PERCENT = re.compile(rf"(?:%|yuzde)\s*(?P<a>{_PLAIN})|(?P<b>{_PLAIN})\s*%")
_RANGE_BEFORE = re.compile(r"\d\s*(?:[-–—]|ile|ila|veya|ya da)\s*$")
_RANGE_AFTER = re.compile(r"\s*[-–—]\s*%?\s*\d")
_YEARLY_BEFORE = re.compile(r"(?:yillik|yilda|senelik|senede)\s+(?:[a-z]+\s+)?$")

_ADD = re.compile(
    r"(?<![a-z])(?:al(?:ir[a-z]*|s[a-z]*|al[a-z]*|im[a-z]*|ma[a-z]*|ac[a-z]*|in[a-z]*|ip|di[a-z]*)?" + _END
    + r"|ekle[a-z]*|artir[a-z]*|artar[a-z]*|buyu(?!k)[a-z]*|genislet[a-z]*|hire[a-z]*|istihdam[a-z]*|ilave)"
)
_REMOVE = re.compile(r"(?<![a-z])(?:cikar[a-z]*|cikis[a-z]*|azal[a-z]*|eksil[a-z]*|kucul[a-z]*|kisalt[a-z]*|dusur[a-z]*|ayril[a-z]*|kov[a-z]*|layoff)")
_NEGATED = re.compile(r"(?:maz|mez|masa|mese|mazsa|mezse)[a-z]*$")
# "maliyet ne çıkar?" asks for a result; it dismisses nobody.
_CIKAR_ASKS = re.compile(r"(?<![a-z])(?:ne|kac|nasil|ortaya|ne kadar)\s+cikar[a-z]*")


@dataclass
class QuestionReading:
    params: dict[str, Any] = field(default_factory=dict)
    # parameter -> the question the user has to answer before anything is calculated
    questions: dict[str, str] = field(default_factory=dict)


def fold(text: str) -> str:
    """Lower-case ASCII copy of a Turkish text, the same length as its NFC form."""
    return unicodedata.normalize("NFC", text).translate(_FOLD).lower()


def _grouped(text: str, separator: str) -> bool:
    return re.fullmatch(rf"[1-9]\d{{0,2}}(?:{re.escape(separator)}\d{{3}})*", text) is not None


def parse_number(token: str, *, scaled: bool = False) -> Decimal | None:
    """The number a token states, or None when it can be read in two ways (see the module's rule).

    `scaled`: "bin", "milyon" or "milyar" follows.
    """
    text = re.sub(r"\s", "", token)
    dots, commas = text.count("."), text.count(",")
    if not dots and not commas:
        return Decimal(text)
    if dots and commas:
        decimal_mark = max(".,", key=text.rfind)
        thousands = "," if decimal_mark == "." else "."
        whole, _, fraction = text.rpartition(decimal_mark)
        return Decimal(whole.replace(thousands, "") + "." + fraction) if _grouped(whole, thousands) else None
    mark = "." if dots else ","
    if dots + commas > 1:
        return Decimal(text.replace(mark, "")) if _grouped(text, mark) else None
    whole, _, fraction = text.partition(mark)
    if _grouped(text, mark):
        return None if scaled or mark == "," else Decimal(whole + fraction)
    if mark == "." and len(fraction) > 2 and int(whole):
        return None
    return Decimal(whole + "." + fraction)


@dataclass
class _Quantity:
    kind: str                  # "amount" | "count" | "months" | "times" | "bare"
    value: Decimal | None      # None: ambiguous
    start: int
    end: int
    why: str = ""              # the question to ask when value is None
    signed: int = 0            # an explicit "+" / "-" in front of it


def _quote(source: str, start: int, end: int) -> str:
    return f"“{source[start:end].strip()}”"


def _unreadable(quoted: str) -> str:
    return f"{quoted} birden çok biçimde okunabiliyor. Hangi sayıyı kastettiniz? Lütfen rakamla ve ayraçsız yazın (örnek: 1500)."


def _in_range(q: str, start: int, end: int) -> bool:
    return _RANGE_BEFORE.search(q[:start]) is not None or _RANGE_AFTER.match(q, end) is not None


def _a_range(quoted: str) -> str:
    return f"{quoted} bir aralığın parçası gibi görünüyor. Hesap için tek bir sayı yazar mısınız?"


def _word_before(q: str, start: int) -> str:
    found = re.search(r"([a-z]+)\s*$", q[:start])
    return found.group(1) if found else ""


def _sign_before(q: str, start: int) -> int:
    found = re.search(r"(?:^|\s)([-+])$", q[:start])
    return 0 if not found else (-1 if found.group(1) == "-" else 1)


def _quantities(q: str, source: str) -> list[_Quantity]:
    out: list[_Quantity] = []
    pos = 0
    while (m := _NEXT.search(q, pos)) is not None:
        start, end = m.span()
        scale = _SCALE.match(q, end)
        value = parse_number(m.group(), scaled=scale is not None)
        clear = value is not None
        half = _HALF.match(q, end)
        if half:      # "2 buçuk milyon": said partly in words
            clear, end = False, half.end()
            scale = _SCALE.match(q, end)
        total, last = value or Decimal(0), Decimal(0)
        dative = False
        if scale:
            last = _SCALE_VALUE[str(scale.lastgroup)]
            total, end = total * last, scale.end()
            dative = re.search(r"(?:bine|(?:milyon|milyar)a|'y?[ae])$", scale.group()) is not None
        # "1 milyon 500 bin", "2 bin 500 TL": one amount said in descending steps.
        while last and (step := _STEP.match(q, end)) is not None:
            step_scale = _SCALE.match(q, step.end())
            part = parse_number(step.group(1), scaled=step_scale is not None)
            unit = _SCALE_VALUE[str(step_scale.lastgroup)] if step_scale else Decimal(1)
            after = step_scale.end() if step_scale else step.end()
            person = _PERSON.match(q, after) is not None and len(step.group(1)) == 3
            if part is None or part * unit >= last or not (step_scale or _LIRA.match(q, after) or person):
                break
            total, end, last = total + part * unit, after, unit if step_scale else Decimal(0)

        number_end = end
        lira, foreign = _LIRA.match(q, end), _FOREIGN.match(q, end)
        person_after, month = _PERSON.match(q, end), _MONTH.match(q, end)
        kind = "bare"
        if lira or foreign or q[:start].rstrip().endswith(("₺", "$", "€", "£")):
            kind = "amount"
            end = lira.end() if lira else foreign.end() if foreign else end
        elif person_after:
            kind, end = "count", person_after.end()
        elif scale:
            kind = "amount"
        elif month:
            kind, end = "months", month.end()
        elif _TIMES.match(q, end):
            kind = "times"
        elif _BARE_M.match(q, end):
            kind, clear = "amount", False

        sign = _sign_before(q, start)
        quoted = _quote(source, start - (1 if start and (sign or q[start - 1] in "₺$€£") else 0), end)
        why = ""
        if _in_range(q, start, number_end):
            why = _a_range(quoted)
        elif not clear or _word_before(q, start) in _NUMBER_WORDS or _HALF.match(q, number_end):
            why = _unreadable(quoted)
        elif kind == "amount":
            if foreign or q[:start].rstrip().endswith(("$", "€", "£")):
                why = f"{quoted} yabancı para cinsinden. Bu hesap lira ile yapılır; tutar kaç lira?"
            elif dative or (lira and re.fullmatch(r"'?y?[ae]", lira.group("suffix"))):
                why = f"{quoted} ulaşılacak tutar gibi görünüyor. Artış kaç lira?"
            elif _YEARLY_BEFORE.search(q[:start]):
                why = f"{quoted} yıllık görünüyor. Aylık tutar kaç lira?"
            elif sign < 0:
                why = f"{quoted} eksi işaretli. Artış kaç lira?"
        elif (kind == "count" and person_after and re.fullmatch(r"y?[ae]", person_after.group("suffix"))) or (
            kind == "bare" and re.match(r"'?y?[ae]" + _END, q[number_end:])
        ):
            kind = "count"
            why = f"{quoted} ulaşılacak kişi sayısı gibi görünüyor. Kaç kişi eklenecek ya da çıkarılacak?"
        out.append(_Quantity(kind, None if why else total, start, end, why, sign))
        pos = max(end, m.end())
    return out


def _one(read: QuestionReading, key: str, found: list[tuple[Any, str]], several: str) -> None:
    """Keep the parameter when the question states it once; ask when it is unclear or stated in two values."""
    whys = [why for value, why in found if value is None]
    values = {value for value, _ in found if value is not None}
    if whys:
        read.questions[key] = whys[0]
    elif len(values) > 1:
        read.questions[key] = several
    elif values:
        value = values.pop()
        read.params[key] = value if isinstance(value, int) else float(value)


def _direction(q: str, item: _Quantity, source: str) -> tuple[int | None, str]:
    """The signed number of people: the verb after the number says whether they come or go, else the one before it."""
    quoted = _quote(source, item.start, item.end)
    if item.value is None:
        return None, item.why
    if item.value != item.value.to_integral_value() or item.value == 0:
        return None, f"{quoted} bir kişi sayısı değil. Kaç kişi eklenecek ya da çıkarılacak?"
    text = _CIKAR_ASKS.sub(lambda m: " " * len(m.group()), q)
    verbs = sorted(
        [(m.start(), 1, m.group()) for m in _ADD.finditer(text)] + [(m.start(), -1, m.group()) for m in _REMOVE.finditer(text)]
    )
    after = [v for v in verbs if v[0] >= item.end]
    before = [v for v in verbs if v[0] < item.start]
    verb = after[0] if after else before[-1] if before else None
    if verb and _NEGATED.search(verb[2]):
        return None, f"{quoted} için ne yapılacağını anlayamadım. İşe mi alınacak, işten mi çıkarılacak?"
    said = verb[1] if verb else 0
    if (item.signed and said and item.signed != said) or not (item.signed or said):
        return None, f"{quoted} için yön belli değil. İşe mi alınacak, işten mi çıkarılacak?"
    return (item.signed or said) * int(item.value), ""


def read_question(query: str, intent: str | None = None) -> QuestionReading:
    """The numbers a what-if question states, by parameter, and a question for each one that is not clear."""
    source = unicodedata.normalize("NFC", query or "")
    q = fold(source)
    read = QuestionReading()

    # ROAS and percentages first; their digits are then blanked so nothing else reads them.
    roas: list[tuple[Any, str]] = []
    for m in _ROAS.finditer(q):
        value = parse_number(m.group("a") or m.group("b"))
        ok = value is not None and 0 < value <= 20
        roas.append((value if ok else None, _unreadable(_quote(source, *m.span()))))
    _one(read, "expected_roas", roas, "Birden çok ROAS yazdınız. Hangisiyle hesaplayalım?")
    q = _ROAS.sub(lambda m: "#" * len(m.group()), q)

    ratios: list[tuple[Any, str]] = []
    for m in _PERCENT.finditer(q):
        value = parse_number(m.group("a") or m.group("b"))
        quoted = _quote(source, *m.span())
        why = ""
        if _in_range(q, *m.span()):
            why = _a_range(quoted)
        elif value is None or _word_before(q, m.start()) in _NUMBER_WORDS:
            why = _unreadable(quoted)
        elif _TO_SUFFIX.match(q, m.end()):
            why = f"{quoted} değişim oranı mı, ulaşılacak seviye mi? Yalnız değişim oranını yazın (örnek: %20)."
        elif not 0 < value <= 100 or _sign_before(q, m.start()) < 0:
            why = f"{quoted} bu hesapta kullanılamaz. Değişim yüzde kaç? 0 ile 100 arasında bir oran yazın."
        ratios.append((None if why or value is None else value / 100, why))
    _one(read, "pct", ratios, "Birden çok oran yazdınız. Hangisiyle hesaplayalım?")
    q = _PERCENT.sub(lambda m: "#" * len(m.group()), q)

    items = _quantities(q, source)
    counts = [i for i in items if i.kind == "count"]
    if not counts and intent == "headcount":
        # "Kadroyu 5 azalt": the one bare number of a staffing question. A year is not a number of people.
        counts = [i for i in items if i.kind == "bare" and not re.fullmatch(r"(?:19|20)\d\d", q[i.start:i.end])]
    if intent is None or intent == "headcount":
        _one(read, "count", [_direction(q, i, source) for i in counts],
             "Birden çok kişi sayısı yazdınız. Hangi değişikliği hesaplayalım?")
    _one(read, "months", [(i.value, i.why) for i in items if i.kind == "months"],
         "Birden çok süre yazdınız. Hangisiyle hesaplayalım?")
    _one(read, "amount_try", [(i.value, i.why) for i in items if i.kind == "amount"],
         "Birden çok tutar yazdınız. Hangisiyle hesaplayalım?")
    return read
