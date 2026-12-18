"""Açık fatura / cari vade listesi: bir tablo, ekstre biçimli satırlara çevrilir; önizleme ile kayıt AYNI okumadan gelir.

Bir açık kalem listesinde her satır ödenmemiş bir faturadır: kim (cari), hangi belge (fatura no), ne zaman kesildi (tarih),
ne zaman vadesi doluyor (vade), ne kadar (tutar ya da kalan). Hangi başlığın hangi rol olduğunu `schemas.ACIK_KALEM` söyler
(tek eş anlamlı tablo); bu modül o rolleri bulur ve her satırı, ekstre okuyucusunun (`rows._try_parse_csv`) tanıdığı sütun
adlarıyla yeniden yazar: `tarih, açıklama, tutar, tip, para birimi, fatura no, cari, vade` (ya da tutar yerine `borç`,
`alacak`). Tarih ve tutar hücrelerini yine tek rutin (`dosya_sinyalleri.satirlari_coz`) okur; yön için tek kural vardır:
`tür` sütunundaki söz (ya da borç/alacak sütunları) ekstredeki yön çözücüye aynen gider, "Borç/Alacak" gibi hangi defterin
bakış açısı olduğu belli olmayan sözlerde dosya tek bir soruyla bekler, hiçbir şey tahmin edilmez.

Üstteki başlık satırları (`tabloyu_bul`) ve alttaki toplam satırları kalem değildir: toplam satırı burada işaretlenir
(`toplam_satirlari`) ve açıklaması "Toplam" olarak yazılır, böylece okuyucu onu özet satırı sayıp atlar ve atlanan satırlar
arasında söyler; hiçbir zaman açık kalem olmaz.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from app.services.ingest import schemas as S
from app.services.ingest.table import Tablo, anahtar, bos, is_summary_line, tarih

# Ekstre okuyucusunun (rows._fatura_alanlari) belge no / cari / vade için baktığı sütun adları: tek kaynak burası.
FATURA_NO_ANAHTARLARI = ("fatura no", "invoice_no", "invoice no", "document_id")
CARI_ANAHTARLARI = ("cari", "counterparty", "musteri tedarikci", "karsi taraf adi")
VADE_ANAHTARLARI = ("vade", "vade tarihi", "due_date", "due date")
OKUNAN_ANAHTARLAR = frozenset((*FATURA_NO_ANAHTARLARI, *CARI_ANAHTARLARI, *VADE_ANAHTARLARI))

# Okuyucunun tanıdığı alan adı bu sütun için KULLANILMADIysa, sütun bu önekle saklanır: hiçbir şey onu sessizce okumaz.
KULLANILMAYAN = "kullanılmayan: "

_SATIS = frozenset({"satis", "satis faturasi", "satis fatura"})
_ALIS = frozenset({"alis", "alis faturasi", "alis fatura"})
_ROL_SIRASI = ("cari", "vade", "fatura no", "tarih", "açıklama", "tutar", "kalan", "borç", "alacak", "tür", "para birimi")
_ESLER: dict[str, str] = {anahtar(e): a.ad for a in S.SEMA_BY_TUR[S.ACIK_KALEM].alanlar for e in a.esler}


@dataclass
class AcikKalemOkuma:
    tablo: Tablo                   # ekstre biçimli, 1:1 satır (aynı sıra, aynı sayı)
    eslesme: dict[str, str]        # rol -> dosyanın kendi başlığı (önizlemenin "sütunlar nasıl anlaşıldı" bölümü)
    tutar_kaynagi: str | None      # "tutar" | "kalan" | "borç/alacak" | None


def roller(basliklar: list[str]) -> dict[str, int]:
    """Rol -> sütun sırası; aynı role düşen ilk sütun kazanır, ötekiler "olduğu gibi saklanır" (önizlemede söylenir)."""
    bulunan: dict[str, int] = {}
    for i, h in enumerate(basliklar):
        rol = _ESLER.get(anahtar(h)) if h else None
        if rol and rol not in bulunan:
            bulunan[rol] = i
    return bulunan


def _metin(v: Any) -> str:
    if bos(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _vade(v: Any) -> str:
    """ISO tarih; okunamayan hücre YAZILDIĞI GİBİ gider (okuyucu onu "vade okunamadı" diye bekletir)."""
    return "" if bos(v) else (tarih(v) or _metin(v))


def _yon(v: Any) -> str:
    """Satış → gelir, alış → gider; başka her söz yön çözücüye olduğu gibi gider."""
    metin = _metin(v)
    k = anahtar(metin)
    if k in _SATIS:
        return "gelir"
    if k in _ALIS:
        return "gider"
    return metin


# Başlığı yönü kendisi söyleyen cari sütunu: "Müşteri" listesindeki her satır alacaktır. "Tedarikçi" listesi (borç) BİLEREK
# burada yok: yalnız giderden oluşan dosyada P&L'in geliri sıfırdır, `pnl_agent` güveni 0,50'ye çeker ve çalışma sahibin onayına
# bekler (pilot provası 5'te ölçüldü); soru sormak o bekletmeden daha hafif. "Alıcı" / "Satıcı" / "Firma" / "Cari" yön söylemez.
_MUSTERI_BASLIKLARI = frozenset({"musteri", "musteri adi", "musteri unvani", "customer", "customer name"})


def baslik_yonu(cari_basligi: str | None) -> str | None:
    """Cari sütununun başlığı alacağı kanıtlıyorsa "gelir" (müşteri), yoksa None (soru sorulur)."""
    k = anahtar(cari_basligi) if cari_basligi else ""
    return "gelir" if k in _MUSTERI_BASLIKLARI else None


def _ozet_etiketi(hucreler: list[str]) -> str | None:
    return next((h for h in hucreler if h and is_summary_line(h)), None)


def _toplam_mu(cari: str, no: str, vade: str, tarih_hucresi: str, tutarli: bool, aciklama: str) -> str | None:
    """Toplam / özet satırının etiketi, değilse None: bir hücresi özet sözüdür ("Genel Toplam") ya da tutarı olan ama cari,
    belge no, tarih ve vadesi olmayan satır (etiketsiz toplam)."""
    etiket = _ozet_etiketi([cari, no, tarih_hucresi, aciklama])
    if etiket is not None:
        return etiket
    return "Toplam" if tutarli and not (cari or no or vade or tarih_hucresi) else None


def _tutar_sutunu(rol: dict[str, int]) -> tuple[str | None, str]:
    """(kullanılan rol, kaynak adı): kalan (açık tutar) fatura tutarından önce gelir; ayrı borç/alacak sütunları yön taşır."""
    for ad in ("kalan", "tutar"):
        if ad in rol:
            return ad, ad
    return (None, "borç/alacak") if ("borç" in rol or "alacak" in rol) else (None, "")


def _cikti_rolleri(ayri: bool) -> tuple[str, ...]:
    """Çıktıya giren roller: yalnız bunlar "okundu" sayılır, ötekiler olduğu gibi (kullanılmayan olarak) saklanır."""
    return ("tarih", "açıklama", "borç", "alacak", "para birimi", "fatura no", "cari", "vade") if ayri else (
        "tarih", "açıklama", "tutar", "kalan", "tür", "para birimi", "fatura no", "cari", "vade")


def _cikti_basliklari(basliklar: list[str], kullanilan: set[int], ayri: bool) -> list[str]:
    ust = ["tarih", "açıklama", *(["borç", "alacak"] if ayri else ["tutar", "tip"]), "para birimi", "fatura no", "cari", "vade"]
    return [*ust, *((KULLANILMAYAN + h) if h else "" for i, h in enumerate(basliklar) if i not in kullanilan)]


def _satir(row: list[Any], rol: dict[str, int], tutar_rol: str | None, ayri: bool, kullanilan: set[int],
           baslik_yon: str | None = None) -> tuple[list[Any], str | None]:
    def hucre(ad: str) -> Any:
        i = rol.get(ad)
        return row[i] if i is not None and i < len(row) else None

    cari, no, vade = _metin(hucre("cari")), _metin(hucre("fatura no")), _vade(hucre("vade"))
    aciklama = _metin(hucre("açıklama")) or " ".join(x for x in (cari, no) if x)
    tarih_hucresi = hucre("tarih")
    tutarlar = [hucre(ad) for ad in (("borç", "alacak") if ayri else (tutar_rol,)) if ad]
    etiket = _toplam_mu(cari, no, vade, _metin(tarih_hucresi), any(not bos(t) for t in tutarlar), _metin(hucre("açıklama")))
    yon = [] if ayri else [_yon(hucre("tür")) or ((baslik_yon or "") if cari else "")]
    govde = [tarih_hucresi, aciklama, *tutarlar, *yon, _metin(hucre("para birimi")), no, cari, vade]
    if etiket is not None:                       # toplam satırı: tarihi, belgesi, carisi, vadesi yok; açıklaması etiketi
        govde[0], govde[1] = None, etiket
        govde[-3:] = ["", "", ""]
    return [*govde, *(row[i] for i in range(len(row)) if i not in kullanilan)], etiket


def oku(tablo: Tablo) -> AcikKalemOkuma:
    """Açık kalem tablosunu ekstre biçimine çevir. Satır sayısı ve sırası aynı kalır (önizleme dosya satırını söyler)."""
    bulunan = roller(tablo.basliklar)
    tutar_rol, kaynak = _tutar_sutunu(bulunan)
    ayri = tutar_rol is None
    # `kalan` ve `tutar`'dan yalnız seçilen okunur; öteki sütun "kullanılmayan" olarak saklanır ve önizlemede öyle söylenir.
    secilen = {ad for ad in _cikti_rolleri(ayri) if ad in bulunan and (ad not in ("tutar", "kalan") or ad == tutar_rol)}
    rol = {ad: bulunan[ad] for ad in secilen}
    kullanilan = set(rol.values())
    satirlar: list[list[Any]] = []
    toplam = set(tablo.toplam_satirlari)
    # Yön sütunu yoksa ve başlık yönü söylüyorsa her satırın yönü odur; "tür" sütunu varsa onun boş hücresi de sorulur.
    baslik_yon = None if ayri or "tür" in rol else baslik_yonu(tablo.basliklar[rol["cari"]] if "cari" in rol else None)
    for n, row in enumerate(tablo.satirlar):
        yeni, etiket = _satir(row, rol, tutar_rol, ayri, kullanilan, baslik_yon)
        if etiket is not None:
            toplam.add(n)
        satirlar.append(yeni)
    eslesme = {ad: tablo.basliklar[i] for ad, i in sorted(rol.items(), key=lambda kv: _ROL_SIRASI.index(kv[0]))}
    yeni_tablo = replace(tablo, basliklar=_cikti_basliklari(tablo.basliklar, kullanilan, ayri), satirlar=satirlar,
                         toplam_satirlari=frozenset(toplam))
    return AcikKalemOkuma(yeni_tablo, eslesme, kaynak or None)


def kullanilmayan_basliklar(tablo: Tablo, okuma: AcikKalemOkuma) -> list[str]:
    """Dosyanın okunmayan sütunları (önizlemede "tanınmadı, olduğu gibi saklanır")."""
    kullanilan = set(okuma.eslesme.values())
    return [h for h in tablo.basliklar if h and h not in kullanilan]
