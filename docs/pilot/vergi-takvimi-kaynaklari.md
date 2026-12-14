# Vergi takvimi: kurallar ve kaynakları

Bu belge `backend/app/services/tax_rules.py` içindeki kural kayıtlarının dayandığı resmî kaynakları,
kontrol tarihini ve neyin doğrulanıp neyin doğrulanamadığını yazar. Kontrol tarihi: **14 Aralık 2026**.

İlkeler: doğrulanmamış veri doğrulanmamış olarak gösterilir; her kuralın kaynağı vardır; sistem hiçbir
vergi **tutarı** hesaplamaz ve vergi tavsiyesi vermez; son kararı şirket sahibi veya mali müşaviri verir.
Takvim bir hatırlatmadır, tavsiye değildir.

## Kullanılan birincil kaynaklar

| Kısa ad | Kaynak | Not |
| --- | --- | --- |
| GİB süre tablosu | https://cdn.gib.gov.tr/api/gibportal-file/file/getFileResources?objectKey=arsiv%2Fyardim-kaynaklar%2Fyararli-bilgiler%2FBeyannameVermeveOdemeSureleri.pdf | GİB "Beyanname Verme ve Ödeme Süreleri" tablosu, dosya tarihi 15 Ocak 2026; metni PDF'ten çıkarılıp okundu |
| SGK prim sayfası | https://www.sgk.gov.tr/Content/Post/1f3a8bec-bca6-4e83-8e5c-f957a7d28af4/Isverenlerin-Prim-Odeme-Islemleri-2025-02-06-03-29-17 | sgk.gov.tr "İşverenlerin Prim Ödeme İşlemleri" |
| VUK | https://www.mevzuat.gov.tr/MevzuatMetin/1.4.213.pdf | 213 sayılı Vergi Usul Kanunu md. 18 (süreler); metin okundu |
| KDV Kanunu | https://www.mevzuat.gov.tr/mevzuatmetin/1.5.3065.pdf | md. 41 ve md. 46; metin okundu |
| Kurumlar Vergisi Kanunu | https://www.mevzuat.gov.tr/MevzuatMetin/1.5.5520.pdf | md. 14 ve md. 32; metin okundu |
| 5510 | https://www.mevzuat.gov.tr/mevzuatmetin/1.5.5510.pdf | md. 86 ve md. 88; metin okundu |
| 2429 | https://www.mevzuat.gov.tr/MevzuatMetin/1.5.2429.pdf | md. 2 ve md. 3 (genel tatiller, hafta tatili Pazar) |
| Diyanet | https://vakithesaplama.diyanet.gov.tr/icerik.php?icerik=153 ve `icerik=154` | 2026 ve 2027 dini günler listesi |

## Kurallar

"Doğrulandı" = vade günü yukarıdaki birincil kaynaklardan birinde açıkça okundu. Beyanname ve ödeme günü ayrı yazılır.

| Anahtar | Beyanname ve ödeme | Hukuki dayanak | Kaynak | Kontrol | Doğrulandı | Notlar |
| --- | --- | --- | --- | --- | --- | --- |
| `kdv_aylik` | Beyan: izleyen ayın 28'i 23.59. Ödeme: beyanname verme süresi içinde (28'i) | KDVK md. 41, 46; VUK Sirküleri 149 | GİB süre tablosu | 14.12.2026 | Evet | Kanun metni beyan için 24'ü, ödeme için 26'sını yazar; GİB tablosu 28'i verir ve Sirküler 149'a dayandırır. Resmî uygulama olarak GİB tablosu esas alındı; Sirküler 149'un kendi metni okunamadı. |
| `muhtasar_aylik` | Beyan: izleyen ayın **26'sı** 23.59. Ödeme: beyanname verme süresi içinde | GVK md. 98; 5510 md. 86 | GİB süre tablosu | 14.12.2026 | Evet | **Düzeltildi:** eski kod 28'i yazıyordu. GVK md. 98 metni taranmış görüntüydü, okunamadı; gün GİB tablosundan. |
| `muhtasar_uc_aylik` | Dönemi izleyen ayın 26'sı (26 Nisan, 26 Temmuz, 26 Ekim, 26 Ocak) | GVK md. 98 | GİB süre tablosu | 14.12.2026 | Evet (gün) | Kimlerin 3 aylık verebileceği okunmadı; takvim bu kural için tarih üretmez. |
| `sgk_prim_odeme` | Ödeme: prim ayını izleyen ayın son günü. Beyan: muhtasar ve prim hizmet ile bildirenler için ertesi ayın 26'sı | 5510 md. 88 (günü Kurum belirler), md. 86 | SGK prim sayfası; beyan günü için GİB süre tablosu | 14.12.2026 | Evet (ödeme günü) | Kanun md. 88 günü "Kurumca belirlenecek gün" diye bırakır; gün SGK'nın kendi sayfasından. Aylık prim ve hizmet belgesi verenlerin günü doğrulanmadı. |
| `gecici_vergi` | 3 aylık dönemi izleyen 2. ayın 17'si 23.59 (17 Mayıs, 17 Ağustos, 17 Kasım, 17 Şubat). Ödeme: beyanname süresi içinde | GVK md. 120; KVK md. 32/2; 7566 sayılı Kanun (4. dönem) | GİB süre tablosu | 14.12.2026 | Evet | 4. dönem 2025 takvim yılından itibaren; takvim 2025 öncesi için 4. dönem üretmez. Özel hesap dönemi olan şirketler için gün farklı olabilir. |
| `damga_surekli` | İzleyen ayın 26'sı 23.59 | 488 sayılı Kanun | GİB süre tablosu | 14.12.2026 | Evet (gün) | Yalnızca sürekli damga vergisi mükellefiyeti olanlar; Damga Vergisi Kanunu metni okunamadı. Takvim tarih üretmez. |
| `kurumlar_yillik` | GİB tablosu: hesap döneminin kapandığı ayı izleyen 4. ayın son günü. KVK md. 14/5 metni: aynı ayın 25'i | KVK md. 14/5 | GİB süre tablosu; mevzuat.gov.tr | 14.12.2026 | **Hayır** | İki birincil kaynak çelişiyor; hangisinin güncel olduğu doğrulanamadı. Tarih üretilmez. |
| `gelir_yillik` | GİB tablosu: Mart ayının son günü; taksitler Mart ve Temmuz sonu (zirai kazancı %75 ve üstü olanlar Kasım ve Aralık sonu) | GVK md. 92, 111 | GİB süre tablosu | 14.12.2026 | **Hayır** | Kanun metni okunamadı (taranmış görüntü); aynı tablodaki kurumlar vergisi satırı kanunla çeliştiği için kanunla karşılaştırılamayan bu satır da doğrulanmış sayılmadı. Tarih üretilmez. |
| `ba_bs` | Yazılmadı | VUK md. 148 ve Genel Tebliğ | okunamadı | 14.12.2026 | **Hayır** | GİB süre tablosunda yok; birincil kaynak okunamadı. Bilgi amaçlı, ödeme yok. |
| `e_defter_berat` | Yazılmadı | e-Defter Genel Tebliği | okunamadı | 14.12.2026 | **Hayır** | GİB süre tablosunda yok; birincil kaynak okunamadı. Bilgi amaçlı, ödeme yok. |

Takvim yalnızca `kdv_aylik`, `muhtasar_aylik`, `sgk_prim_odeme` ve `gecici_vergi` için tarih üretir.
Diğer kurallar listelenir, tarih üretmez.

## Hafta sonu ve resmî tatil

- VUK md. 18/4: resmî tatil süreye dahildir; son gün resmî tatile rastlarsa süre tatili izleyen ilk iş gününün tatil saatinde biter.
- 2429 sayılı Kanun md. 2 ve 3: 1 Ocak, 23 Nisan, 1 Mayıs, 19 Mayıs, 15 Temmuz, 30 Ağustos, 29 Ekim ile dini bayramlar genel tatildir; hafta tatili Pazar'dır.
- SGK prim sayfası aynı kuralı prim ödemesi için yazar (tatilin bittiği günü izleyen ilk iş günü).
- Dini bayram günleri (Diyanet listesi): 2026 Ramazan Bayramı 20-22 Mart, Kurban Bayramı 27-30 Mayıs; 2027 Ramazan Bayramı 9-11 Mart, Kurban Bayramı 16-19 Mayıs. Arefe günleri yarım gündür ve tatil sayılmaz. Hükümetin idari izin olarak verdiği köprü günleri resmî tatil değildir.
- **Cumartesi doğrulanamadı.** VUK md. 18 ve 2429 sayılı Kanun Cumartesi'yi tatil saymıyor; Cumartesi'ye düşen tarihi Pazartesi'ye kaydırma uygulamasının birincil kaynağı okunamadı. Takvim Cumartesi tarihlerini Pazartesi'ye kaydırır ama o satırı **doğrulanmadı** işaretler.
- 2026 ve 2027 dışındaki yıllar için dini bayram tarihleri kayıtlı değildir; o yıllardaki tarihler doğrulanmadı sayılır.

## Bilinen sınırlar

- **Süre uzatmaları:** GİB belirli bir dönem için sirkülerle süre uzatabilir (arama sonuçlarında 2026 Mayıs dönemi için VUK Sirküleri 199 gibi uzatmalar anılıyor; gib.gov.tr bu sayfaları betik olmadan sunmadığı için metinlerini okuyamadım). Bunlar genel kural değildir, kodlanmadı; takvim bunları bilemez. Uzatma varsa gerçek son gün takvimdekinden geç olabilir.
- **2026/Ekim dönemi muhtasar değişikliği:** GİB, Muhtasar ve Prim Hizmet Beyannamesinde 2026/Ekim döneminden (1 Kasım 2026 ve sonrası) itibaren değişiklik yaptığını duyurdu; duyuru metni okunamadı, son gün değişikliği olup olmadığı bilinmiyor.
- **Uygulanabilirlik:** Şirketin hukuki türü, KDV dönemi ve işveren olup olmadığı şirket profilinde tutulmuyor (`Organization` yalnızca `headcount_band`: "10'dan az" gibi bir aralık tutar; bu işveren olup olmadığını söylemez). Takvim bu yüzden hiçbir beyannamenin şirkete uygulandığını iddia etmez; "uygulanabilirlik: bilinmiyor" der.
- Sektöre özel vergiler (ÖTV, KKDF, banka ve sigorta muameleleri vergisi, turizm payı, konaklama vergisi vb.) kapsam dışıdır.
- 3 aylık KDV ve 3 aylık muhtasar dönemi olan mükellefler için takvim aylık gün üretir.
- **Tek kaynak:** vade günü yalnızca `tax_rules.py` kayıtlarında tanımlanır, `tax_calendar.py` üzerinden okunur. e-Fatura vergi takvimi (`gib_efatura.compute_tax_calendar`, `/efatura/tax-calendar/{dönem}`) ve vergi ajanı (`/tax` ekranı) tarihlerini buradan alır; kuralın kaynağı ve doğrulandı bilgisi tarihle birlikte gösterilir. `tests/test_tax_due_dates_single_source.py` başka bir modül vade günü tanımlarsa başarısız olur.
- **Tutarlar:** e-Fatura takvimi tek bir tutar verir: dönemin fatura kayıtlarındaki KDV farkı (kesilen eksi alınan fatura KDV'si); beyanname farklı olabilir, ekranda ve yanıtta böyle yazar. Geçici vergi, stopaj, SGK ve kurumlar vergisi tutarı hesaplanmaz ("hesaplanmadı"): sabit oranların (%20, %15, %22,5, %25) resmî kaynağı kayıtlı değildi ve tahminleri indirimleri, devreden KDV'yi, zarar mahsubunu, istisnaları bilemez. Eski kayıtlar değiştirilmeden, bu uyarıyla gösterilir.
- Tutar (nakit radarı): takvim vergi tutarı hesaplamaz. Nakit radarındaki vergi tutarı yalnızca şirketin kendi banka geçmişindeki geçmiş ödemelerin ortancasıdır ve "tahmini" olarak gösterilir.
- Takvim bir hatırlatmadır, vergi veya hukuk tavsiyesi değildir; tarihleri mali müşavirinizle teyit edin.
