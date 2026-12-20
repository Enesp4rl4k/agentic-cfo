# Ekstre destek matrisi (Tiphys, pilot öncesi)

Durum: 2026-12. Kapsam: banka ekstresi / muhasebe dışa aktarımı okuma hattı (`backend/app/parsers/**`,
`backend/app/services/ingest/**`, yükleme yolları). Bu belge KODDAN çıkarıldı ve sentetik derlemle sınandı
(`backend/tests/fixtures/ekstre_sentetik/`, 469 dosya, `backend/tests/test_ekstre_dayaniklilik.py`).

> **Dürüst uyarı.** Hiçbir gerçek banka dosyası görülmedi. Aşağıdaki "destekleniyor" ifadesi, "kodun beklediği
> biçimde bir dosyayı doğru okur" demektir; "bu bankanın gerçek dosyasını okur" DEMEK DEĞİLDİR. Banka adı taşıyan
> fixture'lar sentetiktir ve gerçek banka dosyasından doğrulanmamıştır. Gerçek dosya gelince
> `ilk-gercek-ekstre-kontrol-listesi.md` izlenir.

## 1. Akış (bir dosya hangi yoldan geçer)

```
yükleme (/upload ya da dosyalari_ekle)
  uzantı + sihirli bayt denetimi (csv: yok, xlsx: PK, pdf: %PDF, xls: OLE2 ya da metin/HTML)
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
| XLSX (`.xlsx`) | Destekleniyor | Her GÖRÜNÜR sayfadaki TAM ekstre tablosu ayrı ekstre olarak okunur; sayfalar sessizce birleştirilmez (bkz. "Çok sayfalı XLSX"). Gizli sayfalar okunmaz ve söylenir. Formül hücreleri `data_only`: Excel'in kaydettiği değer okunur; hiç hesaplanmamış formül boş hücre sayılır (bkz. §6) |
| XLS (`.xls`) | Destekleniyor (2026-12, sentetik dosyalarla) | Gerçek eski Excel (OLE2/BIFF8) `xlrd` ile, HTML tablosu olan `.xls` standart kütüphaneyle; ikisi de yalnız yalıtılmış alt süreçte, satır/sütun/hücre sınırlarıyla okunur. Bozuk ya da parolalı dosya reddedilir ve söylenir |
| TXT | Ayraçlı tablo ya da MT940 | `.txt`, `.sta`, `.mt940`, `.940` içinde MT940 müşteri ekstresi (`:20:`/`:60F:`/`:61:`) görülürse MT940 olarak okunur |
| PDF | Banka-PDF-metin ayrıştırıcıları (Ziraat, İş, Garanti, Akbank, Yapı Kredi, QNB, Enpara) | Sentetik derlem PDF içermez; bu yol harness ile SINANMADI (`test_bank_parsers.py` birim testleri var) |
| e-Fatura / e-Arşiv XML (UBL-TR), e-Müstahsil, e-SMM | Destekleniyor (`parsers/invoice/*`, `services/ingest/ebelge.py`) | Bu PR'ın kapsamı dışı (PR #169 hata işlemeyi değiştiriyor) |
| e-Defter yevmiye XML | Destekleniyor (tahakkuk esaslı gelir tablosu) | Kebir/envanter reddedilir, nedeni söylenir |
| Muhasebe CSV (Logo Tiger, Mikro, Netsis, Paraşüt) | PDF-metin/CSV-metin ayrıştırıcıları; hesap koduyla yön | Aynı |
| MT940 | Destekleniyor, GERÇEK banka dosyasıyla SINANMADI | SWIFT alan tanımlarına göre yazıldı; sentetik dosyalarla test edildi (bkz. `docs/pilot/banka-dosyasi-yukleme.md`) |
| OFX / CAMT.053 | DESTEKLENMİYOR | Uzantı reddi ya da "tanınamadı"; sessiz yanlış okuma yok |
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
| Tutar | Tek işaretli `Tutar`; ya da Borç/Alacak (Çıkan/Giren, Giden/Gelen, Giden Tutar/Gelen Tutar, Çıkış/Giriş, Ödeme/Tahsilat, Ödeme Tutarı/Tahsilat Tutarı, Debit/Credit, Withdrawal/Deposit); ya da mutlak tutar + yön sütunu (`B/A`, `Borç/Alacak`, `D/C`, `İşlem Tipi/Yönü`). **Bütün bu sütunlar ve `Bakiye` TEK okuyucudan geçer** (`dosya_sinyalleri.satirlari_coz`, `rows._try_parse_csv` içinde): tablo okuyucusu, şemanın tanımadığı başlıkta düşülen genel CSV yolu ve yükleme sonrası yeniden okuma aynı dosya-düzeyi ondalık/tarih kuralını alır; ekstre yolunda eski hücre-başına kural çağrılmaz (mimari test) | Bkz. §4 |
| Bakiye | Sütun adı `Bakiye`/`Balance`/`Kalan Bakiye`; satır bakiyeleri yönü DOĞRULAR | Bakiye yoksa yön kanıtı zayıflar (bkz. yön tablosu) |
| Para birimi | Bir satırın para birimini YALNIZ O SAYFANIN AÇIK bir ifadesi koyar, en yakın önce: (1) satırın TUTAR HÜCRESİNDE sayıya bitişik yazan ("1.234,50 USD", `₺ $ € £`, `TL`, `TRY`), (2) satırın ADLI para sütunundaki hücresi (`Para Birimi`, `Para Cinsi`, `Döviz`, `Döviz Cinsi`, `Döviz Kodu`, `Döviz Türü`, `Kur Cinsi`, `Para`, `Currency`, `Currency Code`, `PB`, `Ccy`; birden çok adlı sütun varsa HEPSİ okunur), (3) tutar/bakiye sütununun ADINDAKİ kod ("Giden (USD)", "Bakiye EUR"), (4) sayfanın BAŞLIK satırlarındaki SIKI etiketli ifade (kod ya da yazıyla açılmış ad: `EURO`, `DOLAR`, `DOLLAR`, `US DOLLAR`, `STERLIN`, `AVRO`, `TÜRK LİRASI`, Türkçe harf katlamasıyla): etiket (`Para Birimi`, `Hesap Para Birimi`, `Döviz Cinsi`, `Döviz Kodu`, `Para Cinsi`, `Currency`, ayrıca `... Kodu`/`... Code`, kod parantezli olabilir) + TEK kod ve satırın geri kalanında ikinci bir para kodu ve rakam YOK (ya da satırın tamamı "Tüm tutarlar USD cinsindendir" / "All amounts in USD"). Tablonun ALTINDAKİ ya da hareketlerin arasındaki hiçbir satır para birimi KOYMAZ. Açık kaynaklar birbirini tutmuyorsa satır bekler (`currency_unreadable`). Hiçbiri yoksa kuruluşun ONAYLI taban para birimi konur (`currency_assumed`), taban yoksa satır bekler (`currency_unknown`). RASTLANTISAL anma para birimi KOYMAZ, ama VARSAYIMI DURDURUR (VARSAYIM KORUMASI): açık kaynağı olmayan bir satır (taban para birimi `assumed` alacaktı) YALNIZ hareket satırlarının kendi hücreleri dışında, sayfanın HİÇBİR yerinde varsayılandan FARKLI bir para kodu/simgesi (`USD EUR GBP CHF`..., `$ € £`; varsayılan yabancıysa `TL TRY YTL ₺` da) yoksa kabul edilir. Taranan yerler: başlık satırı/hücresi, başlıkla hareketler arasındaki satır, hareketlerin arasındaki ya da sonrasındaki tarihsiz satır (devam satırı, toplam satırı, kur notu, serbest metin, e-posta), ikinci tablo ve sütun adları. Böyle bir anma varsa satırlar bekler (`currency_unreadable`, taban yokken de), kabul edilmez. Yazıyla açılmış adlar (`US DOLLAR ACCOUNT`, `EURO HESABI`) da anma sayılır; tarihli ama TUTARSIZ satır (`31.01.2026;Bilgi: tüm tutarlar USD cinsindendir;;`) hareket değil nottur ve taranır. Koruma hiçbir zaman para birimi koymaz ve açık kaynağı ezmez. ORAKEL KORUMASI (ikinci, bağımsız koruma): ana dalın para birimi tespiti DEĞİŞTİRİLMEDEN `ingest/ana_surum_para_birimi.py`'de durur (`origin/master` 4d3f83c7) ve ana dalın girdisiyle (belgenin tüm sayfalarının ilk 2000 karakteri) yalnız varsayım yolunda, TABAN VAR YA DA YOK, çağrılır: ana dal varsayılandan FARKLI (taban yoksa: herhangi bir) para birimi okurdu ise satır bekler (`currency_unreadable`; `currency_unknown` DEĞİL, çünkü şirket para birimi onaylanınca `currency_unknown` satırlar o para birimiyle serbest kalır). Onay anındaki serbest bırakma yolu da satırın kendi metni için orakeli yeniden sorar ve ana dal başka bir para birimi okuyorsa satırı bekletir. Orakel hiçbir zaman para birimi koymaz. YÜKLEME YOLU (`ekle._finansal_ekle`, sayfa ve e-posta) dosyayı normalleştirir: başlık satırlarının TAMAMI (`ust_satirlar`) normalleştirilmiş tablonun başına geri konur ve özgün dosya yanına `kaynak.<uzantı>` olarak saklanır; orakel O metin üzerinde çalışır (`readers.kaynak_metni`), böylece yükleme yolu ile doğrudan okuma AYNI sonucu verir (`tests/test_ekstre_para_orakel.py` yol eşdeğerliğini her fixture ailesinde, taban TRY ve YOK için doğrular). `tests/test_ekstre_para_orakel.py` bunu, iki yoldan (doğrudan ve yükleme), taban TRY ve taban yok iken değişmez olarak doğrular: varsayılan çalıştırmada her fixture ailesinin en küçük dosyası + risk örnekleri (~48 dosya, ~3 dk), `EKSTRE_TAM=1` ile 469 fixture'ın tamamı (~45 dk). Hareket satırlarının kendi hücrelerindeki anma (açıklamada `USD ALIŞ`, tek bir `Not` hücresi) sayılmaz; adı para sütunu olmayan, her hareket satırında aynı tek yabancı kodu taşıyan sütun yine bekletir. Sonuç: kur kutusu ya da döviz uyarısı taşıyan LİRA ekstresi artık kabul edilmez, bekler (güvenli yön; gerçek ekstrelerle incelenecek aşırı bekletme). Adlı para sütunu KISMEN doluysa (bazı satırlarda kod, birinde boş hücre) boş hücreli satır bekler (`currency_unreadable`), tabana düşmez. Başka bir sayfanın metni, tablo olmayan sayfa (özet), gizli sayfa ve çalışma kitabının ilk 2000 karakteri para birimi VEREMEZ | **Sayfanın açıkça söylediği para birimi hiçbir zaman sessizce TRY'ye çevrilmez ve söylenmeyen bir para birimi rastlantısal bir anmadan KONMAZ**; taban para birimi yalnız sayfa açıkça bir şey söylemiyorsa ve `currency_assumed` ile konur. Bilinen eksikler: para birimi yalnız sayfa ADINDA ("USD Hesap") ya da XLSX hücre biçiminde (`[$USD] #,##0.00`) ise okunmaz (taban varsa `assumed`; ana dalda da böyle); şemanın tanımadığı başlıkla düşülen genel CSV yolunda para birimi belgenin metnindeki tek jetondan alınır (ana dalda da böyle). Başlıkta kur notu olarak geçen para birimi (`USD Alış Kuru`) artık para birimi KOYMAZ (ana dal USD okurdu) |
| Çok sayfalı XLSX | Tam ekstre tablosu olan her görünür sayfa AYRI okunur (kendi sütunları, bakiyesi, başlığı). Sayfanın para birimi ve hesabı (IBAN/hesap no) KENDİ başlık bölgesinden okunur. (1) Satırları (tarih + tutar + YÖN + açıklama çoklu kümesi) diğer sayfaların birleşiminde aynen bulunan sayfa tekrardır, ama YALNIZ hesap kimliği aynıysa (ya da ikisinde de yoksa): okunmaz, `sheet_skipped` olarak sayılır ve söylenir ("Tüm Hareketler" + "Ocak" + "Şubat"). Farklı IBAN'lı iki sayfa asla tekrar değildir; biri IBAN'lı biri IBAN'sız sayfa da aynı hesap sayılmaz. (2) Kalan sayfalar arasında para birimi ya da hesap farklıysa, ya da sayfalar kısmen çakışıyorsa HİÇBİRİ birleştirilmez: her satır `sheet_conflict` ile bekler ve not hangi sayfaların bulunduğunu söyler. (3) Gizli sayfa okunmaz, söylenir | Önce yalnız "en iyi" sayfa, sonra (ara sürüm) sayfalar sessizce birleşiyordu; ikinci incelemede tekrar denetimi hesap kimliğinden ÖNCE ve yönsüz çalışıyordu (iki hesabın virmanı ve aynı ücret satırı düşüyordu): **düzeltildi** |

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
| Tarih okunamadı / olmayan tarih (31.02); yılı gelecek yıldan sonraya düşen iki haneli yıl (`31/12/99`, `02.12.99`, `2 Ara 99`) | Bekler (`date_unreadable`); "bugün" yazılmaz, yüzyıl uydurulmaz. İki haneli yıl 20yy okunur ve bugünden en çok bir yıl sonrasına kadar kabul edilir (T3, T24); `02/12/26` gibi eğik çizgili olanın gün/ay sırası yine dosyanın kanıtıyla belirlenir |
| Gün/ay sırası kanıtlanamıyor (02/03/2026) | **Bekler (`date_ambiguous`), bu PR ile**. Kanıt YALNIZ aynı sayfanın kendi işlem tarihi sütununun hücrelerinden gelir; çalışma kitabının BAŞKA bir sayfası kanıt değildir. Başlık/üst satırlar ("Dönem", "Oluşturma", müşteri no, yazdırma zamanı), dönem başı/sonu bakiye satırları ve özet satırları, nasıl etiketlenmiş olurlarsa olsunlar, hiçbir yönde kanıt değildir; sütun karar veremiyorsa ya da çelişiyorsa bekler |
| ≥3 anlamlı haneli kuruş ("1.234,567"), bilimsel gösterim ("1,5E+06"), bozuk ayraç ("1.234.5", "12..50"), 15 haneden uzun tutar | **Bekler (`amount_uncertain`), bu PR ile**; eskiden sessizce yuvarlanır/yanlış okunurdu |
| Borç/Alacak (Giden/Gelen) sütununda eksi ya da parantezli değer | **Bekler (yön belirsiz), bu PR ile**; eskiden işaret atılır, sütunun yönünde pozitif sayılırdı |
| Tutar hücresindeki para birimi ("USD 100,00"), satırın Para Birimi sütunuyla çelişiyor | **Bekler (`currency_unreadable`)** |
| Okunamayan Vade tarihi (Fatura No + Vade sütunları) | **Bekler (`due_date_unreadable`)**; eskiden sessizce düşerdi |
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
| T2 | `gg/aa/yyyy` ve `aa/gg/yyyy` | `cells._parse_date`, `dosya_sinyalleri.tarih_sirasi` | Aynı dosyada iki sıra karışık okunur; başlık üstündeki herhangi bir sayı ("Müşteri No: 4-13-2026") ya da etiketli bir dönem satırındaki ("Dönem: Ocak 2026; Oluşturma: 1/15/2026") tarihler kanıt sayılırdı | **Düzeltildi**: sıra yalnız AYNI sayfanın işlem tarihi sütununun hücrelerinden bulunur; başka bir sayfanın tarihleri, başlık satırları ve hareket olmayan satırlar hiçbir yönde kanıt değildir; kanıt yoksa ya da çelişiyorsa `date_ambiguous` ile BEKLER. Bir kart ya da yabancı kaynak sayfasının tarihi, banka sayfasının tarihlerini artık çeviremez (üçüncü incelemede ay-önce okuma gerilemesi bulundu, kaldırıldı) |
| T3 | İki haneli yıl 20yy okunur, yalnız bugünden (`business_today`) en çok bir yıl sonrasına kadar; sonrası (`99`) okunmaz, 1999/2099 uydurulmaz (T24). Ay adlı tarih (`2 Aralık 2026`, `02 Ara 2026`, `02-Dec-2026`) ay adı kesin olduğu için sıra kanıtı aramaz | `table.tarih`, `dosya_sinyalleri.tarih_hucresi` | Gerçekten 20 yıl önceki bir ekstre bekler (bilerek) | Belgeli |
| T4 | `1.234` / `1,234` (tek ayraç, tam 3 hane): ya binlik ya 3 ondalık | `dosya_sinyalleri.tutar_coz` | ×1000 / ÷1000 | **Düzeltildi** (her tutar sütunu için: Giden/Gelen Tutar, Ödeme/Tahsilat Tutarı, Borç/Alacak TL, Miktar, Bakiye, şemanın tanımadığı başlıklı genel CSV yolu dahil): dosyanın ondalık ayracı kendi hücrelerinden bulunur (1-2 hane kuyruklu hücreler, hem binlik hem ondalık taşıyanlar). Ayraç ondalıksa hücre ondalıktır (`12,500` = 12,50; `12,567` bekler), ayraç binlikse binliktir, dosya kendiyle çelişiyorsa bekler. TEK kalan tahmin: hiç kanıt yoksa (kuruşsuz tam lira dosyası) binlik sayılır (TL'de 3 ondalık yok) |
| T5 | Giren/Çıkan/Giriş/Çıkış hesap sahibi açısından | `direction._IN_VALUES` | Banka açısından yazan dosyada, bakiyesiz ise ters yön | Açık: gerçek dosya gerekir |
| T6 | `0,500` / `0.500` binlik değildir | `table.sayi` | Eskiden 500, şimdi 0,5 (ve 3 hane kuralıyla ayrıca kontrol) | **Düzeltildi** |
| T7 | Ondalık hassasiyet >2 anlamlı hane; bilimsel gösterim; bozuk ayraç; 15+ hane | `dosya_sinyalleri.tutar_coz` | Sessiz yuvarlama / yanlış okuma | **Düzeltildi** (`amount_uncertain`, her tutar sütununda); sıfırla biten fazladan hane anlamlı sayılmaz (`12,500` kuruş değil 12,50) |
| T8 | U+2212 / en dash eksi işareti | `table.sayi` | İşaret düşer, çıkış gelir okunur (bakiye zinciri yakalar, yoksa tek-işaret sorusu) | **Düzeltildi** |
| T9 | Valör, İşlem Tarihi'nden ÖNCE ise tarih sayılırdı | `standart_csv` | Sessiz 1-2 gün kayma, ay sınırında yanlış ay | **Düzeltildi** |
| T10 | Çok sayfalı XLSX | `recognize.tablolari_sec`, `sayfalar._birlestir` | Yalnız bir sayfa okunur ya da sayfalar sessizce birleşir (USD satırları TRY, aynı hareket iki kez) | **Düzeltildi**: sayfa ayrı okunur, tekrar sayfa (aynı hesap kimliği + aynı yön) atlanır ve söylenir, farklı hesap/para birimi ya da kısmi çakışma `sheet_conflict` ile bekler, gizli sayfa okunmaz |
| T11 | UTF-16 dosya cp1254 sanılırdı | `sheet_child.metin_coz` | Hiç satır çıkmaz, yanıltıcı ileti | **Düzeltildi** |
| T12 | CR-only satır sonu | `csv.reader`/`DictReader` | Dosya "okunamadı" | **Düzeltildi** |
| T13 | Saatli tarih (ISO `T`) satırı bekletir | `cells._parse_date` | Aşırı sıkı (sessiz değil) | **Düzeltildi** |
| T14 | `İşlem Yönü` / `Hareket Yönü` yön sütunu sayılmazdı | `direction._DIRECTION` | Mutlak tutarlı dosya yön olmadan okunur | **Düzeltildi** |
| T15 | Para birimi: tutar hücresi -> ADLI para sütunu -> tutar sütunu adı -> sayfanın başlığındaki SIKI etiketli ifade ("Hesap Para Birimi: …"); sayfada başka para birimi anılıyorsa varsayım yapılmaz, satır bekler (bkz. §3) -> onaylı taban para birimi (işaretli) -> bekler; çok sayfalı dosyada HER sayfanın kendi içeriğinden | `cells._detect_currency`, `hold.resolve_currency` | Başlıkta tek bir "TL" geçmesi tüm dosyayı TRY yapar; taban para birimi onaylı ama dosya USD olabilir | Belgeli; `currency_assumed` işareti taşınır |
| T16 | Karşı taraf = açıklamanın tamamı (`vendor` ya da `description`) | `rows._csv_satiri` | Karşı taraf ayıklanmıyor: eşleştirme/uyarılar açıklama metnine dayanır | Belgeli (tahmin değil, ayrıştırma yok) |
| T17 | Kategori anahtar sözcükle tahmin edilir | `categories._guess_category` | Rapor kırılımı yanlış olabilir (tutar/yön etkilenmez) | Belgeli |
| T18 | Yön: bakiye zinciri ters/ileri sıra | `balance_chain`, `date_orders` | Tarih sırası ve zincir birlikte karar verir; tek adımlı zincir "zayıf" sayılır | Belgeli |
| T19 | Başlık: ilk 25 satırda en çok bilinen sütunlu satır | `table.tabloyu_bul` | 25 satırdan sonra başlayan tablo bulunamaz | Belgeli |
| T20 | Özet satırı = açıklamanın TAMAMI özet ifadesi | `direction.is_summary_phrase` | "Toplam Borç: ..." gibi bir ifade özet sayılmaz; tarihsizse bekler, tarihliyse bekler, kabul edilmez | Belgeli |
| T21 | XLSX saat dilimi yok, tarih "duvar saati" UTC etiketli | `cells._parse_date` | Gün kayması yok (yalnız gün alınır) | Belgeli |
| T22 | PDF-metin: ilk eşleşen banka işareti kazanır | `registry.detect` | Kısa işaretler (`QNB`, `YKB`) yanlış banka | Belgeli (tablo okuyucu önce) |
| T24 | `31/12/99` gibi yılı gelecek yıldan sonraya düşen iki haneli yıl OKUNMAZ (`date_unreadable`); 2099 ya da 1999 uydurulmaz (aralık: 20yy, en çok bugünden bir yıl sonrası). `03/02/26` ise 2026 okunur; gün/ay sırası dosyanın kanıtıyla belirlenir, kanıt yoksa `date_ambiguous` ile bekler (T2 değişmedi) | `dosya_sinyalleri.tarih_hucresi` | Bu biçimde yazan bir dışa aktarımın bütün satırları tek tek bekler (sessiz yanlış yok) | **Düzeltildi** |
| T25 | Hesap sayfası farkı yalnız başlıktaki IBAN/hesap no ve para biriminden anlaşılır | `sayfalar._birlestir` | Başlıksız farklı hesap sayfaları aynı hesap sanılır. IBAN'ı olmayan iki sayfa tekrar denetiminde "aynı hesap" sayılır (ama tekrar sayılması için tarih + tutar + YÖN + açıklama çoklu kümesi tamamen içerilmeli); biri IBAN'lı biri IBAN'sız sayfa aynı hesap SAYILMAZ (bekler) | Belgeli |
| T23 | Gün/ay sırası kanıtlanamayan dosyada her satır tek tek bekler, dosya başına tek soru yok | `hold.py` | 1-12 gün/ay aralığındaki meşru gg/aa dosyasının TÜM satırları tek tek onay bekler | Açık (ürün kararı: "gün/ay sırası?" tek soru). Bilerek bekletme: ana dal bu satırları gün-önce tahminle kabul ediyordu; tahmin sessiz yanlış ay riski taşıdığı için bu PR'da bekler (ayın ilk 10 gününü kapsayan gg/aa/yyyy TEB biçimli dosya dahil) |

## 7. Bilinen boşluklar

- Gerçek banka dosyası yok: sütun adları, kodlama ve tarih biçimi doğrulanmadı.
- PDF ekstreleri harness ile sınanmadı (PDF üretmek ek paket ister).
- Formülü hesaplanmamış XLSX hücreleri (`data_only`) boş okunur; bu boş tutar satırı `amount_unreadable` ile bekler (sessiz kayıp yok).
- OFX ve CAMT.053 desteklenmiyor. MT940 desteği gerçek banka dosyasıyla sınanmadı.
- Aynı ekstrenin tekrar yüklenmesi ya da örtüşen dönemler: satır kimliği (n. tekrar dahil) aynı kalır; benzer tutar/yön 'olası kopya' olarak toplam dışında tutulur (`services/ledger.py`). Bu PR sınamadı.
- Çok para birimli dosyada bakiye zinciri tek hesap varsayar; para birimi karışık ve bakiyeli dosya ayrı hesap olarak okunmaz (sentetik fixture bakiyesizdir).
- Dosya içinde aynı anda hem hareket sözcüklü hem defter sözcüklü sütun: bakiye yoksa doğrulanamaz.

## 8. Sentetik derlem özeti

Gruplar: banka (17), kodlama (7), ayraç (7), sayı biçimi (28), ayrı Borç/Alacak sütun adları (10), yön işaretçisi (10),
tarih (28), yapı (30), para birimi (6), bakiye (8), çok sayfalı çalışma kitabı (12), tekrar/yıl sonu/hacim (6), yanlış tür/boş (12). Üreteç: `backend/scripts/sentetik_ekstre_uret.py` (sabit tohum, `--check`
ile diskle karşılaştırılır; testte de kontrol edilir). Beklenen sonuç üreteçten gelir (satır başına tarih, tutar,
yön, bakiye, kabul/bekle ve neden).
