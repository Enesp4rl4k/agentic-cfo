# Ekstre destek matrisi (Tiphys, pilot öncesi)

Durum: 2026-12. Kapsam: banka ekstresi / muhasebe dışa aktarımı okuma hattı (`backend/app/parsers/**`,
`backend/app/services/ingest/**`, yükleme yolları). Bu belge KODDAN çıkarıldı ve sentetik derlemle sınandı
(`backend/tests/fixtures/ekstre_sentetik/`, 139 dosya, `backend/tests/test_ekstre_dayaniklilik.py`).

> **Dürüst uyarı.** Hiçbir gerçek banka dosyası görülmedi. Aşağıdaki "destekleniyor" ifadesi, "kodun beklediği
> biçimde bir dosyayı doğru okur" demektir; "bu bankanın gerçek dosyasını okur" DEMEK DEĞİLDİR. Banka adı taşıyan
> fixture'lar sentetiktir ve gerçek banka dosyasından doğrulanmamıştır. Gerçek dosya gelince
> `ilk-gercek-ekstre-kontrol-listesi.md` izlenir.

## 1. Akış (bir dosya hangi yoldan geçer)

```
yükleme (/upload ya da dosyalari_ekle)
  uzantı + sihirli bayt denetimi (csv: yok, xlsx: PK, pdf: %PDF, xls: reddedilir)
  -> run_data_ingestion -> _belgeyi_oku
       csv / xlsx / xls : metni oku (_read_csv/_read_excel)
         1. UBL-TR e-Fatura XML ise: ubl_tr (fatura satırları)
         2. TABLO OKUYUCU (rows._tablo_ekstresi): başlık satırını bul -> standart_csv -> _try_parse_csv
              yön: parsers/direction.resolve_file ; para birimi: hold.resolve_currency ; bekletme: hold.split_uncertain
         3. banka PDF-metin ayrıştırıcıları (registry.detect) -- csv/xlsx tablo okuyucu başarısız olursa
         4. genel CSV okuyucu (_try_parse_csv, ham metin)
         5. LLM yedeği (veri çıkışı politikasına tabi; satırlar güvensiz diye bekler)
       pdf : metin/OCR (ayrı süreç) -> gömülü e-Belge XML varsa o; yoksa 3. ve 5.
       xml : e-Defter yevmiye ya da UBL-TR e-Fatura / e-Müstahsil / e-SMM
  kabul (transactions) + bekleyen (held_transactions, hold_reasons) + sayım (ingest_counts)
```

Dosya açma işi ayrı bir alt süreçte yapılır (zip/XML bombası koruması, boyut/satır/hücre sınırı, süre sınırı).
Sınır aşılırsa dosya REDDEDİLİR, kırpılmaz.

Satır değişmezi (`okuma.py`): `okunan = çıkarılan + özet_atlanan + hesap_atlanan + boş + başlık_tekrarı`,
`çıkarılan = kabul + bekleyen`. Tutmazsa çalıştırma "N satır hesaba katılamadı" diye incelemeye düşer.

## 2. Girdi türü matrisi

| Girdi | Durum | Not |
|---|---|---|
| CSV (`.csv`) | Destekleniyor | Başlık satırından okunur (aşağıda). Banka-özel kod YOK: bütün bankalar aynı genel tablo okuyucudan geçer |
| XLSX (`.xlsx`) | Destekleniyor | Her sayfadaki TAM ekstre tablosu okunur (aylık sayfalar). Formül hücreleri `data_only`: Excel'in kaydettiği değer okunur; hiç hesaplanmamış formül boş hücre sayılır (bkz. §6) |
| XLS (`.xls`) | Reddedilir, nedeni söylenir | "xlsx olarak kaydedip tekrar yükleyin" |
| TXT | Yalnız tablo gibi okunabilirse (ayraçlı) | `.txt` içinde MT940 okunamaz, tanınmaz diye söylenir |
| PDF | Banka-PDF-metin ayrıştırıcıları (Ziraat, İş, Garanti, Akbank, Yapı Kredi, QNB, Enpara) | Sentetik derlem PDF içermez; bu yol harness ile SINANMADI (`test_bank_parsers.py` birim testleri var) |
| e-Fatura / e-Arşiv XML (UBL-TR), e-Müstahsil, e-SMM | Destekleniyor (`parsers/invoice/*`, `services/ingest/ebelge.py`) | Bu PR'ın kapsamı dışı (PR #169 hata işlemeyi değiştiriyor) |
| e-Defter yevmiye XML | Destekleniyor (tahakkuk esaslı gelir tablosu) | Kebir/envanter reddedilir, nedeni söylenir |
| Muhasebe CSV (Logo Tiger, Mikro, Netsis, Paraşüt) | PDF-metin/CSV-metin ayrıştırıcıları; hesap koduyla yön | Aynı |
| MT940 / OFX / CAMT.053 | DESTEKLENMİYOR | Uzantı reddi ya da "tanınamadı"; sessiz yanlış okuma yok |
| Açık bankacılık / bağlayıcı beslemesi | `services/ingest/feed.py` | Tutar metni iki türlü okunuyorsa satır bekler (ekstre okuyucusundan daha sıkı) |

## 3. Tablo okuyucunun beklediği (CSV / XLSX)

| Alan | Beklenen | Okunamayınca ne olur |
|---|---|---|
| Kodlama | UTF-8 (BOM'lu/BOM'suz), Windows-1254 (= ISO-8859-9 harfleri), **UTF-16 (BOM ya da NUL örüntüsü; bu PR ile)**, son çare Latin-1 | Eskiden UTF-16 cp1254 çöpü olarak okunur, hiç satır çıkmazdı |
| Satır sonu | CRLF, LF, CR (**CR bu PR ile**) | Eskiden CR-only dosyada "okuyucu başarısız", yanıltıcı "LLM satır döndürmedi" iletisi |
| Ayraç | `;` `,` TAB `\|` (sütun sayısı en tutarlı olan) | Başlık bulunamazsa dosya tanınmaz |
| Başlık satırı | İlk 25 satırda, bilinen ≥2 sütun adı içeren en dolu satır; üstündeki satırlar (firma, IBAN, dönem) başlık öncesi metindir | Tablo yok -> sıradaki okuyucu (PDF ayrıştırıcı, genel CSV, LLM yedeği) |
| Başlık yazımı | Büyük/küçük, İ/ı/ş/ğ, ASCII (`ISLEM TARIHI`), `(TL)` gibi birimler, İngilizce (`Date/Amount/Balance`) | Bilinmeyen sütun adı silinmez, kendi adıyla taşınır |
| Zorunlu sütunlar | Tarih + Açıklama + (Tutar ya da Borç/Alacak ya da Giren/Çıkan...) | Eksikse "tanınmadı" ve en yakın tür söylenir |
| Tarih sütunu | `Tarih`, `İşlem Tarihi`, `Date`...; `Valör` yalnız İşlem Tarihi yoksa tarih sayılır (**bu PR ile**) | Okunamayan tarih: satır `date_unreadable` ile bekler |
| Tutar | Tek işaretli `Tutar`; ya da Borç/Alacak (Çıkan/Giren, Giden/Gelen, Çıkış/Giriş, Ödeme/Tahsilat, Debit/Credit, Withdrawal/Deposit); ya da mutlak tutar + yön sütunu (`B/A`, `Borç/Alacak`, `D/C`, `İşlem Tipi/Yönü`) | Bkz. §4 |
| Bakiye | Sütun adı `Bakiye`/`Balance`/`Kalan Bakiye`; satır bakiyeleri yönü DOĞRULAR | Bakiye yoksa yön kanıtı zayıflar (bkz. yön tablosu) |
| Para birimi | Satır sütunu (`Para Birimi`, `Döviz`, `PB`), yoksa belge başlığı ("Hesap Para Birimi: USD", tek bir para simgesi), yoksa kuruluşun ONAYLI taban para birimi (satır `currency_assumed` işaretlenir), yoksa satır bekler | **Hiçbir zaman sessiz TRY varsayılmaz** |
| Çok sayfalı XLSX | Tam ekstre tablosu olan HER sayfa ayrı ayrı okunur (kendi sütunları ve bakiyesiyle) | Eskiden yalnız "en iyi" sayfa okunur, diğer aylar ne sayılır ne söylenirdi (**düzeltildi**) |

### Satır işleme (okunamayan satıra ne olur)

| Durum | Davranış |
|---|---|
| Tamamen boş satır | Atlanır, `blank` sayılır |
| Sayfa sonunda tekrar eden başlık | Atlanır, `header_repeats` sayılır |
| "TOPLAM", "Devreden Bakiye", "Kapanış Bakiyesi"... (açıklamanın TAMAMI özet ifadesi) ve tarihsiz ya da tutarsız | Atlanır, `summary_skipped` sayılır ve listelenir (25'e kadar) |
| Özet ifadesi + tarih + tutar | Hareket sayılır, **bekletilir** (`summary_suspect`, bakiye zincirine uymazsa) |
| İlk satır yalnız bakiye taşıyor (tutar yok) | Açılış bakiyesi, hareket değil; zincirin çıpası |
| Başlıktan fazla hücre (ayraç açıklamada) | Bekler (`malformed_row`) |
| Tutar okunamadı / sıfır | Bekler (`amount_unreadable` / `amount_zero`) |
| Borç ve alacak ikisi de dolu | Bekler |
| Tarih okunamadı / olmayan tarih (31.02) | Bekler (`date_unreadable`); "bugün" yazılmaz |
| Gün/ay sırası kanıtlanamıyor (02/03/2026) | **Bekler (`date_ambiguous`), bu PR ile** |
| ≥3 haneli kuruş ("1.234,567") | **Bekler (`amount_uncertain`), bu PR ile**; eskiden sessizce yuvarlanırdı |
| Para birimi hücresi okunamıyor ("XXX") | Bekler (`currency_unreadable`), taban para birimi konmaz |
| Bakiye adımı tutmuyor | O satır bekler (`balance_mismatch`) |
| Bakiyesi olmayan satır, diğerleri bakiyeli | Bekler (`balance_outside_chain`) |
| Hiçbiri | Kabul |

Kimse "reddet ve sus" yapmaz: bekleyen satır ham metniyle `bekleyen-kayitlar` ekranına düşer.

## 4. Yön (giriş mi çıkış mı) kuralları

Güven sırası (`parsers/direction.py`): ayrı Borç/Alacak sütunları > yön sütunu > TEK işaretli sütunun işareti
(yalnız doğrulanırsa) > bakiyenin hareketi. Hiçbir zaman "gelir" varsayılmaz.

| Düzen | Bakiye var | Bakiye yok |
|---|---|---|
| Hareket sözcükleri (Giren/Çıkan, Giden/Gelen, Çıkış/Giriş, Ödeme/Tahsilat, Withdrawal/Deposit) | Kabul, zincirle doğrulanır | Kabul (sözcük hareketin kendisini adlandırır) |
| Defter sözcükleri (Borç/Alacak, Debit/Credit, `B/A`, `D/C`) | Kabul, ancak zincir iki kuralı da ayırt ediyorsa ("kimin defteri?") | **Dosya tek soruyla bekler** (`convention_unverified`) |
| Tek işaretli tutar (+/-) | Kabul, ancak zincir işaret kuralını KANITLARSA | **Dosya tek soruyla bekler** (`sign_unconfirmed`) |
| Bakiye zinciri yönlerin TERSİNİ gösteriyor | Dosya bekler (`balance_contradicts`) | - |
| Bakiye satırların yalnız bir kısmını doğruluyor (karışık sıra gibi) | Dosya bekler (`balance_inconclusive`) | - |

Not: "Giren/Çıkan/Giriş/Çıkış" sözcüklerinin HESAP SAHİBİ açısından olduğu varsayılır; gerçek bir bankada bunun tersi
çıkarsa bakiye yoksa fark edilmez (bkz. T5).

## 5. Banka bazında (CSV/XLSX için hepsi aynı genel okuyucudur)

| Banka | PDF-metin ayrıştırıcı | Sentetik CSV/XLSX fixture | Gerçekten doğrulandı mı |
|---|---|---|---|
| Ziraat | Var (`banks/ziraat.py`: Tarih Açıklama Borç Alacak Bakiye, `debit_credit_layout`) | Borç/Alacak, cp1254 | HAYIR |
| İş Bankası | Var (`isbank.py`, Borç/Alacak) | Valör + Borç/Alacak | HAYIR |
| Garanti BBVA | Var (`garanti.py`: tek işaretli, valör) | tek işaretli, UTF-8 BOM | HAYIR |
| Akbank | Var (`akbank.py`: Borç Alacak Bakiye) | Borç/Alacak, `0,00` boş hücre | HAYIR |
| Yapı Kredi | Var (`_shapes.py` tek işaretli) | tek işaretli | HAYIR |
| Halkbank | YOK | sonda eksi | HAYIR (düzen uydurma) |
| VakıfBank | YOK | mutlak tutar + `B/A` | HAYIR (düzen uydurma) |
| QNB | Var (`_shapes.py`) | TAB, parantezli negatif | HAYIR |
| DenizBank | YOK | ayrı Saat sütunu | HAYIR (düzen uydurma) |
| TEB | YOK | Çıkış/Giriş, gg/aa/yyyy | HAYIR (düzen uydurma) |

PDF ayrıştırıcıları yalnız `gg.aa.yyyy` / `gg/aa/yyyy` tarihi ve satır sonunda bakiye bekler; banka adı bir işaret
dizgisidir (`QNB`, `YKB`, `GARANTI` kısa işaretleri başka bir metinde geçebilir: tablo okuyucu bu yüzden ÖNCE çalışır).
Tek işaretli PDF ayrıştırıcıları yönü işaretten OKUR ve bakiye zinciri doğrulamadan kabul etmez.

## 6. TAHMİN ENVANTERİ (her biri bir risk)

Durum: **Düzeltildi** (bu PR), **Belgeli** (bilerek tahmin, nedeni yazılı), **Açık** (sahibi karar verecek).

| # | Tahmin | Yer | Risk | Durum |
|---|---|---|---|---|
| T1 | `gg.aa.yyyy` (noktalı) gün-önce okunur | `table.tarih`, `parse_turkish_date` | Ay-önce yazan bir dışa aktarım noktalı tarihle 1-12 günlerinde sessiz yanlış ay | Belgeli (Türkiye'de noktalı tarih gün-önce) |
| T2 | `gg/aa/yyyy` ve `aa/gg/yyyy` | `cells._parse_date`, `table.tarih` | Aynı dosyada iki sıra karışık okunur (02/25 ay-önce, 03/02 gün-önce) | **Düzeltildi**: sıra dosyanın kendi kanıtından (başka bir tarih >12, başlıktaki dönem) bulunur; kanıt yoksa ya da dosya çelişkiliyse `date_ambiguous` ile BEKLER |
| T3 | İki haneli yıl 2000+ | `table`, `dosya_sinyalleri` | 69-99 bölgesi tarihler | Belgeli |
| T4 | `1.234` / `1,234` (tek ayraç, 3 hane) binliktir | `table.sayi`, `direction.parse_money` | TL/USD/EUR'da 3 ondalık yoktur; ama 3 ondalıklı bir kıymet/kur dosyada yanlış 1000 kat | Belgeli; dosya o ayracın ondalık olduğunu kanıtlıyorsa **bekler** (düzeltildi) |
| T5 | Giren/Çıkan/Giriş/Çıkış hesap sahibi açısından | `direction._IN_VALUES` | Banka açısından yazan dosyada, bakiyesiz ise ters yön | Açık: gerçek dosya gerekir |
| T6 | `0,500` / `0.500` binlik değildir | `table.sayi` | Eskiden 500, şimdi 0,5 (ve 3 hane kuralıyla ayrıca kontrol) | **Düzeltildi** |
| T7 | Ondalık hassasiyet >2 hane | `table.sayi`, `parse_money` | Sessiz yuvarlama (1.234,567 -> 1.234,57) | **Düzeltildi** (`amount_uncertain`) |
| T8 | U+2212 / en dash eksi işareti | `table.sayi` | İşaret düşer, çıkış gelir okunur (bakiye zinciri yakalar, yoksa tek-işaret sorusu) | **Düzeltildi** |
| T9 | Valör, İşlem Tarihi'nden ÖNCE ise tarih sayılırdı | `standart_csv` | Sessiz 1-2 gün kayma, ay sınırında yanlış ay | **Düzeltildi** |
| T10 | Çok sayfalı XLSX'te yalnız bir sayfa | `tabloyu_sec` | Diğer ayların hareketleri sessizce yok | **Düzeltildi** (`tablolari_sec`) |
| T11 | UTF-16 dosya cp1254 sanılırdı | `sheet_child.metin_coz` | Hiç satır çıkmaz, yanıltıcı ileti | **Düzeltildi** |
| T12 | CR-only satır sonu | `csv.reader`/`DictReader` | Dosya "okunamadı" | **Düzeltildi** |
| T13 | Saatli tarih (ISO `T`) satırı bekletir | `cells._parse_date` | Aşırı sıkı (sessiz değil) | **Düzeltildi** |
| T14 | `İşlem Yönü` / `Hareket Yönü` yön sütunu sayılmazdı | `direction._DIRECTION` | Mutlak tutarlı dosya yön olmadan okunur | **Düzeltildi** |
| T15 | Para birimi: satır -> belge başlığı (tek simge) -> onaylı taban para birimi (işaretli) -> bekler | `cells._detect_currency`, `hold.resolve_currency` | Başlıkta tek bir "TL" geçmesi tüm dosyayı TRY yapar; taban para birimi onaylı ama dosya USD olabilir | Belgeli; `currency_assumed` işareti taşınır |
| T16 | Karşı taraf = açıklamanın tamamı (`vendor` ya da `description`) | `rows._csv_satiri` | Karşı taraf ayıklanmıyor: eşleştirme/uyarılar açıklama metnine dayanır | Belgeli (tahmin değil, ayrıştırma yok) |
| T17 | Kategori anahtar sözcükle tahmin edilir | `categories._guess_category` | Rapor kırılımı yanlış olabilir (tutar/yön etkilenmez) | Belgeli |
| T18 | Yön: bakiye zinciri ters/ileri sıra | `balance_chain`, `date_orders` | Tarih sırası ve zincir birlikte karar verir; tek adımlı zincir "zayıf" sayılır | Belgeli |
| T19 | Başlık: ilk 25 satırda en çok bilinen sütunlu satır | `table.tabloyu_bul` | 25 satırdan sonra başlayan tablo bulunamaz | Belgeli |
| T20 | Özet satırı = açıklamanın TAMAMI özet ifadesi | `direction.is_summary_phrase` | "Toplam Borç: ..." gibi bir ifade özet sayılmaz; tarihsizse bekler, tarihliyse bekler, kabul edilmez | Belgeli |
| T21 | XLSX saat dilimi yok, tarih "duvar saati" UTC etiketli | `cells._parse_date` | Gün kayması yok (yalnız gün alınır) | Belgeli |
| T22 | PDF-metin: ilk eşleşen banka işareti kazanır | `registry.detect` | Kısa işaretler (`QNB`, `YKB`) yanlış banka | Belgeli (tablo okuyucu önce) |
| T23 | Gün/ay sırası kanıtlanamayan dosyada her satır tek tek bekler, dosya başına tek soru yok | `hold.py` | 1-12 gün/ay aralığındaki meşru gg/aa dosyasının TÜM satırları tek tek onay bekler | Açık (ürün kararı: "gün/ay sırası?" tek soru) |

## 7. Bilinen boşluklar

- Gerçek banka dosyası yok: sütun adları, kodlama ve tarih biçimi doğrulanmadı.
- PDF ekstreleri harness ile sınanmadı (PDF üretmek ek paket ister).
- Formülü hesaplanmamış XLSX hücreleri (`data_only`) boş okunur; bu boş tutar satırı `amount_unreadable` ile bekler (sessiz kayıp yok).
- MT940, OFX, CAMT.053 desteklenmiyor.
- Aynı ekstrenin tekrar yüklenmesi ya da örtüşen dönemler: satır kimliği (n. tekrar dahil) aynı kalır; benzer tutar/yön 'olası kopya' olarak toplam dışında tutulur (`services/ledger.py`). Bu PR sınamadı.
- Çok para birimli dosyada bakiye zinciri tek hesap varsayar; para birimi karışık ve bakiyeli dosya ayrı hesap olarak okunmaz (sentetik fixture bakiyesizdir).
- Dosya içinde aynı anda hem hareket sözcüklü hem defter sözcüklü sütun: bakiye yoksa doğrulanamaz.

## 8. Sentetik derlem özeti

Gruplar: banka (17), kodlama (7), ayraç (7), sayı biçimi (16), ayrı Borç/Alacak sütun adları (10), yön işaretçisi (10),
tarih (16), yapı (25), para birimi (5), bakiye (8), tekrar/yıl sonu/hacim (6), yanlış tür/boş (12). Üreteç: `backend/scripts/sentetik_ekstre_uret.py` (sabit tohum, `--check`
ile diskle karşılaştırılır; testte de kontrol edilir). Beklenen sonuç üreteçten gelir (satır başına tarih, tutar,
yön, bakiye, kabul/bekle ve neden).
