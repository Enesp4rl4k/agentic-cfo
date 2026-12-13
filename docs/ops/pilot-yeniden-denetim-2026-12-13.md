# Pilot yolculuğu yeniden denetimi (2026-12-13)

12 Aralık denetimindeki 16 bulgu, #214 ve #219-#225 birlikte `master`'a (`6ebc7045`) girdikten sonra, yeni bir pilot kullanıcı gibi baştan yürünerek tekrar denendi. **Yalnızca bulgu içerir; ürün kodu ve testler değiştirilmedi.**

## Nasıl denendi

- Arka uç: `frontend/e2e/support/start_backend.py`'nin aynı ayarlarıyla (SQLite, `APP_CLOCK_START=2026-11-25`, e-posta gönderilmez, Redis ve işçi yok: analiz satır içi çalışır). Pilot davet yolunu gerçekten çalıştırmak için arka uç, aynı veritabanıyla `REGISTRATION_MODE=invite_only` ve `PLATFORM_OPERATOR_EMAILS` ile yeniden başlatıldı (başlatıcı betik denetim klasöründe, commit edilmedi).
- Ön uç: `next dev` (3000). Tarayıcı: kurulu Google Chrome, Playwright ile. Ekran görüntüleri `denetim-ekran/` altında (commit edilmedi).
- Kişiler: A = Ayşe (kayıt olan sahip, "Deniz Tekstil A.Ş.", ücretsiz plan, aynı zamanda operatör), B = Mehmet (pilot davetiyle açılan "Kaya Mensucat A.Ş." sahibi, pilot planı), C = Zeynep (B'nin davet ettiği mali müşavir), Ayşe ayrıca B'ye analist olarak katıldı (iki şirketli kullanıcı).
- Gerçek LLM anahtarı yok; hiçbir adım anahtar gerektirmedi. E-postalar gönderilmedi, outbox okundu. Bu makinede `langgraph.checkpoint.postgres` yok: "CFO graph checkpointer disabled" uyarısı ortamsaldır, bulgu sayılmadı.
- Ortamla ilgili bir not: banka ekstresi 23.11'de bitiyor, tarayıcı saati de 25.11'e sabitlendi; sayılar 12 Aralık denetimiyle aynı: kasa ₺116.500, nakit pisti 21,8 ay.

## 1. Orijinal 16 bulgunun durumu

Etiketler: **DÜZELDİ** (ekranda görüldü), **KISMEN**, **DÜZELMEDİ**, **KONTROL EDİLEMEDİ**.

| # | Bulgu | Durum | Ekranda görülen (ekran görüntüsü) |
|---|-------|-------|-----------------------------------|
| 1 | Girişten sonraki ilk ekran | **KISMEN** | Yönlendirme düzeldi: verisi olmayan şirket girişte `/baslangic`'a (`07-giris-sonrasi-bos-sirket.png`), verisi olan `/nakit-radari`'na düşüyor (`b-veri-ana_ekran.png`). Komuta Merkezi boş şirkette "Henüz veri yok — önce bir dosya yükleyin" diyor (`a-bos-command_center.png`), eski "Analiz başarısız" kalktı. Ama verisi olan şirkette Komuta Merkezi hâlâ sert kodlu öneri gösteriyor ("İşe alımı durdur: Koşu süresi 9 ayı geçene kadar…", radar 21,8 ay derken) ve "ajan çatışması", "uzlaşma 0.20", "CFO: — Defter: —" gibi iç terimler var (`d-command-center-25sn.png`). Bkz. yeni sorun Y1, Y2. |
| 2 | Veri yokken "dengeli" ve "Defterle Doğrulandı" | **DÜZELDİ** | Boş şirkette radar: "Bülten hazırlanamadı: şirketiniz için henüz veri yok", "Nakit pisti: Bilinmiyor", rozet ve Yaptım/Ertele/Gerek Yok yok (`a-bos-nakit_radari.png`). Seyir defteri: "Henüz seyir defteri yok … Bir şey uydurmak yerine kayıt yazılmadı" (`a-bos-bulten.png`). |
| 3 | Sütunları tanınmayan dosya | **DÜZELDİ** | `Ad;Soyad;Şehir`: yükleme ekranında "Bu dosyada tarih ve tutar sütunları bulunamadı … Bulunan başlıklar: Ad, Soyad, Şehir", sütun eşleştirme paneli (`e1-yanlis-kolon.png`). "Yine de yükle" sonrası düz Türkçe ret, `/onay` boş (`e4-yine-de-yukle.png`, `e7-onay-sonra.png`). Düz metinli `.csv`: "Bu analiz tamamlanamadı — Bu dosyadan işlem okunamadı. Dosyanın bir banka ekstresi ya da fatura listesi olduğunu kontrol edin." (`e6-metin-csv-sonuc.png`); onay bekleyen yok. Artık: hata listesinde "'date'", "'amount'" İngilizce alan adları kalmış (Y9). |
| 4 | Oturum süresi dolunca | **DÜZELDİ** | 401 simüle edilince `/auth/login?reason=session_expired&callbackUrl=%2Fnakit-radari`; sayfada "Oturumunuzun süre…" açıklaması var (`y-oturum-doldu.png`). |
| 5 | Giriş hız sınırı | **KISMEN** | Ekranda: "Çok fazla deneme yapıldı. Lütfen 44 saniye sonra tekrar deneyin." sınırdayken doğru şifre de aynı mesajı alıyor (`z-giris-sinir.png`); eski "E-posta veya şifre hatalı" yanılgısı gitti. Ön uç sunucusunun istemci IP'sini iletmediği (müşterilerin tek kovada toplanması) yerel ortamda **kontrol edilemedi**. |
| 6 | Raporlar sayfası | **DÜZELDİ** | Hem boş hem dolu şirkette `/reports` hatasız açılıyor; "Tahmin karnesi: Tahmin Kaydı Yok — karşılaştırılacak geçmiş tahmin henüz oluşmadı", rapor listesi ve Excel/JSON indir var (`c-veri-reports.png`, `a-bos-reports.png`). |
| 7 | /cfo ile radar aynı sayıyı vermiyor | **DÜZELDİ** | `/cfo` "Şirketin nakit durumu" kutusu radarla aynı cümleyi veriyor: "Nakit pisti yaklaşık 21,8 ay (23 Kasım 2026 ekstresindeki kasa ₺116.500,00 …)" ve "yalnızca şu dosyayı kapsar: fatura-listesi.csv" notu (`c-veri-cfo.png`). Bkz. Y3 (aynı sayfanın aşağısı). |
| 8 | Plan görünümü ve kota | **KISMEN** | Pilot davetiyle açılan şirkette kenar çubuğu "Planınız: Pilot", `/billing` "Aylık dosya yükleme hakkı: 100 … Şu an çevrimiçi ödeme açık değil", çalışma alanı "Pilot planı" (`l-pilot-billing.png`, `l-pilot-settings_workspace.png`): düzeldi. Aynı dosyanın tekrarı kotadan düşmüyor (ücretsiz planda 3 limitle 3 kez aynı ekstre kabul edildi; `usage_events` tablosunda her biri +1/−1 iade) (`v-kota-1..3.png`). **Ama** kota dolunca yükleme ekranı "İstek hatası" başlığı ve biçim listesi gösteriyor; asıl cümle ("Aylık dosya yükleme limitiniz doldu (3/3 …) … platform yöneticinizle iletişime geçin") ekranda yok (`w-kota-2.png`; mesaj ağ yanıtında). Bkz. Y4. Ayrıca `/billing/success` bkz. Y5. |
| 9 | "Tamamlandı" ile defterin yazılması arası | **DÜZELDİ** | 3.000 satırlık ekstrede `/pnl` sayfasında "Defter güncelleniyor… Yüklediğiniz dosya okundu; satırları şirket defterine yazılıyor. Aşağıdaki rakamlar bunu henüz içermiyor, kendiliğinden yenilenecek." göründü (7. saniyeden ~25. saniyeye) ve sonra kendiliğinden kalktı (`o-3000-GUNCELLENIYOR-6.png`). Bkz. 3(a). |
| 10 | E-postalar | **KISMEN** | Görülen iki e-posta: pilot daveti ("Tiphys'e davet edildiniz: Kaya Mensucat A.Ş.", imza "Tiphys", tek dil) ve ekip daveti ("Tiphys: … şirketine davet edildiniz. Rolünüz: Mali müşavir.", tek dil, rol Türkçe). Şifre sıfırlama ve Pazartesi bülteni e-postası bu turda tetiklenmedi (bülten e-postası için `monday-tick` çalıştırılmadı) → o iki metin **kontrol edilemedi**. |
| 11 | Aydınlatma metni / koşullar bağlantısız | **DÜZELMEDİ** | İlk girişte hâlâ "Sürüm taslak-1 — Bu metnin bağlantısı henüz tanımlanmamış" ve yine de "Okudum, kabul ediyorum" (`04-baslangic-aydinlatma.png`, `r-musavir-aydinlatma.png`). Ortam ayarı olabilir (önceki denetimdeki not geçerli). |
| 12 | Boş durum hataları | **KISMEN** | `/pilot` sıradan sahibe "Bu sayfa sizin için değil" (düzeldi; `f12-pilot.png`). `/smmm` temiz boş durum ("SMMM olarak kayıt ol") ama ağda 404 (`f12-smmm.png`). `/settings/alerts` hatasız açılıyor. `/risk` yalnızca verili şirkette görüldü ("Risk analizi henüz çalıştırılmadı"); boş şirkette **kontrol edilemedi** (denetimde elde boş şirket kalmadı). |
| 13 | Biçim ve dil karışıklığı | **DÜZELMEDİ** | `100.0% marj`, `-5.6% marj`, "Gelir (Revenue)", `OBSERVE · ORIENT · DECIDE · ACT`, tarih başlığı `2026-11-25 – 2027-02-23`, haftalık tabloda ISO tarihler, "What-If Senaryo Simülatörü … Monte Carlo", `₺62,500` ile `₺62.500` yan yana (CFO yorumu) hâlâ var (`b-veri-nakit_radari.png`, `11-banka-sonuc.png`). |
| 14 | Boş şirket adı, para birimi uyarısı | **KONTROL EDİLEMEDİ** | Yalnızca API'de görülmüştü; arayüzde ad düzenleme alanı bu turda denenmedi. Çalışma alanı ekranında "Temel para birimi" seçicisi (USD, EUR…) duruyor; değiştirmeyi denemedim. |
| 15 | Eylem reddinde yazılmamış gerekçe | **KONTROL EDİLEMEDİ** | Ekranda denenmedi (eylem merkezi bu veriyle çıkmadı). Kodda `frontend/src/lib/api/actions.ts:29` ve `backend/app/api/actions.py:34` hâlâ "CEO tarafından uygun bulunmadı" yazıyor: yani büyük olasılıkla durum aynı (yalnızca koddan). |
| 16 | Yükleme hata paneli | **KISMEN** | Panelin biçim listesi artık sayfayla uyumlu: ".csv, .xlsx, .xls, .pdf, .xml" (`w-kota-2.png`). 500 metni yeniden yazılmış (kodda "Beklenmeyen bir hata oluştu… bize yazın", `backend/app/main.py:323`); ekranda gerçek 500 üretemedim, simüle ettiğim yanıtta benim yazdığım metin göründü, o yüzden yeni metni ekranda **doğrulayamadım**. Kota hatası paneli için Y4. |

Sayım: DÜZELDİ 6 (2, 3, 4, 6, 7, 9), KISMEN 6 (1, 5, 8, 10, 12, 16), DÜZELMEDİ 2 (11, 13), KONTROL EDİLEMEDİ 2 (14, 15).

## 2. Hiç kanıtlanmamış dört şey

**(a) "Defter güncelleniyor" gerçek büyük yüklemede**: görüldü (bulgu 9). 3.000 satırlık ekstre `/pnl`'de bildirimi gösterdi ve kendiliğinden kaldırdı. 10.000 satırlık (662 KB) dosyada ise bildirim görünmedi, çünkü yerel ortamda analiz arka uç sürecinin içinde (Redis/işçi yok) çalışıyor ve süreç ~90 sn boyunca hiçbir isteğe yanıt vermedi: radar sayfası "Nakit radarı hazırlanıyor…" ile bekledi, bir noktada tarayıcıda CORS hatası düştü (arka uç yanıt veremeyince). Bu büyük olasılıkla ortamsal (işçili üretimde olmaz) ama **kanıtlanmadı**; pilot için "büyük dosya yüklerken tüm şirket ekranları donuyor" riskini işçili kurulumda ayrıca denemek gerekir.

**(b) Ana ekran yönlendiricisinin diğer giriş noktaları**: şirket değiştirme (menüden "Deniz Tekstil A.Ş.") verisi olan şirkete `/nakit-radari` ile iniyor (`t-org-degistir-sonrasi.png`); davetle katılan mevcut kullanıcı da `/nakit-radari`'na iniyor (`s-ayse-davet-sonrasi.png`); ödeme dönüşü sayfasındaki "Command Center'ı aç" `/nakit-radari`'na gidiyor, "Faturalamaya dön" `/billing`'e (`u-billing-success.png`). Verisi olmayan bir şirkete geçişi deneyemedim (elimde yoktu). Her üç yol da çalışıyor.

**(c) Radar tahmin karnesi karşılaştırması**: **kanıtlanamadı.** Karşılaştırma, kanıtlanmış bakiye tarihinden (23.11) 4 hafta önce saklanmış bir radar tahmini gerektiriyor; yerel ortamda böyle eski bir kayıt üretilemedi (arka uç saatini 28 gün ileri aldım; hedef tarih yine 23.11'de kaldı). Görülen tek durum "Tahmin Kaydı Yok" (hata değil, düz cümle; `bt-reports.png`).

**(d) Davet edilen muhasebecinin ilk gördüğü**: Zeynep (mali müşavir) hesabı davet sayfasında oluşturdu ("Kaya Mensucat A.Ş. şirketine Mali müşavir olarak davet edildiniz"), aydınlatma istemini kabul etti ve doğrudan Nakit Radarı'na indi (`r-musavir-ilk-ekran.png`); "Planınız: Pilot", menüde yükleme dışı kalemler. İlk cümle "Seyir defteri hazırlanıyor…" (şirket sahibinin bülteni henüz yok). Anlaşılır; yalnızca önündeki sayılar benim sentetik ekstremin (−₺15 Mn) sayıları.

## 3. Yeni sorunlar (önem sırasıyla)

Engel sayısı: 0. Önemli/utanç verici: 5. Küçük: 8.

**Utanç verici**

- **Y1. Komuta Merkezi'nde sert kodlu öneri ve iç terimler** (bilinen). `/command-center`, verisi olan şirkette: "İşe alımı durdur — Koşu süresi 9 ayı geçene kadar yeni pozisyonları durdurun" (radar aynı şirket için 21,8 ay diyor; `backend/app/services/semantic/brief.py` ~254-258), "Bu brife 1 açık ajan çatışması dahil", "uzlaşma 0.20", "CFO: — / Defter: —", "Güven eşiği, otomatik devam etmeden önce bu brifi insan incelemesine aldı". Sayfa 10-25 sn iskelet gösteriyor, ağda her açılışta 4 kez `POST /ceo/analyze` 400 (konsol hatası). Ekran: `d-command-center-25sn.png`, `c-veri-command_center.png`.
- **Y2. Komuta Merkezi'nde "TCMB EVDS" etiketli sabit makro değerler**: "USD/TRY ₺32,50, EUR/TRY ₺35,20, Politika faizi %45,0, TÜFE %65,0" (Aralık 2026 için bayat/örnek görünüyor), "Stres altında nakit ömrü: Sınır yok". Canlı veri mi örnek mi sayfadan anlaşılmıyor; kaynak etiketi güven veriyor. (Değerlerin kaynağını kodda aramadım.)
- **Y3. `/cfo` aşağısı çelişkili**: yalnızca fatura dosyası kapsandığı için "12 Aylık Tahmin: +₺0, Hesaplanmadı" ve "Baz senaryoda 12 aylık net nakit akışı 0 ile negatif öngörülmektedir … sürdürülebilirlik riski mevcuttur", "Gider verisi yok" (COGS ₺24.000 varken). CFO yorumunda ham işaretleme: `**Önerilen Eylemler:**`, `[CRITICAL]`, `₺62,500` (nokta/virgül karışık) (`c-veri-cfo.png`, `11-banka-sonuc.png`).
- **Y4. Kota dolunca yükleme ekranı nedeni göstermiyor**: bulgu 8'e bakın (`w-kota-2.png`). Kullanıcı "İstek hatası" ve alakasız biçim listesi görüyor; limit ve "platform yöneticinizle iletişime geçin" cümlesi görünmüyor.
- **Y5. `/billing/success?plan=pro`**: adresi elle yazan herkese "Abonelik etkinleştirildi — pro planı ödemeniz tamamlandı. Stripe ile eşitlenmesi birkaç dakika sürebilir." diyor; ödeme açık değilken ve sağlayıcı Stripe değilken (`u-billing-success.png`). Ücretsiz şirketin `/billing` sayfası ise dürüst ("Şu an çevrimiçi ödeme açık değil").

**Küçük**

- Y6. `.txt` dosyası yükleme alanına bırakılınca hiçbir şey olmuyor ve mesaj yok (alan yalnızca `.csv,.xlsx,.xls,.pdf,.xml` kabul ediyor, ama reddedildiği söylenmiyor). `e2-metin.png`.
- Y7. Reddedilen dosyalar "Son analizler" kenar çubuğunda kırmızı satır olarak birikiyor (aynı `toplanti-notlari.csv` iki kez) (`e7-onay-sonra.png`, `h-pilot-operator.png`).
- Y8. Kayıt sayfasında pilot müşteriye "14 gün ücretsiz, kredi kartı yok" ve "12 AI ajan paralel çalışır" yazıyor; pilotta ücretsiz deneme yok, ödeme kapalı (`03-kayit-sonrasi.png`). Kayıt sayfasında konsolda React "hydration" hatası.
- Y9. Hata listesinde "Zorunlu kolon bulunamadı: 'date' … 'amount'" İngilizce alan adları (`e1-yanlis-kolon.png`).
- Y10. Çalışma alanı ekranı: "Workspace Ayarları", "Organizasyonunuzu", "(owner)", "(smmm)", "Yerel ayar (locale)", "CIDR", adres `/kaya-mensucat-aş` (Türkçe karakterli kısa ad). Pilot sahibinin göreceği ilk ayar ekranlarından.
- Y11. `/pilot` (operatör): ağda kimlik doğrulamasız `GET /pilot/status` 401 ve `GET /pilot/decision-metrics` 404 (konsol hataları); açıklama "Davet kodları ve kullanıcı feedback'leri"; davet formunda şirket adı alanı yok, "Not (ör. şirket adı)" alanı şirket adı olarak kullanılıyor (`h-pilot-operator.png`, `i-pilot-davet-olustu.png`).
- Y12. Şirketi olmayan bir operatör hesabı `/pilot` açınca `/baslangic`'a atılıyor ve konsolda altı 400 var (`g-op-pilot.png`). Pilot operatörü kendi şirketi olmadan yönetim sayfasına giremiyor.
- Y13. `/baslangic`: "4 adımdan 1'i tamam" yazarken beş adım listeleniyor (beşincisi "isteğe bağlı").

## 4. Bilinen açık maddelerin durumu

- Sert kodlu "İşe alımı durdur … 9 ay": **hâlâ var** (Y1).
- 13 (biçim/dil karışıklığı): **hâlâ var**.
- 14 (boş ad, para birimi uyarısı): ekranda denenmedi.
- 15 (kullanıcı yazmadan ret gerekçesi): ekranda denenmedi; kodda hâlâ var.
- Davet yanıtındaki `mail_notice`: **hâlâ iki dilli** ("Geliştirme modu: e-posta gönderilmedi … Development mode: the e-mail was recorded, not sent."); yalnızca geliştirme modunda döner (`i-pilot-davet-olustu.png` isteğinin yanıtı).

## 5. Çalışanlar (bu turda yeniden görülenler)

- Üç sayı mutabık: kasa ₺116.500; nakit pisti 21,8 ay (radar, seyir defteri, `/cfo` kutusu aynı cümle); C şirketi gelir tablosu geliri ₺62.500, gideri ₺66.000, EBITDA −₺3.500.
- Pilot daveti uçtan uca: operatör `/pilot`'tan oluşturdu, e-posta outbox'a yazıldı, davet sayfası "Kaya Mensucat A.Ş. şirketi için davet edildiniz", hesap açılınca sahip doğrudan `/baslangic`'a indi, plan "Pilot".
- Davetle katılım: yeni kullanıcı için hesap oluşturma, mevcut kullanıcı için "mevcut şirketleriniz olduğu gibi kalır" onayı; şirket değiştirici iki şirketi rolleriyle listeliyor ("Sahip", "Analist").
- Aynı dosyanın tekrarı kotadan düşmüyor (iade kaydı veritabanında).

## 6. Kanıtlanamayanlar (kontrol edilemedi)

- Tahmin karnesi karşılaştırması (4 hafta eski radar kaydı üretilemedi).
- 10.000 satırlık yüklemede "Defter güncelleniyor" (yerel satır içi analiz arka ucu donduruyor; işçili kurulumda denenmeli).
- Giriş hız sınırında istemci IP'sinin iletilmesi (üretim topolojisi yok).
- Bulgu 10: şifre sıfırlama ve Pazartesi bülteni e-postalarının yeni metni.
- Bulgu 12: boş şirkette `/risk`.
- Bulgu 14 (arayüzde ad/para birimi) ve 15 (ret gerekçesi).
- Gerçek bir 500 yanıtında yeni hata metni.
- Gerçek LLM ile yapılan hiçbir adım (anahtar yok; bu turda gerekmedi).
- Üretim derlemesi (yalnızca `next dev`), gerçek SMTP/teslim, 375 px dışındaki ekran boyutları (bu turda mobil denenmedi), erişilebilirlik.
- Verisi olmayan bir şirkete şirket değiştirerek geçiş.
- Gerçek dünya dosyaları (Logo/Paraşüt çıktıları, XLSX, PDF, Windows-1254); yalnızca UTF-8 CSV.
