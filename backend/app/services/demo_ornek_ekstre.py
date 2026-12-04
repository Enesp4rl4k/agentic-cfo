"""
Örnek şirketin banka ekstrelerini üretir — sabit tohum, aynı bitiş tarihi için aynı çıktı (deterministik).

"Örnek Ticaret A.Ş." KURGUSAL bir şirkettir: ad, müşteri, tedarikçi, banka ve hesap numaraları uydurmadır;
gerçek kişi ya da kuruluşla ilgisi yoktur. IBAN'lar `TR00` sağlama hanesiyle yazılır (mod-97 doğrulamasından
geçmez) — hiçbir gerçek hesap olamaz.

İki hesap: TRY vadesiz + USD döviz. Dört ay: maaş, kira, vergi/SGK, kredi taksiti, tedarikçi ödemeleri, müşteri
tahsilatları, POS aktarımları. Her ekstrede bakiye sütunu boş "blokaj" satırları, TRY ekstresinde ayrıca tutarı
0,00 olan bir iade satırı vardır. Bunlar elle bırakılmış kusurlardır; sistem bunları bekletir ya da bakiye
zincirinin dışında bırakır, sonuç sistemin hesabıdır — demo "bekleyen kayıtlar" ekranında gerçek sorular gösterir.

Bu modül `app/` altındadır çünkü demo yığını ekstreleri çalışma tarihine göre YERİNDE üretir (`demo_nakit`):
sabit tarihli dosyalar bayatlar, ekstre sonu her seferinde "dün" olur. `demo/ornek_sirket/` içindeki dosyalar
sabit tarihli (varsayılan bitiş) kanonik örnektir ve "Örnek ekstre indir" bağlantısının kaynağıdır.
CLI: `backend/scripts/ornek_ekstre_uret.py`.
"""
from __future__ import annotations

import calendar
import random
from datetime import date, timedelta
from functools import partial
from pathlib import Path

SEED = 20261130
VARSAYILAN_BITIS = date(2026, 11, 30)
AY_SAYISI = 4
VARSAYILAN_KLASOR = Path(__file__).resolve().parents[3] / "demo" / "ornek_sirket"

BANKA = "Örnek Bank A.Ş."
SIRKET = "Örnek Ticaret A.Ş."
IBAN_TRY = "TR00 0000 0000 0000 0000 0000 01"
IBAN_USD = "TR00 0000 0000 0000 0000 0000 02"
DOSYA_TRY = "ornek_ticaret_tl_hesap.csv"
DOSYA_USD = "ornek_ticaret_usd_hesap.csv"

MUSTERILER = ("Örnek Müşteri Alfa Ltd.", "Örnek Müşteri Beta Lojistik", "Örnek Müşteri Gama Market", "Örnek Müşteri Delta Gıda")
TEDARIKCILER = ("Örnek Tedarikçi Ambalaj", "Örnek Tedarikçi Hammadde", "Örnek Tedarikçi Nakliyat", "Örnek Tedarikçi Ofis", "Örnek Tedarikçi Bakım")
IHRACAT = ("Örnek Alıcı GmbH", "Sample Buyer Ltd.")
ITHALAT = ("Örnek Supplier Co.", "Sample Parts Inc.")


def tr_para(kurus: int) -> str:
    """-1234567 → -12.345,67"""
    isaret = "-" if kurus < 0 else ""
    tam, kes = divmod(abs(kurus), 100)
    return f"{isaret}{tam:,}".replace(",", ".") + f",{kes:02d}"


def _aylar(bitis: date) -> list[tuple[int, int]]:
    out, y, m = [], bitis.year, bitis.month
    for _ in range(AY_SAYISI):
        out.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def _is_gunu(gun: date) -> date:
    """Hafta sonu ise sonraki iş günü; ay değişecekse bir önceki iş günü (hareket hep kendi ayında kalır)."""
    ileri = gun
    while ileri.weekday() >= 5:
        ileri += timedelta(days=1)
    if ileri.month == gun.month:
        return ileri
    while gun.weekday() >= 5:
        gun -= timedelta(days=1)
    return gun


def _ayin_gunu(y: int, m: int, g: int) -> date:
    return _is_gunu(date(y, m, min(g, calendar.monthrange(y, m)[1])))


def _tl_hareketler(rng: random.Random, aylar: list[tuple[int, int]]) -> list[tuple[date, str, int]]:
    h: list[tuple[date, str, int]] = []
    for y, m in aylar:
        d = partial(_ayin_gunu, y, m)
        h.append((d(2), "Ofis ve depo kirası", -85_000_00))
        h.append((d(15), "Kredi taksit ödemesi - işletme kredisi", -64_500_00))
        h.append((d(26), "SGK prim ödemesi", -(118_000_00 + rng.randrange(0, 4_000_00, 100))))
        h.append((d(26), "Vergi Dairesi - KDV ödemesi", -(92_000_00 + rng.randrange(0, 9_000_00, 100))))
        h.append((d(26), "Vergi Dairesi - Muhtasar beyanname ödemesi", -(51_000_00 + rng.randrange(0, 2_000_00, 100))))
        h.append((d(30), "Personel maaş ödemesi", -(420_000_00 + rng.randrange(0, 6_000_00, 100))))
        h.append((d(10), "Elektrik ve doğalgaz bedeli", -(14_000_00 + rng.randrange(0, 3_000_00, 100))))
        for g in sorted(rng.sample(range(3, 27), 6)):
            h.append((d(g), f"Tedarikçi ödemesi - {rng.choice(TEDARIKCILER)}", -rng.randrange(18_000_00, 96_000_00, 50_00)))
        for g in sorted(rng.sample(range(3, 29), 6)):
            h.append((d(g), f"Satış tahsilatı - {rng.choice(MUSTERILER)}", rng.randrange(80_000_00, 210_000_00, 50_00)))
        for g in (6, 13, 20, 27):
            h.append((d(g), f"POS hesaba geçen tutar - {BANKA} POS", rng.randrange(36_000_00, 62_000_00, 10_00)))
        h.append((d(28), "Hesap işletim ücreti", -rng.randrange(120_00, 260_00, 5_00)))
    return h


def _usd_hareketler(rng: random.Random, aylar: list[tuple[int, int]]) -> list[tuple[date, str, int]]:
    h: list[tuple[date, str, int]] = []
    for y, m in aylar:
        d = partial(_ayin_gunu, y, m)
        for g in sorted(rng.sample(range(3, 27), 2)):
            h.append((d(g), f"İhracat tahsilatı - {rng.choice(IHRACAT)}", rng.randrange(14_000_00, 31_000_00, 50_00)))
        for g in sorted(rng.sample(range(5, 27), 2)):
            h.append((d(g), f"İthalat ödemesi - {rng.choice(ITHALAT)}", -rng.randrange(6_000_00, 17_000_00, 50_00)))
        h.append((d(28), "Hesap işletim ücreti", -rng.randrange(8_00, 15_00, 1_00)))
    return h


def _csv(baslik: list[str], hareketler: list[tuple[date, str, int]], acilis: int, para: str, kusurlar: dict[int, str]) -> str:
    """Satırlar tarih sırasında; her satırın bakiyesi bir öncekine zincirlenir.

    `kusurlar` {satır sırası: 'sifir'|'blokaj'}: 'sifir' o satırı 0,00 tutarlı bir iade satırına çevirir,
    'blokaj' o satırdan önce bakiye sütunu BOŞ bir provizyon satırı ekler (bankalar bloke tutarı böyle listeler;
    bakiyeye yansımaz, zincirin dışında kalır). İkisi de sistemin bekletmesi gereken satırlardır."""
    satirlar = [*baslik, "", "Tarih;Açıklama;Tutar;Bakiye;Para Birimi"]
    bakiye = acilis
    for i, (gun, aciklama, tutar) in enumerate(hareketler):
        kusur = kusurlar.get(i)
        tarih = gun.strftime("%d.%m.%Y")
        if kusur == "blokaj":
            satirlar.append(f'{tarih};Blokaj - provizyon tutarı (bakiyeye yansımadı);"{tr_para(-abs(tutar))}";;{para}')
        if kusur == "sifir":
            aciklama, tutar = "Hesap işletim ücreti iadesi", 0
        bakiye += tutar
        satirlar.append(f'{tarih};{aciklama};"{tr_para(tutar)}";"{tr_para(bakiye)}";{para}')
    return "\n".join(satirlar) + "\n"


def _kusurlar(hareketler: list[tuple[date, str, int]], istenen: tuple[str, ...]) -> dict[int, str]:
    """Kusurlar yalnızca tedarikçi ödemesi satırlarına konur: düzenli yükümlülükler (kira, maaş, vergi) bozulmaz."""
    ted = [i for i, (_, aciklama, _) in enumerate(hareketler) if aciklama.startswith("Tedarikçi ödemesi")]
    return {ted[len(ted) * (k + 1) // (len(istenen) + 1)]: tur for k, tur in enumerate(istenen)}


def uret(bitis: date = VARSAYILAN_BITIS) -> dict[str, str]:
    """{dosya adı: içerik}. Aynı `bitis` her zaman aynı baytları verir."""
    rng = random.Random(SEED)
    aylar = _aylar(bitis)
    ilk = date(aylar[0][0], aylar[0][1], 1)
    donem = f"Dönem: {ilk.strftime('%d.%m.%Y')} - {bitis.strftime('%d.%m.%Y')}"

    def baslik(iban: str, tur: str) -> list[str]:
        return [f"{BANKA} - Hesap Özeti ({tur})", donem, f"Hesap Sahibi: {SIRKET}", f"IBAN: {iban}"]

    # Ekstre `bitis`te biter: takvim ayının geri kalanı (maaş, vergi...) henüz olmamış hareketlerdir, ekstrede yer almaz.
    # Son hareket son iş gününde olsun diye (bakiye tarihi = ekstre sonu, yenileme eşiği şaşmasın) gerekirse tek satır eklenir.
    son = bitis
    while son.weekday() >= 5:
        son -= timedelta(days=1)
    tl = sorted((h for h in _tl_hareketler(rng, aylar) if h[0] <= bitis), key=lambda x: x[0])
    usd = sorted((h for h in _usd_hareketler(rng, aylar) if h[0] <= bitis), key=lambda x: x[0])
    if tl[-1][0] < son:
        tl.append((son, f"POS hesaba geçen tutar - {BANKA} POS", 42_000_00))
    if usd[-1][0] < son:
        usd.append((son, f"İhracat tahsilatı - {IHRACAT[0]}", 15_000_00))
    return {
        DOSYA_TRY: _csv(baslik(IBAN_TRY, "TL vadesiz"), tl, 1_050_000_00, "TRY", _kusurlar(tl, ("blokaj", "sifir", "blokaj"))),
        DOSYA_USD: _csv(baslik(IBAN_USD, "USD döviz"), usd, 96_000_00, "USD", {len(usd) // 2: "blokaj"}),
    }


def yaz(klasor: Path, bitis: date = VARSAYILAN_BITIS) -> list[Path]:
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = []
    for ad, icerik in uret(bitis).items():
        yol = klasor / ad
        yol.write_bytes(icerik.encode("utf-8"))  # LF, BOM yok: her platformda aynı bayt
        yollar.append(yol)
    return yollar
