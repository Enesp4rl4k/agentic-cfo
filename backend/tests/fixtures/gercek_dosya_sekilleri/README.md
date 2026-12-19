# Gerçek dosya şekilleri (sentetik)

Pilot müşterinin ilk gün yükleyeceği dosya türleri için KURGUSAL dosyalar. Şirketler, kişiler, IBAN'lar uydurmadır.
`python uret.py` hepsini yeniden üretir. Testler: `backend/tests/test_gercek_dosya_sekilleri.py`.

**Dürüst durum (2026-12, yalnız herkese açık sayfalar tarandı; giriş yapılmadı, dosya indirilmedi):** hiçbir ön muhasebe aracının
ya da bankanın GERÇEK dışa aktarım başlık satırı herkese açık bir sayfada doğrulanamadı. Paraşüt, KolayBi, BizimHesap, Logo İşbaşı,
Mikro, Zirve ve bankalar için sütun adları bulunamadı (çoğu yardım sayfası yalnızca "Excel'e aktar" der, ya da erişimi reddeder).
Bu yüzden aşağıdaki hiçbir dosya "Paraşüt formatı", "Garanti formatı" diye adlandırılmadı. Kaynağı olan tek şey Luca'nın
İÇE aktarım şablonlarının alan adları; kalanı genel düzen varsayımıdır ve öyle etiketlenmiştir.

| Dosya | Ne taklit ediyor | Kaynak (URL) | Doğrulanan | Varsayılan |
|---|---|---|---|---|
| `luca_fatura_aktarim_sablonu.csv` | Luca fatura içe aktarım şablonu | https://lucayazilim.freshdesk.com/support/solutions/articles/67000271379-01-02-11-excel-fatura-aktar-m- | Başlıklar `TARIH, FT.NO, AÇIKLAMA, TOPLAM, MATRAH8, KDV8, MATRAH18, KDV18`; virgülle ayrılmış CSV; ondalık nokta | Satır değerleri; dosya bir DIŞA aktarım değil, içe aktarım şablonu |
| `luca_fis_aktarim.xlsx` | Luca fiş (yevmiye) içe aktarım şablonu | https://lucayazilim.freshdesk.com/support/solutions/articles/67000267580-01-02-09-excel-veri-aktar-m- | Zorunlu alanlar `Fiş No, Fiş Tarihi, Hesap Kodu, Borç, Alacak`; aynı fiş no + tarih tek fiş | `Açıklama` sütunu, sütun sırası, tarih hücre türü |
| `luca_mizan_ust_baslik_toplam.xlsx` | Mizan: üstte firma/dönem satırları, altta toplam | https://mizananalizi.com/blog/luca-mizan-excel-aktarma-adim-adim (üçüncü taraf blog) | Yalnız blogun söylediği: `Hesap Kodu, Hesap Adı, Borç, Alacak, Borç Bakiye, Alacak Bakiye`, üstte başlık satırları, altta toplam | Hepsi doğrulanmamış; gerçek Luca dosyası görülmedi |
| `muavin_borc_alacak_bakiye.csv` | Banka hesabının (102) muavini | https://www.mikro.com.tr/muavin-defter-nedir-nasil-tutulur/ | Yalnız genel öğüt: tarih, fiş türü/no, hesap kodu, açıklama, borç, alacak, bakiye | Sütun sırası, ayraç, sayı biçimi; bu bir Mikro dışa aktarımı DEĞİL |
| `cari_ekstre_borc_alacak_bakiye.csv` | Müşteri/tedarikçi cari ekstresi | yok | Hiçbiri | Tüm düzen (genel Tarih/Belge No/Açıklama/Borç/Alacak/Bakiye) |
| `satis_faturalari_listesi.xlsx` | Ön muhasebe satış faturası listesi | yok (Paraşüt/KolayBi sayfaları sütun listesi vermiyor) | Yalnız: Paraşüt satış faturalarını Excel'e aktarabiliyor (https://www.parasut.com/kullanim-kilavuzu/verileri-disari-aktarmak-silmek-ve-hesabi-sifirlamak) | Tüm başlıklar |
| `gider_listesi_tutar_isaretsiz.csv` | Gider listesi (tutar işaretsiz) | yok | Hiçbiri | Tüm düzen |
| `banka_xlsx_ust_blok_toplam.xlsx` | Üstte hesap sahibi/IBAN/dönem (birleşik hücre), saatli tarih hücresi, Borç/Alacak/Bakiye, altta TOPLAM ve Kapanış Bakiyesi | yok | Hiçbiri (Garanti'nin internet şubesinde "Excel" indirme olduğu doğrulandı: https://www.garantibbva.com.tr/en/corporate/digital-banking/single-page-technology, başlıklar değil) | Tüm düzen; genel bir banka Excel'i şekli |
| `banka_xlsx_kaymis_cok_satirli.xlsx` | Tablo B4'ten başlar, başlıkta bölünmez boşluk, açıklamada satır sonu, altta TOPLAM GİRİŞ / TOPLAM ÇIKIŞ | yok | Hiçbiri | Tüm düzen (genel, Excel dışa aktarımlarında sık görülen sapmalar) |
| `banka_xlsx_metin_hucreler.xlsx` | Tarih ve tutar METİN hücresi ("1.250,00") | yok | Hiçbiri | Tüm düzen |
| `banka_xlsx_iki_satirli_baslik.xlsx` | Birleşik "Tutar" üstbaşlığı, altında Borç / Alacak | yok | Hiçbiri | Tüm düzen; bugün OKUNMAZ, tamamı bekler |
| `banka_csv_cp1254_sonda_eksi.csv` | `;` ayraçlı, Windows-1254, üst blok, saatli tarih, sonda eksi (`7.500,00-`), Dekont No | https://pypi.org/project/ekstre/ (zayıf kaynak: yazarın kendi varsayımları, gerçek bankadan değil) | Hiçbiri | Hepsi |
| `banka_html_xls.xls` | HTML tablosu, uzantısı .xls | aynı (zayıf) kaynak | Hiçbiri | Hepsi; gerçek bir bankanın böyle dosya verdiği doğrulanmadı |
| `banka_pdf_metin.pdf` | Enpara adlı, metin PDF'i, Tarih/Açıklama/Tutar/Bakiye | https://chillmatin.github.io/enpara-transactions-parser/docs/ ("Enpara Hesap Hareketleri.pdf" adlı PDF'ler okunuyor, iki PDF türü var) | Yalnız dosya adı ve iki türün varlığı | Sütunlar, yazı tipi, ASCII metin (PDF aracı Türkçe harf basmaz) |
| `banka_pdf_bilinmeyen_banka.pdf` | Ayrıştırıcısı olmayan bir bankanın metin PDF'i; sütunlarından tanınır, bakiye zincirinin kanıtladığı 2 satır okunur, ilk satır bekler | yok | Hiçbiri | Hepsi |

MT940 (İş Bankası https://www.isbank.com.tr/en/commercial/mt940, Akbank https://www.akbank.com/kurumsal/nakit-yonetimi/e-hizmetler/elektronik-ekstre
ve Ziraat bunu kurumsal müşterilere sunar) için fixture `ekstre_sentetik/mt940_txt.txt` (reddedilir); burada tekrarlanmadı.

Kodlama, ayraç, sayı/tarih biçimi, Borç/Alacak ve işaretli tutar, bakiye zinciri, çok sayfa ve üst satır varyantlarının geniş kapsamı
`ekstre_sentetik/` (469 dosya) ve `xlsx_statements/` altındadır; bu klasör onların yerine geçmez, yalnız o derlemin kapsamadığı
araç/PDF/muhasebe şekillerini ekler.
