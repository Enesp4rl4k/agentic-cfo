# Gerçek dosya desteği (pilot öncesi denetim, 2026-12)

Pilot müşteri ilk gün ön muhasebe aracından ve bankasından inen dosyaları yükleyecek. Bu belge, bunların bugün nasıl okunduğunu
söyler. **Önce dürüst özet: herhangi bir aracın ya da bankanın GERÇEK dışa aktarım başlık satırını herkese açık bir kaynaktan
doğrulayamadık.** Yardım sayfaları "Excel'e aktar" der ama sütun adlarını vermez; birkaçı erişimi reddeder. Bu yüzden aşağıdaki
"okunuyor" ifadeleri "genel şekilde bir dosyayı doğru okur" demektir, "şu aracın dosyasını okur" DEMEK DEĞİLDİR. Gerçek dosya gelince
`docs/pilot/ilk-gercek-ekstre-kontrol-listesi.md` izlenir.

Kanıt dosyaları: `backend/tests/fixtures/gercek_dosya_sekilleri/` (kaynak ve doğrulanan/varsayılan ayrımı o klasörün
README'sinde), testler `backend/tests/test_gercek_dosya_sekilleri.py`. Genel kodlama/ayraç/sayı/tarih/bakiye kapsamı
`docs/pilot/ekstre-destek-matrisi.md` ve `tests/fixtures/ekstre_sentetik/` (469 dosya) içindedir.

Durumlar: **okunuyor** (satırlar doğru okunur, doğrulanamayan satır nedeniyle bekler), **tutuluyor** (dosya tanınır ama satırların
hepsi ya da bir kısmı onay bekler), **reddediliyor** (dosya okunmaz, sade Türkçe neden söylenir), **denenemedi** (gerçek şekli
bilinmiyor).

## 1. Kaynak | biçim | durum | kanıt

| Kaynak | Biçim | Durum | Kanıt |
|---|---|---|---|
| Paraşüt | Satış/gider listesi Excel dışa aktarımı | **denenemedi** (başlıklar herkese açık değil). Genel "fatura listesi" şekli (Fatura No, Fatura Tarihi, Cari Ünvan, Matrah, KDV, Genel Toplam, Para Birimi, Vade) **reddediliyor** | `satis_faturalari_listesi.xlsx`; Paraşüt'ün Excel'e aktardığı: https://www.parasut.com/kullanim-kilavuzu/verileri-disari-aktarmak-silmek-ve-hesabi-sifirlamak |
| Paraşüt | Banka mutabakatı için ekstre yükleme | Paraşüt kendi tarafında tarih, açıklama, tutar, bakiye sütunlarını elle eşletiyor (arama özeti); bizde bu dört sütunlu genel tablo **okunuyor** | https://www.parasut.com/kullanim-kilavuzu/banka-mutabakati-yapmak (yalnız özet görüldü); `banka_xlsx_metin_hucreler.xlsx` |
| KolayBi | Cari/ürün listesi dışa aktarımı (.xlsx) | **denenemedi** | https://www.kolaybi.com/destek/cari-hesaplar (başlık yok) |
| BizimHesap | Herhangi bir dışa aktarım | **denenemedi** (herkese açık sayfa bulunamadı) | yok |
| Logo İşbaşı / Logo Go / Tiger | Mizan, muavin Excel | **denenemedi** (gerçek başlık yok). Genel mizan şekli **okunuyor** (önizleme, deftere yazılmaz) | `luca_mizan_ust_baslik_toplam.xlsx` (aynı şekil); https://cnbyazilim.com.tr/logo-excel-veri-aktarimi/ (başlık vermiyor) |
| Mikro | Muavin | **denenemedi**. Hesap kodlu (102 gibi) muavin şekli **okunuyor**; düzeltme aşağıda | `muavin_borc_alacak_bakiye.csv`; https://www.mikro.com.tr/muavin-defter-nedir-nasil-tutulur/ (yalnız genel sütun öğüdü) |
| Zirve | Muavin/mizan Excel | **denenemedi** | yok |
| Luca | Mizan | Genel şekil **okunuyor** (önizleme) | `luca_mizan_ust_baslik_toplam.xlsx`; https://mizananalizi.com/blog/luca-mizan-excel-aktarma-adim-adim (üçüncü taraf, doğrulanmamış) |
| Luca | Fatura içe aktarım şablonu (`TARIH, FT.NO, AÇIKLAMA, TOPLAM, MATRAH8, KDV8, MATRAH18, KDV18`) | **reddediliyor** (tutar sütunu tanınmaz; ne yükleneceği söylenir) | `luca_fatura_aktarim_sablonu.csv`; https://lucayazilim.freshdesk.com/support/solutions/articles/67000271379-01-02-11-excel-fatura-aktar-m- |
| Luca | Fiş içe aktarım şablonu (`Fiş No, Fiş Tarihi, Hesap Kodu, Borç, Alacak`) | **reddediliyor**. Eskiden "Mizan" diye tanınır, 4 hesaplı sahte bir mizan önizlemesi gösterirdi (düzeltildi) | `luca_fis_aktarim.xlsx`; https://lucayazilim.freshdesk.com/support/solutions/articles/67000267580-01-02-09-excel-veri-aktar-m- |
| Muhasebe programı | Cari ekstre (Tarih/Belge No/Açıklama/Borç/Alacak/Bakiye) | **tutuluyor**: banka ekstresi diye tanınır ama yön kanıtı yoktur, satırların hepsi "yön belirsiz" diye bekler. Sessiz yanlış okuma yok, yine de yüklenmemeli | `cari_ekstre_borc_alacak_bakiye.csv` |
| Herhangi bir araç | Gider listesi, tutar işaretsiz | **tutuluyor** (yön yok, tahmin edilmez) | `gider_listesi_tutar_isaretsiz.csv` |
| Bankalar (İş, Garanti BBVA, Akbank, Yapı Kredi, Ziraat, Halkbank, VakıfBank, QNB, Enpara, DenizBank, TEB) | Excel/CSV hesap hareketleri | Gerçek başlıklar için **denenemedi**. Genel şekiller **okunuyor**: üst blok, birleşik hücre, saatli tarih, metin hücre, sonda eksi, cp1254, `;`, Borç/Alacak, Bakiye, altta TOPLAM / TOPLAM GİRİŞ / ÇIKIŞ, kaymış tablo, hücre içi satır sonu | `banka_xlsx_ust_blok_toplam.xlsx`, `banka_xlsx_kaymis_cok_satirli.xlsx`, `banka_xlsx_metin_hucreler.xlsx`, `banka_csv_cp1254_sonda_eksi.csv` ve `ekstre_sentetik/` (banka adlı 17 sentetik dosya dahil); Garanti'de Excel indirme var: https://www.garantibbva.com.tr/en/corporate/digital-banking/single-page-technology |
| Bankalar | Başlığı iki satıra bölünmüş Excel ("Tutar" altında Borç/Alacak) | **tutuluyor**: hiçbir satır kabul edilmez, 4 satır = 4 bekleyen (tutar okunamıyor) | `banka_xlsx_iki_satirli_baslik.xlsx` |
| Bankalar | `.xls` (eski Excel ya da HTML tablosu) | **okunuyor** (2026-12 sonrası; sentetik dosyalarla). Önceden reddediliyordu | `banka_html_xls.xls`, `ekstre_sentetik/xls_eski_format.xls` |
| Bankalar | MT940 (İş, Akbank, Ziraat kurumsal müşterilere sunuyor) | **okunuyor** (SWIFT alan tanımlarına göre; gerçek banka dosyasıyla SINANMADI). Önceden reddediliyordu | `ekstre_sentetik/mt940_txt.txt`; https://www.isbank.com.tr/en/commercial/mt940 , https://www.akbank.com/kurumsal/nakit-yonetimi/e-hizmetler/elektronik-ekstre |
| Bankalar | Metin PDF ("Hesap Özeti", "Hesap Hareketleri") | **tutuluyor**, bkz. bölüm 3 | `banka_pdf_metin.pdf`, `banka_pdf_bilinmeyen_banka.pdf` |

## 2. Bu çalışmada pipeline'da düzeltilenler

1. **Banka hesabının muavini ters yönde kabul ediliyordu.** `Hesap Kodu` sütunlu bir tabloda satırı hesap planı okur ve bilanço
   hesabı için "borç = para çıktı" der. Bu, 100/101/102/103/108 (kasa, banka) için tersidir: bankanın borcu para girişidir. 102'li bir
   muavin (Mikro'nun blogunun tarif ettiği sütunlarla) hiçbir uyarı olmadan "Havale gelen" satırını gider, kirayı gelir yazıyordu.
   Artık nakit hesaplarında borç = giriş (`app/core/tdhp.py`); diğer bilanço hesapları (320 satıcıya ödeme = çıkış, 120 tahsilat
   = giriş) değişmedi.
2. **Fiş/yevmiye dökümü "Mizan" diye tanınıyordu** (Fiş No ya da Fiş Tarihi sütunu olan, satır başına bir kayıtlı tablo). Artık
   reddedilir ve nedeni söylenir (`recognize.py`).
3. **Altta "TOPLAM GİRİŞ / TOPLAM ÇIKIŞ / Toplam Borç / Toplam Alacak / Dönem Toplamı" yazan bankalarda bu satırlar**
   tarihsiz hareket gibi bekliyordu. Artık yalnız etiketten oluşan bu ifadeler özet sayılır, atlanır ve sayılır; tarihli ve tutarlı
   ise yine bekler (`app/parsers/direction.py`). "Toplam fatura ödemesi" gibi gerçek hareketler etkilenmez.
4. **Tanınmayan dosyanın iletisi** artık ne yüklenmesi gerektiğini söyler: banka ekstresi Excel/CSV, faturalar e-Fatura XML/PDF.
5. **PDF ekstre** satırları onay beklerken iletiye "Excel (.xlsx) ya da CSV yükleyin" önerisi eklenir.

## 3. PDF banka ekstresi bugün ne yapıyor

Dosya kapıdan "finansal belge" olarak geçer. Metin ayrı bir alt süreçte çıkarılır; sonra metin bir banka işaretine (Ziraat, İş,
Garanti, Akbank, Yapı Kredi, QNB, Enpara) göre bir ayrıştırıcıya gider. Ayrıştırıcı satırları okur; **yön ve para birimi
doğrulanamadığı için her satır onay bekler** (sınanan PDF'te `direction_file_unknown`, bakiye zinciri devreye girmedi). İşareti
tanınmayan bir bankanın PDF'i bazen muhasebe ayrıştırıcılarından birine (örn. "Logo Tiger") düşer ve satırlar `amount_uncertain`
ile bekler: sessiz kabul yok, ama ileti yanlış bir kaynak adı taşıyabilir. Halkbank, VakıfBank, DenizBank ve TEB için PDF
ayrıştırıcısı yok. Taranmış (resimli) PDF'ler OCR'a gider; sınanmadı.

**Gerçek destek ne ister:** (a) her banka için gerçek PDF örnekleri (şu an elimizde yok); (b) düzleştirilmiş metin üzerinde
regex yerine sözcük koordinatlarıyla satır/sütun çıkarma (PyMuPDF `words` ya da pdfplumber çizgi/tablo), çünkü Borç ve Alacak boş
hücreleri metinde kaybolur; (c) çok satırlı açıklama ve sayfa sonu tekrarı; (d) açılış bakiyesi çıpası ve bakiye zinciriyle yön
doğrulama; (e) Türkçe harf yazı tipi kodlamaları; (f) her banka için gerçek dosyayla test. Bu çalışmada yalnız (e)-dışı
yönlendirme iletisi eklendi.

## 4. Pilot müşteriye ne söylenecek (neyi dışa aktarsın)

- **Banka (hepsi):** internet şubesinden, hesap hareketlerini tarih aralığı seçerek **Excel (.xlsx) ya da CSV** olarak indirin.
  Bakiye sütunu olsun (yön doğrulaması ona dayanır). Her hesap/para birimi ayrı dosya. PDF yalnız başka seçenek yoksa.
  `.xls` ve MT940 de okunur ama gerçek banka dosyasıyla sınanmadı; önizlemeyi dikkatle kontrol edin.
- **Paraşüt, KolayBi, BizimHesap:** satış/gider/cari listelerini YÜKLEMEYİN (okunmaz). Bankanın ekstresini yükleyin; faturalar
  için e-Fatura/e-Arşiv XML ya da PDF yükleyin.
- **Logo İşbaşı/Go/Tiger, Mikro, Zirve, Luca:** mizan istiyorsanız Hesap Kodu, Hesap Adı, Borç, Alacak, Borç Bakiye, Alacak Bakiye
  sütunlu **mizan** (hesap başına bir satır) yükleyin; önizlenir, deftere yazılmaz. Fiş, yevmiye ya da cari ekstre dökümü
  yüklemeyin. Banka hesabının (102) muavinini yüklerseniz AYNI hesabın ekstresini ayrıca yüklemeyin (aynı hareket iki kez
  sayılır).
- **Excel dosyalarında** başlık satırını, dönem ve bakiye satırlarını silmeyin; dosyayı elle düzenlemeyin.

## 5. Açık kalanlar

- Hiçbir aracın ya da bankanın gerçek dışa aktarım başlığı doğrulanmadı. İlk gerçek dosya gelince her biri bir fixture olur.
- Cari ekstre ve muavin, sütunlarından banka ekstresinden ayırt edilemez; cari ekstre bekler, 102 dışı hesap kodlu muavinlerin
  tek-girişli "nakit tarafı" okuması basitleştirmedir (bilanço hesaplarında borç = çıkış). Müşteriye yüklememesi söylenir.
- İki satırlı (birleşik üstbaşlıklı) tablo başlığı okunmuyor; tamamı bekliyor. Gerçek bir bankanın bunu yaptığı doğrulanırsa
  `tabloyu_bul` iki satırı birleştirmeli.
- PDF yönü/para birimi doğrulaması ve PDF ayrıştırıcısı olmayan bankalar (bölüm 3). İşareti tanınmayan banka PDF'inde iletideki
  kaynak adı yanlış olabilir.
- Taranmış PDF, `.xls` içindeki gerçek OLE ve HTML dosyalarının gerçek bankalardan geldiği doğrulanmadı.
- Fatura listesi okuma (Paraşüt/KolayBi satış listesi) ürün kararı bekliyor; bugün reddedilir.
