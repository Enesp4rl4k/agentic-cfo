# Banka ekstresi biçimleri: kapsam matrisi (pilotun ilk gerçek dosyası öncesi)

Durum: 2026-12-18. Test: `backend/tests/test_banka_bicimleri.py`, dosyalar: `backend/tests/fixtures/banka_bicimleri/`
(üreteç: `backend/tests/banka_bicim_ornekleri.py`). Bu belge `ekstre-destek-matrisi.md` ile birlikte okunur; o belge
genel okuyucuyu, bu belge bir bankadan inen dosyanın zor yanlarını anlatır.

> **Dürüst uyarı.** Elimizde gerçek bir banka dosyası yok ve aranmadı. Aşağıdaki dosyalar KURGUDUR: şirket adları
> uydurma, tutarlar yuvarlak. Banka adı taşıyan satırlar yalnız o bankanın olası düzen özelliklerini (sütun adı, ayraç,
> işaret biçimi, kodlama) taklit eder; bankaların GERÇEK düzeninden emin değilim, bu yüzden her banka satırında
> "gerçek dosya gerekir" yazıyor.

Her dosyada aynı dört hareket var: açılış 1.000,00; +5.000,00; -1.250,50; -750,00; +2.000,25; kapanış 5.999,75.
Her dosya için sınanan: her para satırı doğru işaret/kuruş/tarih/para birimiyle kabul edilir; açılış + hareketler =
kapanış ve ekstrenin bakiye zinciri bunu doğrular; emin olunamayan satır nedeniyle bekler; para birimi sessizce
konmaz; toplam/altbilgi satırı hareket sayılmaz.

Durum sözlüğü: **okunuyor** · **bekletiliyor (doğru)** = emin olunamıyor, kişiye soruluyor, tahmin edilmiyor ·
**yanlış okunuyordu, düzeltildi** · **emin değilim: gerçek dosya gerekir**.

## 1. Zor durumlar

| # | Durum | Dosya türü | Sonuç |
|---|---|---|---|
| 1 | Üstte logo, firma adı, IBAN, dönem bloğu; altta toplam satırı | csv, xlsx | okunuyor |
| 2 | Türkçe sayı `1.234,56` | csv, xlsx | okunuyor |
| 3 | Nokta ondalık `1250.50` ve `1,250.50` | csv | okunuyor |
| 4 | Ayrı Borç / Alacak sütunları | csv, xlsx | okunuyor |
| 5 | Tek işaretli tutar sütunu | csv, xlsx | okunuyor (işareti bakiye zinciri doğrular) |
| 6 | Mutlak tutar + B/A bayrağı | csv (TAB) | okunuyor; B/A anlamı bakiyeye ters ise **bekletiliyor (doğru)** |
| 7 | Yürüyen bakiye sütunu, başlığı `Bakiye (TL)` / `Bakiye TL` | csv, xlsx | **yanlış okunuyordu, düzeltildi** (satırlar doğruydu ama bakiye düşüyor, kapanış doğrulanmıyordu) |
| 8 | Tarih `GG.AA.YYYY`, `GG/AA/YYYY` (günü 13+ olan kanıtlı), Excel seri numarası, saatli tarih | csv, xlsx | okunuyor |
| 9 | `GG/AA/YYYY` ve hepsi 1-12 arası (gün mü ay mı belli değil) | csv | **bekletiliyor (doğru)** |
| 10 | Valör sütunu işlem tarihinin yanında | csv, xlsx | okunuyor (tarih = işlem tarihi) |
| 11 | Çok satırlı açıklama: hücre içinde satır sonu | xlsx | okunuyor |
| 12 | Çok satırlı açıklama: tırnak içinde satır sonu | csv | **yanlış okunuyordu, düzeltildi** (dosya tanınmıyor, 4 satır bakiyesiz kabul + 13 anlamsız bekleyen satır) |
| 13 | Altbilgi: Toplam Borç/Alacak, Genel Toplam, Kapanış Bakiyesi | csv, xlsx | okunuyor (hareket sayılmaz, listelenir) |
| 14 | Altbilgi: `Sayfa 1 / 1`, yasal not (tek hücreli metin) | csv | **yanlış okunuyordu, düzeltildi** (kişiye "incelemenizi bekliyor" diye çıkıyordu; booking yoktu) |
| 15 | UTF-8 BOM, Windows-1254, ISO-8859-9 | csv | okunuyor |
| 16 | Ayraç `;`, TAB, `,` | csv | okunuyor |
| 17 | IBAN ve para birimi başlık bloğunda, sütun yok | csv, xlsx | okunuyor |
| 18 | Döviz hesabı USD / EUR (başlık bloğundan) | csv, xlsx, MT940 | okunuyor (kuruluş tabanı TRY olsa da USD kalır) |
| 19 | USD hesabı + `Kur` + `TL Karşılığı` sütunu | csv | **bekletiliyor (doğru)** (iki para birimi kanıtı) |
| 20 | Para birimi dosyada hiç yok | csv | kuruluş tabanı yoksa **bekletiliyor (doğru)**; taban varsa kabul ve "varsayım" işaretli |
| 21 | Hareketi olmayan ekstre (başlık bloğu + sütun başlığı) | csv | **yanlış okunuyordu, düzeltildi** (dönem satırından sıfır tutarlı bekleyen satır uyduruluyordu; şimdi "tabloda hareket yok") |
| 22 | En yeni satır üstte | csv, xlsx | okunuyor |
| 23 | Bir tutar hücresi okunamıyor (4 satırlık dosya) | csv | **bekletiliyor (doğru)**: işaret kuralı kanıtlanamaz, dosya bekler. Büyük dosyada yalnız o satır bekler (`test_ekstre_tek_bozuk_satir`) |
| 24 | Başlık adları: `İşlem Açıklaması`, `Tutar (TL)`, `İşlem Tutarı`, `Tarih/Saat`, büyük harf | csv | okunuyor |
| 25 | Başlık adları: `Hareket Açıklaması`, `Açıklama / Detay` | csv | **yanlış okunuyordu, düzeltildi** (tutar doğruydu, açıklama boş kabul ediliyordu) |
| 26 | MT940: TRY, çok satırlı `:86:`, USD hesabı | .sta/.txt | okunuyor |
| 27 | MT940: kapanış bakiyesi hareketlerden 1 kuruş farklı | .sta | okunuyor; mutabakat "tutmuyor" ve farkı söyler, düzeltilmez |
| 28 | Muhasebe / e-Defter benzeri döküm (102 Bankalar, Borç = giriş, bakiye `1.000,00 B`, Genel Toplam) | csv | okunuyor |
| 29 | Eski `.xls` ve HTML `.xls` | xls | okunuyor (önceki PR'ın fixture'ları; bu PR yeni xls üretmedi) |
| 30 | PDF ekstre | pdf | **bekletiliyor (doğru)** (yön ve para birimi doğrulanamıyor; önceki PR'ın fixture'ı; bu PR PDF üretmedi) |

## 2. Banka bazında

Hepsi aynı genel okuyucudan geçer; banka adına özel kod yoktur. "Taklit" = sütun adı/ayraç/işaret biçimi tahmini.

| Banka | Sınanan taklit düzen | Sonuç | Gerçek düzen |
|---|---|---|---|
| Ziraat | cp1254, `;`, Borç/Alacak, Valör, başlık bloğu, toplam | okunuyor | emin değilim: gerçek dosya gerekir |
| İş Bankası | xlsx, gerçek tarih ve sayı hücresi, `Tutar (TL)` tek işaretli, valör, toplam | okunuyor | emin değilim: gerçek dosya gerekir |
| Garanti BBVA | UTF-8 BOM, tek işaretli, boş `Etiket` sütunu | okunuyor | emin değilim: gerçek dosya gerekir |
| Akbank | xlsx, Excel seri tarih, ayrı `Saat` sütunu | okunuyor | emin değilim: gerçek dosya gerekir |
| Yapı Kredi | `,` ayraç, hepsi tırnaklı, tek işaretli | okunuyor | emin değilim: gerçek dosya gerekir |
| QNB | TAB, mutlak tutar + B/A | okunuyor; B/A ters ise bekletiliyor (doğru) | emin değilim: gerçek dosya gerekir |
| MT940 (herhangi) | SWIFT alan tanımına göre | okunuyor | emin değilim: gerçek dosya gerekir (Türk bankalarının `:61:`/`:86:` süsleri) |
| e-Defter / muhasebe CSV | Logo/Mikro tarzı muavin | okunuyor | emin değilim: gerçek dosya gerekir (kullanılan programın dışa aktarımı) |

## 3. Kalan belirsizlikler

- Hiçbir bankanın gerçek sütun adı, işaret biçimi ve kodlaması doğrulanmadı.
- Giren/Çıkan ve B/A sözcüklerinin hesap sahibi açısından olduğu varsayımı bakiye yokken sınanamaz (`ekstre-destek-matrisi.md` T5).
- Açıklama sütunu tanınmayan bir adla gelirse tutar ve tarih doğru okunur, açıklama boş kalır (kabul edilir, sessiz değil ama bilgi kaybıdır).
- Çok sayfalı PDF ve taranmış (OCR) ekstre bu çalışmada sınanmadı.

## 4. Hangi gerçek dosya hangi "emin değilim" satırını kapatır

1. Her bankadan (Ziraat, İş, Garanti BBVA, Akbank, Yapı Kredi, QNB) bir ticari hesabın internet bankacılığı `.xlsx` ve varsa `.csv` ekstresi, 1 aylık, en az bir giriş ve çıkış içeren (kimlik bilgileri silinmiş olabilir; sütun adları ve satır düzeni yeter).
2. Aynı bankalardan birinin döviz (USD veya EUR) hesabı ekstresi.
3. Bir MT940 (`.sta`/`.txt`) dosyası: hangi bankadan çıkıyorsa.
4. Hiç hareketi olmayan bir ayın ekstresi.
5. Açıklaması birden çok satıra yayılan bir ekstre (özellikle Garanti/QNB gibi uzun açıklamalı).
6. Muhasebe programının (Logo, Mikro, Paraşüt vb.) banka hesabı muavin / yevmiye dışa aktarımı.
