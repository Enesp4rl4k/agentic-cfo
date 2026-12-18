"""Serbest metinde (açıklama, başlık bölümü, ad sütunları) kimliği ele veren her şeyi tutarlı takma değerlerle değiştirir.

Kural: tanınan yapı (IBAN, e-posta, telefon, kart, tarih, tutar, referans, uzun rakam dizisi) kendi kuralıyla; geri kalan
her harf dizisi, `sozluk.KORUNAN` içinde değilse bir ad sayılır ve takma sözcüğe çevrilir. Emin olunamayan maskelenir.
Metnin geri kalanı (boşluk, noktalama, satır sonu, büyük/küçük harf düzeni) aynen kalır.
"""
from __future__ import annotations

import hashlib
import hmac
import re
from dataclasses import dataclass, field
from decimal import Decimal

from . import sayi as S
from .sozluk import (
    KISI_ANAHTARLARI,
    KISI_ETIKETLERI,
    KORUNAN,
    NUMARA_ANAHTARLARI,
    TUZEL,
    katla,
    ozet_etiketi,
    ozet_turu,
)

# ── Rapor ────────────────────────────────────────────────────────────────────────────────────────────────


@dataclass
class Rapor:
    """Neyin kaç kez değiştiği ve neyin belirsiz kaldığı."""

    sayac: dict[str, int] = field(default_factory=dict)
    adlar: set[str] = field(default_factory=set)          # ayrı maskelenen sözcükler (katlanmış; ekrana yazılmaz)
    supheli: list[tuple[str, int, str, str]] = field(default_factory=list)   # (sayfa, satır, sütun, neden)
    uyarilar: list[str] = field(default_factory=list)

    def say(self, ad: str, n: int = 1) -> None:
        self.sayac[ad] = self.sayac.get(ad, 0) + n

    def supheli_ekle(self, sayfa: str, satir: int, sutun: int | str, neden: str) -> None:
        self.supheli.append((sayfa, satir, str(sutun), neden))
        self.say("supheli")


# ── Takma değer üretimi ──────────────────────────────────────────────────────────────────────────────────

_SESSIZ = "bcdfghjklmnprstvyz"
_SESLI = "aeiou"
_NADIR = "qwx"       # Türkçe alfabede yok: her takma sözcükte tam bir tane; gerçek bir sözcükle çakışmasın


class Takma:
    """Aynı girdi aynı çıktıyı verir (dosya boyunca tutarlı); anahtar her çalıştırmada rastgeledir (`--tohum` ile sabitlenir)."""

    def __init__(self, tohum: str | None) -> None:
        import secrets

        self.anahtar = (tohum or secrets.token_hex(16)).encode("utf-8")
        self._sozcuk: dict[str, str] = {}
        self._kullanilan: dict[str, str] = {}
        self._sayi: dict[tuple[str, str], str] = {}

    def _h(self, tur: str, anahtar: str, sayac: int = 0) -> bytes:
        return hmac.new(self.anahtar, f"{tur}\0{anahtar}\0{sayac}".encode(), hashlib.sha256).digest()

    def sozcuk(self, ilk: str) -> str:
        """Bir ad sözcüğünün takması: uzunluk ve büyük/küçük harf düzeni korunur."""
        kat = katla(ilk)
        if kat not in self._sozcuk:
            n = 0
            while True:
                aday = self._uret(kat, len(ilk), n)
                if aday not in self._kullanilan and aday not in KORUNAN:
                    break
                n += 1
            self._sozcuk[kat] = aday
            self._kullanilan[aday] = kat
        yeni = self._sozcuk[kat]
        if ilk.isupper() and len(ilk) > 1:
            return yeni.upper()
        if ilk[:1].isupper():
            return yeni.capitalize()
        return yeni

    def _uret(self, kat: str, uzunluk: int, sayac: int) -> str:
        b = self._h("sozcuk", kat, sayac)
        n = min(max(uzunluk, 3), 12)
        harfler = []
        for i in range(n):
            havuz = _SESSIZ if i % 2 == 0 else _SESLI
            harfler.append(havuz[b[i] % len(havuz)])
        konum = b[n] % n
        harfler[konum] = _NADIR[b[n + 1] % 3]
        return "".join(harfler)

    def rakam(self, rakamlar: str, tur: str = "rakam", koru_bas: int = 0) -> str:
        """Aynı uzunlukta, tutarlı başka bir rakam dizisi. İlk `koru_bas` hane aynen; sıfırla başlamayan sıfırla başlamaz."""
        anahtar = (tur, rakamlar)
        if anahtar not in self._sayi:
            b = self._h(tur, rakamlar)
            ham = (b + self._h(tur + "2", rakamlar) + self._h(tur + "3", rakamlar))
            cikti = list(rakamlar[:koru_bas])
            for i in range(koru_bas, len(rakamlar)):
                d = ham[i] % 10
                if i == 0 and rakamlar[0] != "0" and d == 0:
                    d = 1 + ham[i + 40] % 9
                cikti.append(str(d))
            sonuc = "".join(cikti)
            if sonuc == rakamlar and len(rakamlar) > koru_bas:     # kendine çevrilmesin
                sonuc = rakamlar[:-1] + str((int(rakamlar[-1]) + 1) % 10)
            self._sayi[anahtar] = sonuc
        return self._sayi[anahtar]

    def iban(self, ham: str) -> str:
        """Aynı biçimde (boşluk düzeni dahil) ama gerçek olmayan IBAN.

        Banka kodu "00000" yapılır (atanmış bir banka kodu değildir), hesap kısmı rastgele rakamdır; kontrol hanesi
        GEÇERLİ hesaplanır, çünkü ürünün metin okuyucusu yalnız geçerli IBAN'ı satırdan ayıklar: biçim aynı davransın."""
        kompakt = re.sub(r"\s", "", ham).upper()
        ulke = kompakt[:2]
        govde = kompakt[4:]
        if ulke == "TR" and len(govde) == 22:
            yeni_govde = "00000" + "0" + self.rakam(govde[6:], "iban")
        else:
            yeni_govde = "".join(self.rakam(govde, "iban")) if govde.isdigit() else self._harfli(govde)
        yeni = ulke + _kontrol(ulke, yeni_govde) + yeni_govde
        it = iter(yeni)
        cikti = []
        for c in ham:
            cikti.append(next(it) if not c.isspace() else c)
        return "".join(cikti)

    def _harfli(self, govde: str) -> str:
        r = self.rakam("".join(c for c in govde if c.isdigit()) or "0", "iban")
        it = iter(r)
        return "".join(next(it, "0") if c.isdigit() else c for c in govde)


def _kontrol(ulke: str, govde: str) -> str:
    """ISO 13616 kontrol haneleri (mod 97)."""
    donusum = "".join(str(int(c, 36)) for c in govde + ulke) + "00"
    return f"{98 - int(donusum) % 97:02d}"


# ── Metin kalıpları ──────────────────────────────────────────────────────────────────────────────────────

_DESEN = re.compile("|".join([
    r"(?P<eposta>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)",
    r"(?P<url>(?:https?://|www\.)\S+)",
    r"(?P<iban>(?<![A-Za-z0-9])(?:[Tt][Rr]\d{2}(?:[ ]?\d{4}){5}[ ]?\d{2}|[A-Za-z]{2}\d{2}(?:[ ]?[A-Za-z0-9]{4}){3,7}(?:[ ]?[A-Za-z0-9]{1,3})?)(?![A-Za-z0-9]))",
    r"(?P<tarih>(?<![\d.,/-])\d{1,4}(?P<ay>[./-])\d{1,2}(?P=ay)\d{2,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?(?!\d))",
    r"(?P<saat>(?<![\d:])\d{1,2}:\d{2}(?::\d{2})?(?![\d:]))",
    r"(?P<kart>(?<![\dA-Za-z])(?:[\dXx*]{4}[ -]){3}[\dXx*]{4}(?![\dA-Za-z]))",
    r"(?P<para>(?<![\w.,])(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}(?![\d\w])"
    r"|(?<![\w.,])(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?=\s?(?:TL|TRY|USD|EUR|GBP)(?![A-Za-z])|\s?₺))",
    r"(?P<tel>(?<![\d.,])(?:\+?90[ .-]?)?\(?0?\d{3}\)?[ .-]?\d{3}[ .-]?\d{2}[ .-]?\d{2}(?![\d]))",
    r"(?P<ref>(?<![A-Za-z0-9])(?=[A-Za-z0-9/_-]*\d)(?=[A-Za-z0-9/_-]*[A-Za-z])[A-Za-z0-9/_-]{5,}(?![A-Za-z0-9]))",
    r"(?P<maskeli>\*+\d{2,}|\d{2,}\*+)",
    r"(?P<rakam>\d+)",
    r"(?P<sozcuk>[^\W\d_]+)",
]), re.IGNORECASE)


def _yil_mi(s: str) -> bool:
    return len(s) == 4 and 1990 <= int(s) <= 2100


class Maskeleyici:
    """Bir dosyanın tüm hücrelerini aynı takma tablosu ve aynı ölçek/kaydırmayla dönüştürür."""

    def __init__(self, takma: Takma, rapor: Rapor, *, carpan: Decimal, gun: int, birim: Decimal = Decimal("0.01"),
                 koru: set[str] | None = None) -> None:
        self.takma, self.rapor, self.carpan, self.gun, self.birim = takma, rapor, carpan, gun, birim
        self.koru = {katla(k) for k in (koru or set())}
        # Tablo çözümlemesinin doldurduğu: özgün tutar -> yeni tutar (açılış/kapanış/toplam). Yoksa çarpanla ölçeklenir.
        self.anahtarlar: dict[str, tuple[Decimal, Decimal]] = {}      # opening/closing/out/in/net -> (özgün, yeni), mutlak değer
        self.gecerli_tur: str | None = None                          # içinde bulunulan özet etiketinin türü
        self.varsayilan_binlik: str | None = "."
        self.varsayilan_ondalik: str = ","
        self.ipucu: str | None = None                                # dosyanın ondalık ayracı (tutar sütunlarından)
        self.konum: tuple[str, int, int | str] = ("", 0, 0)    # (sayfa, satır, sütun): şüpheli listesi için

    # ── yardımcılar ──
    def _supheli(self, neden: str) -> None:
        self.rapor.supheli_ekle(*self.konum, neden)

    def tutar_degeri(self, deger: Decimal, tur: str | None = None) -> Decimal:
        """Özet/başlık bölümündeki bir tutarın yeni değeri: zincirden bilinen değerse (açılış, kapanış, toplam) onun yenisi, değilse çarpanla."""
        tur = tur or self.gecerli_tur
        tercih = {"acilis": ("opening",), "kapanis": ("closing",), "toplam_borc": ("out", "in"), "toplam_alacak": ("in", "out"),
                  "toplam": ("out", "in", "net"), "bakiye": ("closing", "opening"), "ara": ("closing", "opening")}.get(tur or "", ())
        for ad in (*tercih, "opening", "closing", "out", "in", "net"):
            ozgun, yeni = self.anahtarlar.get(ad, (None, None))
            if ozgun is not None and ozgun == abs(deger):
                return yeni if deger >= 0 else -yeni
        return S.olcek(deger, self.carpan, self.birim)

    def tutar_metni(self, ham: str) -> str:
        t = S.oku_tutar(ham, self.ipucu)
        if t is None:
            return ham
        self.rapor.say("tutar_metinde")
        if self.carpan == 1:
            return ham
        return S.yaz_tutar(t, self.tutar_degeri(t.deger), binlik=self.varsayilan_binlik, ondalik=self.varsayilan_ondalik)

    def tarih_metni(self, ham: str) -> str:
        yeni = S.kaydir_tarih_metni(ham, self.gun) if self.gun else None
        if self.gun and yeni is not None:
            self.rapor.say("tarih_kaydirilan")
            return yeni
        return ham

    # ── ana giriş ──
    def metin(self, metin: str, kip: str = "normal") -> str:
        """kip: normal (sözlük dışı sözcük = ad) | tam (ad alanı: her sözcük ad, her rakam gizli) | sayi (numara alanı) | ref."""
        if not metin or not isinstance(metin, str):
            return metin
        asgari = {"normal": 5, "tam": 1, "sayi": 2, "ref": 3, "yapisal": 5}[kip]

        def degistir(m: re.Match[str]) -> str:
            g = None
            for ad in ("eposta", "url", "iban", "tarih", "saat", "kart", "para", "tel", "ref", "maskeli", "rakam", "sozcuk"):
                if m.group(ad) is not None:
                    g = ad
                    break
            s = m.group(0)
            if g == "eposta":
                self.rapor.say("eposta")
                yerel = s.partition("@")[0]
                return self.takma.sozcuk(yerel.split(".")[0] or "kisi").lower() + "@ornek.invalid"
            if g == "url":
                self.rapor.say("url")
                return "https://ornek.invalid/" + self.takma.rakam(re.sub(r"\D", "", s) or "0", "url")
            if g == "iban":
                kompakt = re.sub(r"\s", "", s)
                if sum(c.isdigit() for c in kompakt) < 10:
                    return self._ref(s, asgari)
                self.rapor.say("iban")
                return self.takma.iban(s)
            if g == "tarih":
                return self.tarih_metni(s) if S.oku_tarih(s) else self._rakamlar(s, 1, "belirsiz tarih benzeri sayı maskelendi")
            if g == "saat":
                return s
            if g == "kart":
                self.rapor.say("kart")
                return self._rakamlar(s, 1)
            if g == "para":
                if kip in ("tam", "ref", "sayi"):
                    return self._rakamlar(s, 1)             # ad/numara alanında "102.01" tutar değil, koddur
                if kip == "yapisal":
                    return s
                return self.tutar_metni(s) if S.oku_tutar(s) else s
            if g == "tel":
                self.rapor.say("telefon")
                duz = re.sub(r"\D", "", s)
                koru = 2 if re.match(r"\+?90", s) and len(duz) >= 12 else (1 if duz.startswith("0") else 0)
                return self._rakamlar(s, 1, koru_bas=koru, tur="tel")
            if g == "ref":
                return self._ref(s, asgari)
            if g == "maskeli":
                self.rapor.say("kart")
                return self._rakamlar(s, 1)
            if g == "rakam":
                return self._rakam(s, asgari, kip)
            return self._sozcuk(s, kip)

        return _DESEN.sub(degistir, metin)

    def _ref(self, s: str, asgari: int) -> str:
        self.rapor.say("referans")

        def runs(m: re.Match[str]) -> str:
            r = m.group(0)
            if len(r) <= 2 or (len(r) == 4 and _yil_mi(r)):
                return r
            return self.takma.rakam(r, "ref")

        return re.sub(r"\d+", runs, s)

    def _rakamlar(self, s: str, asgari: int, neden: str | None = None, koru_bas: int = 0, tur: str = "rakam") -> str:
        """`s` içindeki tüm rakamları (ayraçlar yerinde) değiştirir."""
        rakamlar = re.sub(r"\D", "", s)
        yeni = self.takma.rakam(rakamlar, tur, koru_bas)
        it = iter(yeni)
        if neden:
            self._supheli(neden)
        return "".join(next(it) if c.isdigit() else c for c in s)

    def _rakam(self, s: str, asgari: int, kip: str) -> str:
        if kip != "normal" and len(s) < asgari:
            return s
        if kip == "normal" and len(s) == 4:
            if _yil_mi(s):
                return s
            self._supheli("4 haneli sayı maskelendi (kart sonu/şube kodu olabilir)")
            self.rapor.say("rakam_dizisi")
            return self.takma.rakam(s, "rakam")
        if kip == "normal" and len(s) < 5:
            return s
        self.rapor.say("rakam_dizisi")
        return self.takma.rakam(s, "rakam")

    def _sozcuk(self, s: str, kip: str) -> str:
        k = katla(s)
        if kip == "yapisal":
            return s
        if kip != "tam" and (k in KORUNAN or k in self.koru or len(k) == 1):
            return s
        if kip == "tam" and (k in TUZEL or len(k) == 1):
            return s
        if k in TUZEL:
            return s
        self.rapor.say("ad_sozcugu")
        self.rapor.adlar.add(k)
        return self.takma.sozcuk(s)

    # ── başlık bölümü: "Etiket: değer" ──
    def etiket_kipi(self, etiket: str, ayracli: bool = True) -> str | None:
        """Etiketin değerinin hangi kipte maskeleneceği: ad alanı -> tam, numara alanı -> sayi, başka -> None."""
        k = katla(etiket).strip(" :.-\t")
        k = re.sub(r"\s+", " ", k)
        if not k or len(k) > 60:
            return None
        if k in KISI_ETIKETLERI:
            return "tam"
        kel = k.split()
        if len(kel) > (5 if ayracli else 3):       # ayraçsız hücrede yalnız kısa etiket: uzun bir satır (başlık, unvan) etiket değildir
            return None
        if any(t in NUMARA_ANAHTARLARI for t in kel):
            return "sayi"
        if ayracli and any(t in KISI_ANAHTARLARI for t in kel):
            return "tam"
        return None

    def baslik_metni(self, metin: str) -> tuple[str, str | None]:
        """Başlık bölümü hücresi. ("Etiket: değer" ise etiket aynen, değer kipine göre). Döner: (yeni metin, sonraki hücre kipi)."""
        if not isinstance(metin, str) or not metin.strip():
            return metin, None
        ayrac = re.search(r"[:：]", metin)
        if ayrac:
            etiket, deger = metin[: ayrac.start()], metin[ayrac.end():]
            kip = self.etiket_kipi(etiket)
            tur = ozet_turu(ozet_etiketi(etiket))
            if tur:
                eski, self.gecerli_tur = self.gecerli_tur, tur
                try:
                    return self.metin(etiket) + metin[ayrac.start(): ayrac.end()] + self.metin(deger), None
                finally:
                    self.gecerli_tur = eski
            if kip and deger.strip():
                return metin[: ayrac.end()] + self.metin(deger, kip), None
            if kip and not deger.strip():
                return metin, kip
            return self.metin(etiket) + metin[ayrac.start(): ayrac.end()] + self.metin(deger), None
        kip = self.etiket_kipi(metin, ayracli=False)
        if kip and re.search(r"\d", metin):      # "Hesap No 12345678": etiket ve değer aynı hücrede, ayraçsız
            return self.metin(metin, "sayi" if kip == "sayi" else "normal"), None
        if kip:                      # yalnız etiket ("Hesap Sahibi"): değer yandaki hücrede
            return metin, kip
        return self.metin(metin), None
