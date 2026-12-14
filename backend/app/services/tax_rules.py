"""The statutory due-date rules behind the tax calendar, one record per rule, each with its source.

Nothing here is computed from a company's data. A rule is a statement of what the
official text says, where it says it, and when a person last read it:

- `verified=True` only when the due day was read in a primary official source
  (GİB's "Beyanname Verme ve Ödeme Süreleri" table, SGK's own page, mevzuat.gov.tr).
  Blogs, accounting-firm pages and memory never make a rule verified.
- `verified=False` is kept, with `unverified_reason`, when the sources contradict each
  other or could not be read. The calendar then shows the date as unconfirmed.
- Deadline extensions that GİB announces by circular for one period are NOT rules and
  are not encoded: the calendar cannot know them (see docs/pilot/vergi-takvimi-kaynaklari.md).

The calendar is a reminder, not tax advice. It never computes a tax amount.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

CHECKED_ON = date(2026, 12, 14)

GIB_SURELER_URL = (
    "https://cdn.gib.gov.tr/api/gibportal-file/file/getFileResources"
    "?objectKey=arsiv%2Fyardim-kaynaklar%2Fyararli-bilgiler%2FBeyannameVermeveOdemeSureleri.pdf"
)
SGK_PRIM_URL = (
    "https://www.sgk.gov.tr/Content/Post/1f3a8bec-bca6-4e83-8e5c-f957a7d28af4/"
    "Isverenlerin-Prim-Odeme-Islemleri-2025-02-06-03-29-17"
)
MEVZUAT_VUK_URL = "https://www.mevzuat.gov.tr/MevzuatMetin/1.4.213.pdf"
MEVZUAT_KDV_URL = "https://www.mevzuat.gov.tr/mevzuatmetin/1.5.3065.pdf"
MEVZUAT_KVK_URL = "https://www.mevzuat.gov.tr/MevzuatMetin/1.5.5520.pdf"

LAST_DAY = -1  # `due_day` value meaning "the last day of the month"

SHIFT_RULE = (
    "Son gün resmî tatile (Pazar, genel tatil, bayram) rastlarsa süre tatili izleyen ilk iş gününün "
    "tatil saatinde biter (VUK md. 18/4). Cumartesi'nin tatil sayılıp sayılmadığı metinden "
    "doğrulanamadı: Cumartesi'ye düşen tarih Pazartesi'ye kaydırılır ama doğrulanmamış sayılır."
)


@dataclass(frozen=True)
class TaxRule:
    key: str
    name: str  # Turkish name of the declaration / payment
    applies_to: str  # who it applies to, as the source states it; never guessed
    period: str
    declaration_due: str | None  # the filing deadline as the official text states it
    payment_due: str | None  # the payment deadline, stated separately
    holiday_shift: str
    legal_basis: str
    source_url: str
    checked_on: date
    verified: bool
    notes: str = ""
    unverified_reason: str = ""
    # How the calendar schedules it. None = listed for the reader, no date generated.
    tax_type: str | None = None  # "kdv" | "sgk" | "muhtasar" | "gecici_vergi"
    due_day: int | None = None  # day of the month the due date falls on, or LAST_DAY
    # Months between the end of the period and the due month (1 = the month after).
    month_lag: int = 1

    @property
    def source_label(self) -> str:
        if "gib.gov.tr" in self.source_url:
            return "GİB beyanname verme ve ödeme süreleri tablosu"
        if "sgk.gov.tr" in self.source_url:
            return "SGK işverenlerin prim ödeme işlemleri sayfası"
        return "mevzuat.gov.tr"


RULES: tuple[TaxRule, ...] = (
    TaxRule(
        key="kdv_aylik",
        name="KDV beyannamesi ve ödemesi (aylık dönem)",
        applies_to="Aylık KDV dönemi olan KDV mükellefleri (şirketin KDV dönemini takvim bilmiyor).",
        period="Takvim ayı",
        declaration_due="Vergilendirme dönemini takip eden ayın 28. günü saat 23.59",
        payment_due="Beyanname verme süresi içinde (aynı gün, ayın 28'i)",
        holiday_shift=SHIFT_RULE,
        legal_basis="3065 sayılı KDV Kanunu md. 41 (beyan) ve md. 46 (ödeme); 28. gün için VUK Sirküleri 149",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes=(
            "Kanun metni (mevzuat.gov.tr) beyan için 24., ödeme için 26. günü yazar; GİB'in yayımladığı "
            "süre tablosu 28. günü verir ve Sirküler 149'a dayandırır. Resmî uygulama olarak GİB tablosu "
            "esas alındı; Sirküler 149'un kendi metni okunamadı."
        ),
        tax_type="kdv",
        due_day=28,
    ),
    TaxRule(
        key="muhtasar_aylik",
        name="Muhtasar ve prim hizmet beyannamesi ve ödemesi (aylık)",
        applies_to="Stopaj kesintisi yapan ve/veya 4/a sigortalı çalıştıran işverenler (şirketin işveren olup olmadığını takvim bilmiyor).",
        period="Takvim ayı",
        declaration_due="İzleyen ayın 26. günü saat 23.59",
        payment_due="Beyanname verme süresi içinde (aynı gün, ayın 26'sı)",
        holiday_shift=SHIFT_RULE,
        legal_basis="193 sayılı Gelir Vergisi Kanunu md. 98 (muhtasar beyanname); 5510 sayılı Kanun md. 86",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes=(
            "Önceki sürüm 28. günü yazıyordu; GİB tablosu 26. günü verir. GVK md. 98 metni taranmış görüntü "
            "olduğundan okunamadı; gün GİB tablosundan alındı. GİB, 2026/Ekim döneminden itibaren (1 Kasım 2026 "
            "ve sonrası verilenler) beyannamede değişiklik yaptığını duyurdu; duyuru metni okunamadı, "
            "son gün değişikliği bilinmiyor."
        ),
        tax_type="muhtasar",
        due_day=26,
    ),
    TaxRule(
        key="muhtasar_uc_aylik",
        name="Muhtasar ve prim hizmet beyannamesi (3 aylık)",
        applies_to="Hangi işverenlerin 3 aylık verebildiği bu takvimde doğrulanmadı; takvim üretmez.",
        period="Ocak-Şubat-Mart, Nisan-Mayıs-Haziran, Temmuz-Ağustos-Eylül, Ekim-Kasım-Aralık",
        declaration_due="3 aylık dönemi izleyen ayın 26. günü saat 23.59 (26 Nisan, 26 Temmuz, 26 Ekim, 26 Ocak)",
        payment_due="Beyanname verme süresi içinde",
        holiday_shift=SHIFT_RULE,
        legal_basis="193 sayılı Gelir Vergisi Kanunu md. 98",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes="Gün GİB tablosunda açık; kimlerin 3 aylık verebileceği okunmadığı için tarih üretilmez.",
    ),
    TaxRule(
        key="sgk_prim_odeme",
        name="SGK prim ödemesi (4/a sigortalı işveren primi)",
        applies_to="4/a sigortalı çalıştıran işverenler (şirketin işveren olup olmadığını takvim bilmiyor).",
        period="Prim ayı (ödeme ertesi ayda)",
        declaration_due=(
            "Muhtasar ve prim hizmet beyannamesi ile bildirenler için ertesi ayın 26'sı (GİB tablosu). "
            "Aylık prim ve hizmet belgesi verenlerin günü doğrulanmadı."
        ),
        payment_due="Belgenin ilişkin olduğu ayı izleyen ayın son gününe kadar",
        holiday_shift=(
            "Son gün resmî tatile rastlarsa prim, tatilin bittiği günü izleyen ilk iş günü içinde ödenir "
            "(SGK sayfası). Cumartesi için bu sayfa bir şey söylemiyor: kaydırılır ama doğrulanmamış sayılır."
        ),
        legal_basis="5510 sayılı Kanun md. 88 (ödeme gününü Kurum belirler); md. 86",
        source_url=SGK_PRIM_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes=(
            "Kanun md. 88 günü 'Kurumca belirlenecek günün sonu' diye bırakır; gün SGK'nın kendi sayfasından "
            "alındı. Takvimdeki '(AA/YYYY)' ödemenin yapıldığı ayı gösterir; ödenen prim bir önceki aya aittir."
        ),
        tax_type="sgk",
        due_day=LAST_DAY,
    ),
    TaxRule(
        key="gecici_vergi",
        name="Geçici vergi beyannamesi ve ödemesi (gelir ve kurumlar)",
        applies_to=(
            "Gelir vergisi (ticari kazanç) ve kurumlar vergisi mükellefleri; özel hesap dönemi olanlar "
            "farklı olabilir (şirketin hesap dönemini takvim bilmiyor)."
        ),
        period="3 aylık dönemler; 4. dönem 2025 takvim yılından itibaren",
        declaration_due=(
            "Dönemi izleyen 2. ayın 17. günü saat 23.59: 1. dönem 17 Mayıs, 2. dönem 17 Ağustos, "
            "3. dönem 17 Kasım, 4. dönem 17 Şubat"
        ),
        payment_due="Beyanname verme süresi içinde",
        holiday_shift=SHIFT_RULE,
        legal_basis="193 sayılı Gelir Vergisi Kanunu md. 120; 5520 sayılı Kurumlar Vergisi Kanunu md. 32/2; 7566 sayılı Kanun (4. dönem)",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes="4. dönem beyannamesi 7566 sayılı Kanunla 2025 takvim yılından itibaren geçerli; öncesi için üretilmez.",
        tax_type="gecici_vergi",
        due_day=17,
        month_lag=2,
    ),
    TaxRule(
        key="damga_surekli",
        name="Damga vergisi beyannamesi (sürekli damga vergisi mükellefiyeti olanlar)",
        applies_to="Sürekli damga vergisi mükellefiyeti bulunanlar ve makbuz karşılığı ödenmesi gereken kıymetler; takvim üretmez.",
        period="Takvim ayı",
        declaration_due="İzleyen ayın 26. günü saat 23.59",
        payment_due="Beyanname verme süresi içinde",
        holiday_shift=SHIFT_RULE,
        legal_basis="488 sayılı Damga Vergisi Kanunu",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=True,
        notes=(
            "Gün GİB tablosunda açık; Damga Vergisi Kanunu metni okunamadı (mevzuat.gov.tr sayfası bulunamadı). "
            "Muhtasar ile birlikte verilen damga vergisi muhtasar beyannamesinin günündedir."
        ),
    ),
    TaxRule(
        key="kurumlar_yillik",
        name="Yıllık kurumlar vergisi beyannamesi ve ödemesi",
        applies_to="Kurumlar vergisi mükellefleri (sermaye şirketleri); şirketin türünü takvim bilmiyor.",
        period="Hesap dönemi (takvim yılı hesap dönemi için ocak-aralık)",
        declaration_due=(
            "GİB tablosu: hesap döneminin kapandığı ayı izleyen 4. ayın 1. gününden son günü saat 23.59. "
            "Kanun metni: aynı ayın 25. günü akşamına kadar."
        ),
        payment_due="Beyanname verme süresi içinde",
        holiday_shift=SHIFT_RULE,
        legal_basis="5520 sayılı Kurumlar Vergisi Kanunu md. 14/5",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=False,
        unverified_reason=(
            "İki resmî kaynak çelişiyor: GİB süre tablosu ayın son günü, mevzuat.gov.tr'deki KVK md. 14/5 "
            "metni 25. gün diyor. Hangisinin güncel olduğu doğrulanamadı."
        ),
        notes="Takvim bu kural için tarih üretmez.",
    ),
    TaxRule(
        key="gelir_yillik",
        name="Yıllık gelir vergisi beyannamesi ve taksitleri",
        applies_to="Gelir vergisi mükellefleri (şahıs işletmeleri); şirketin türünü takvim bilmiyor.",
        period="Takvim yılı",
        declaration_due="GİB tablosu: izleyen yılın Mart ayı başından Mart ayının son günü saat 23.59",
        payment_due="1. taksit Mart sonu, 2. taksit Temmuz sonu (zirai kazancı %75 ve üstü olanlar: Kasım ve Aralık sonu)",
        holiday_shift=SHIFT_RULE,
        legal_basis="193 sayılı Gelir Vergisi Kanunu md. 92 ve md. 111",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=False,
        unverified_reason=(
            "Kanun metni (GVK md. 92) taranmış görüntü olduğundan okunamadı; aynı tablodaki kurumlar vergisi "
            "satırı kanun metniyle çeliştiği için, bu satır da kanunla karşılaştırılamadan doğrulanmış sayılmadı."
        ),
        notes="Takvim bu kural için tarih üretmez.",
    ),
    TaxRule(
        key="ba_bs",
        name="Form Ba ve Form Bs bildirimleri (bilgi amaçlı, ödeme yok)",
        applies_to="Doğrulanmadı.",
        period="Aylık",
        declaration_due=None,
        payment_due=None,
        holiday_shift=SHIFT_RULE,
        legal_basis="Vergi Usul Kanunu md. 148 ve ilgili Genel Tebliğ (okunmadı)",
        source_url=MEVZUAT_VUK_URL,
        checked_on=CHECKED_ON,
        verified=False,
        unverified_reason="GİB süre tablosunda yok; birincil kaynak okunamadı. Gün yazılmadı.",
    ),
    TaxRule(
        key="e_defter_berat",
        name="e-Defter berat yükleme (bilgi amaçlı, ödeme yok)",
        applies_to="Doğrulanmadı.",
        period="Aylık veya üç aylık (yönetim kararına göre)",
        declaration_due=None,
        payment_due=None,
        holiday_shift=SHIFT_RULE,
        legal_basis="VUK Genel Tebliğ (e-Defter) - okunmadı",
        source_url=GIB_SURELER_URL,
        checked_on=CHECKED_ON,
        verified=False,
        unverified_reason="GİB süre tablosunda yok; birincil kaynak okunamadı. Gün yazılmadı.",
    ),
)

RULES_BY_KEY: dict[str, TaxRule] = {r.key: r for r in RULES}
RULE_FOR_TAX_TYPE: dict[str, TaxRule] = {r.tax_type: r for r in RULES if r.tax_type}


def all_scheduled_rules_verified() -> bool:
    """Derived overall flag: every rule the calendar generates dates from is verified."""
    return all(r.verified for r in RULES if r.tax_type)


# ── Official holidays ────────────────────────────────────────────────────────
# Law 2429 md. 2: 1 January, 23 April, 1 May, 19 May, 15 July, 30 August, 29 October are
# general holidays. Religious holidays move every year; the dates below are Diyanet's
# published lists (vakithesaplama.diyanet.gov.tr, "2026/2027 Dini Günler Listesi", read
# 2026-12-14). Eve days (arefe) are half-days and are NOT treated as holidays.
HOLIDAY_YEARS = (2026, 2027)
_FIXED = ((1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29))
_RELIGIOUS: dict[int, tuple[date, ...]] = {
    2026: (
        date(2026, 3, 20), date(2026, 3, 21), date(2026, 3, 22),  # Ramazan Bayramı
        date(2026, 5, 27), date(2026, 5, 28), date(2026, 5, 29), date(2026, 5, 30),  # Kurban Bayramı
    ),
    2027: (
        date(2027, 3, 9), date(2027, 3, 10), date(2027, 3, 11),
        date(2027, 5, 16), date(2027, 5, 17), date(2027, 5, 18), date(2027, 5, 19),
    ),
}
HOLIDAY_SOURCES = (
    "https://www.mevzuat.gov.tr/MevzuatMetin/1.5.2429.pdf",
    "https://vakithesaplama.diyanet.gov.tr/icerik.php?icerik=153",
    "https://vakithesaplama.diyanet.gov.tr/icerik.php?icerik=154",
)


def official_holidays(year: int) -> frozenset[date]:
    """General holidays of `year`; empty for a year whose religious dates are not recorded."""
    if year not in HOLIDAY_YEARS:
        return frozenset()
    return frozenset({date(year, m, d) for m, d in _FIXED}) | frozenset(_RELIGIOUS[year])


def next_working_day(day: date) -> tuple[date, bool]:
    """The deadline moved off Sundays and official holidays (and, unverified, Saturdays).

    Returns (date, shift_verified). `shift_verified` is False when the move involved a
    Saturday that is not itself a holiday, or when the year's holidays are not recorded.
    """
    verified = day.year in HOLIDAY_YEARS
    while True:
        holidays = official_holidays(day.year)
        if day.weekday() == 6 or day in holidays:
            day += timedelta(days=1)
            continue
        if day.weekday() == 5:
            verified = False
            day += timedelta(days=1)
            continue
        if day.year not in HOLIDAY_YEARS:
            verified = False
        return day, verified
