# ruff: noqa: SIM905  (sözcük listeleri okunaklı kalsın diye çok satırlı metin + split())
"""Açıklama metinlerinde AYNEN kalan sözcükler: işlem türü, özet ve genel bankacılık sözcükleri.

Burada olmayan her harf dizisi bir ad (kişi, şirket, yer, ürün) sayılır ve takma bir sözcükle değişir:
emin olunamayan maskelenir (ve sayılır), sessizce bırakılmaz. Listeye YALNIZ ad olamayacak sözcükler girer
("kara", "demir", "çelik", "yıldız", "aslan" gibi soyadı da olabilen sözcükler bilerek yoktur).
"""
from __future__ import annotations

_TR = str.maketrans({
    "İ": "i", "I": "i", "ı": "i", "Ş": "s", "ş": "s", "Ğ": "g", "ğ": "g", "Ü": "u", "ü": "u",
    "Ö": "o", "ö": "o", "Ç": "c", "ç": "c", "Â": "a", "â": "a", "Î": "i", "î": "i", "Û": "u", "û": "u",
})


def katla(metin: str) -> str:
    """Türkçe harfleri sadeleştirip küçültür: "İŞLEM" -> "islem". Karşılaştırma için; çıktıya yazılmaz."""
    return metin.translate(_TR).lower()


# Çekim eki alabilen (4+ harfli) kökler: "kira" -> "kirasi", "kiralari"...
_KOKLER = """
havale eft fast pos swift virman transfer maas maaslar kdv sgk muhtasar vergi vergisi stopaj kira odeme odemesi tahsilat
tahsilati gelen giden giris cikis iade komisyon masraf faiz kesinti bsmv fatura nakit kredi karti kart atm internet mobil
sube hesap hesabi bakiye bakiyesi devir devreden acilis kapanis toplam genel borc alacak tutar tarih aciklama valor
referans dekont numara numarasi ucret aidat prim sigorta elektrik dogalgaz telefon abonelik market akaryakit yemek personel
calisan avans harcirah hizmet bedeli alim satim satis nakliye kargo ihracat ithalat doviz para birimi hareket hareketleri
ekstre ekstresi ozet sayfa belge bilgi amacli amaclidir cari ticari banka bankasi mevduat vadeli vadesiz donem kayit
duzeltme iptal mahsup kapama aylik yillik gunluk haftalik taksit gider gelir islem islemi tahsil odendi odenen
ozel firma sirket yetkili musteri tedarikci fis tur turu tip kanal borcu alacagi tamamlandi basarili beklemede
masrafi cekim yatirma yatirim cekme yatan cekilen kullanim limit limiti ekleme eksik fazla fark farki mutabakat
gecikme cezasi harc harci stopaji kredisi kartlari odemeleri tahsilati cekler cek senet senedi teminat depozito
aracilik saklama kurulus kayitli mukellef mukellefi beyanname ihtarname tebligat icra haciz
""".split()

# Çekim eki almayan kısa / sabit sözcükler (ve para birimi, banka, tüzel kişilik ekleri).
_SABIT = """
ref rf tl try trl usd eur gbp chf jpy ve ile icin ay yil gun no tc vkn tckn vd kk hs hsp tel gsm fax adr cad sok mah apt blok
kat daire su is as ltd sti san tic anonim sirketi limited koll ort kolektif holding a b c d e f g h i j k l m n o p q r s
t u v w x y z ba dr cr db cb tr de en
ziraat akbank garanti bbva isbank yapi qnb finansbank vakifbank vakif halkbank halk denizbank teb ing enpara kuveyt turk
albaraka fibabanka odeabank sekerbank papara finans seker fiba odea
ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik
payment transfer invoice salary rent tax fee fees refund interest incoming outgoing cash deposit withdrawal balance
total opening closing description date amount debit credit account statement bank branch currency reference type
from to of the and for commission charge fx sepa visa mastercard amex wire ach iban bic day month year
tarafindan arasi nolu hesaplarim hesaplar ayi yili ay sonu basi sonu vade vadesi kapanisi acilisi
bu bir veya olarak olan her tum kadar daha cok az yok var gibi sadece yalnizca ancak ama fakat sayin saygilar
sahibi unvan unvani adi soyadi soyad adres adresi yetkili firma isim dairesi eposta cep faks
mahsup tahsil tediye
gonderen alici aciklamasi detay detayi mesaj not notu bilgilendirme duyuru
""".split()

_EKLER = ("", "i", "si", "u", "su", "lar", "ler", "lari", "leri", "dan", "den", "tan", "ten", "in", "nin", "ini", "ni", "ndan",
          "nden", "sini", "lara", "lere")


def _kur() -> frozenset[str]:
    s = set(_SABIT)
    for kok in _KOKLER:
        s.add(kok)
        if len(kok) >= 4:
            s.update(kok + ek for ek in _EKLER)
    return frozenset(s)


KORUNAN: frozenset[str] = _kur()

# Tüzel kişilik ekleri: 'tam' kipte (ad alanı) bile yerinde kalır.
TUZEL: frozenset[str] = frozenset("as ltd sti san tic anonim sirketi limited koll ort kolektif holding a s".split())

# Başlık bölümündeki "etiket: değer" etiketleri (katlanmış). Değerin KİŞİYİ ya da yeri anlattığı etiketler:
KISI_ETIKETLERI: frozenset[str] = frozenset({
    "hesap sahibi", "hesap sahibi unvani", "hesap sahibinin adi", "unvan", "unvani", "musteri", "musteri adi",
    "musteri unvani", "musteri adi soyadi", "ad soyad", "adi soyadi", "adi", "ad", "soyad", "sube", "sube adi",
    "adres", "adresi", "yetkili", "hesap adi", "firma", "firma adi", "firma unvani", "sirket", "sirket adi",
    "sirket unvani", "kisi", "sahip", "vergi dairesi", "banka sube", "il", "ilce", "sehir", "isim", "kurum",
    "kurum adi", "isletme", "isletme adi",
})
# Değerin bir numara olduğu etiketler (içindeki 2+ haneli her rakam dizisi maskelenir):
NUMARA_ANAHTARLARI = ("no", "numara", "numarasi", "kod", "kodu", "iban", "tel", "telefon", "gsm", "posta", "mail",
                      "vkn", "tckn", "kimlik", "sicil", "cep", "faks", "fax")
# Etiketin sözcüklerinden biri bunlardan ise değer bir ad/yer/adrestir:
KISI_ANAHTARLARI = ("sahibi", "unvan", "unvani", "adi", "soyadi", "soyad", "isim", "adres", "adresi", "sube", "subesi", "firma",
                    "sirket", "yetkili", "musteri", "kurum", "isletme", "lehdar", "kisi")


# ── Özet satırı etiketleri (ürünün okuyucusu bu sözcüklerle devir/toplam satırını tanır; AYNEN kalmalı) ──
OZET_ETIKETLERI: frozenset[str] = frozenset({
    "devreden bakiye", "devir bakiye", "devreden", "devir", "toplam", "ara toplam", "genel toplam", "devreden bakiyesi",
    "donem sonu bakiye", "donem sonu bakiyesi", "acilis bakiyesi", "acilis bakiye", "kapanis bakiyesi", "kapanis bakiye",
    "opening balance", "closing balance", "balance forward", "brought forward", "total", "subtotal", "grand total",
    "toplam giris", "toplam cikis", "toplam borc", "toplam alacak", "toplam giren", "toplam cikan", "toplam gelen",
    "toplam giden", "donem toplami", "donem toplam", "donem sonu toplami", "total debit", "total credit",
    "total debits", "total credits", "onceki bakiye", "onceki donem bakiyesi", "sayfa toplami", "aktarilan bakiye",
    "sonraki sayfaya devir", "onceki sayfadan devir", "acilis", "kapanis", "bakiye", "donem basi bakiye",
    "donem basi bakiyesi", "gun sonu bakiye", "gun sonu bakiyesi",
})
_PARA_SOZCUKLERI = frozenset({"tl", "try", "usd", "eur", "gbp", "trl"})


def ozet_etiketi(metin: str) -> str | None:
    """Hücre bir özet etiketiyse ("Kapanış Bakiyesi", "Kapanış Bakiyesi: 5.999,75 TL") katlanmış etiketi, değilse None."""
    if not isinstance(metin, str) or len(metin) > 200 or not metin.strip():
        return None
    kelimeler = katla(metin).replace(":", " ").replace(";", " ").split()
    while kelimeler and (any(c.isdigit() for c in kelimeler[-1]) or kelimeler[-1] in _PARA_SOZCUKLERI):
        kelimeler.pop()
    et = " ".join(kelimeler)
    return et if et in OZET_ETIKETLERI else None


def ozet_turu(etiket: str | None) -> str | None:
    """acilis | kapanis | toplam_borc | toplam_alacak | toplam | ara (sayfa devri) | bakiye."""
    if not etiket:
        return None
    if "sonraki" in etiket:
        return "ara"
    if "toplam" in etiket or "total" in etiket:
        if any(w in etiket for w in ("borc", "cikis", "cikan", "giden", "debit")):
            return "toplam_borc"
        if any(w in etiket for w in ("alacak", "giris", "giren", "gelen", "credit")):
            return "toplam_alacak"
        return "toplam"
    if any(w in etiket for w in ("kapanis", "closing", "donem sonu", "gun sonu")):
        return "kapanis"
    if any(w in etiket for w in ("acilis", "devreden", "onceki", "opening", "brought", "forward", "donem basi", "aktarilan")) \
            or etiket in ("devir", "devir bakiye"):
        return "acilis"
    return "bakiye"
