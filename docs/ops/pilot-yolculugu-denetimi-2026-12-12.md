# Pilot yolculuğu denetimi (2026-12-12)

Bu belge, bir pilot şirketin ilk haftasını müşteri gibi yürüyerek yapılmış keşif denetimidir. **Yalnızca bulgu içerir; ürün kodu değiştirilmedi.**
Tabanı: `origin/master`. Amaç: gerçek bir müşterinin önünde bizi zor durumda bırakacak şeyleri bulmak.

Kullanılan ilke: sistem ÖNERİR, insan KARAR VERİR; eksik veri eksik olarak gösterilir, sessizce varsayılana çevrilmez; her karar noktası kaydedilir.

## Nasıl denendi

- Arka uç: `frontend/e2e/support/start_backend.py` (8000, SQLite, `APP_CLOCK_START=2026-11-25`, kayıt `open`, e-posta doğrulaması kapalı, Redis yok: analiz satır içi çalışıyor).
- Ön uç: `next dev` (3000). Tarayıcı: Playwright'ın indirilmiş Chromium'u bu makinede açılmadı (`spawn UNKNOWN`); `channel: 'chrome'` (kurulu Google Chrome) ile çalıştı. Ekran görüntüleri `denetim-ekran/` altında (commit edilmedi).
- Altı şirket ve üç üye kullanıldı: A (veri yüklü, pilot planı), B (kötü dosyalar), C (banka+fatura, arayüzden yüklendi), D (arayüzden kötü dosyalar), E (10 bin satır), F (boş, yeni). Pilot planı, pilot daveti yerine test veritabanına `billing_subscriptions` satırı eklenerek verildi (pilot davetinin kendi yolu çalıştırılmadı).
- Üç kontrol elle mutabık: (1) açılış kasası ₺116.500 = ekstrenin son bakiyesi, (2) kasa ömrü 21,8 ay = 116.500 / ((38.000 − 42.000 − 12.000) / 3), (3) C şirketinin gelir tablosu geliri ₺62.500 = ekstredeki iki tahsilat (50.000 + 12.500), gider ₺66.000 = 3×12.000 + 30.000; EBITDA −₺3.500. Radar, bülten, defter özeti ve e-posta aynı rakamları veriyor. **Bunlar tutuyor.**

Etiketler: **DOĞRULANDI** = çalıştırılıp görüldü. **KODDAN** = yalnızca kod okunarak çıkarıldı.

## Özet tablo

| # | Önem | Bulgu | Kanıt |
|---|------|-------|-------|
| 1 | engel | Girişten sonra açılan ilk ekran (Komuta Merkezi) verisi olmayan şirkete "Analiz başarısız … Arka uç servisinin çalıştığından emin olun" diyor; verisi olana İngilizce/çelişkili içerik gösteriyor | DOĞRULANDI |
| 2 | engel | Veri yokken radar ve bülten "nakit durumu dengeli seyrediyor" der, "Defterle Doğrulandı" rozeti basar, Yaptım/Ertele/Gerek Yok düğmesi sunar; tıklanırsa boşluğa karar kaydedilir | DOĞRULANDI |
| 3 | önemli | Sütunları tanınmayan dosya "onayınızı bekliyor"; sayfa boş, onay ekranı İngilizce teknik neden gösterip 0 satırı "Onayla ve tamamla" diye sunuyor | DOĞRULANDI |
| 4 | önemli | Oturum süresi dolunca kullanıcı açıklamasız giriş sayfasına atılıyor, nerede kaldığı kaybolur | DOĞRULANDI + KODDAN |
| 5 | önemli | Giriş hız sınırı IP başına 5/dk; sınıra takılan doğru şifre "E-posta veya şifre hatalı" olarak görünür; ön uç sunucusu istemci IP'sini iletmediği için tüm müşteriler tek kovada olabilir | DOĞRULANDI + KODDAN |
| 6 | önemli | Ana menüdeki "Raporlar" verisi olan şirkette bile "Tahmin karnesi okunamadı" ve "job kimliğiyle panel açın" diyor | DOĞRULANDI |
| 7 | önemli | `/cfo` "Üst üste 0 tam ay var … nakit pisti hesaplanmadı" der; radar/bülten aynı veri için 21,8 ay der. Gelir tablosu/CFO yalnız son dosyayı, radar defteri okuyor | DOĞRULANDI |
| 8 | önemli | Pilot şirket ekranda "Free Plan"; üç yükleme sonrası 402 ve "/billing'e git"; tekrar yüklenen aynı dosya da kotadan düşer | DOĞRULANDI + KODDAN |
| 9 | önemli | Büyük dosyada iş "tamamlandı" görünür ama defter ~20 sn sonra yazılır; arada radar "bakiye yok" der | DOĞRULANDI (tek gözlem) |
| 10 | önemli | E-postaların hiçbirinde "Tiphys" yok; hepsi TR/EN karışık; rol ham ("viewer"); küçük harfli "try", "sgk" | DOĞRULANDI |
| 11 | önemli | Aydınlatma metni ve koşullar "bağlantısı henüz tanımlanmamış", sürüm "taslak-1"; kullanıcı okuyamadığı metni kabul ediyor; kabul kapısı yalnızca arayüzde | DOĞRULANDI (ortam ayarı olabilir) |
| 12 | küçük | Boş durum hataları: `/smmm`, `/risk`, `/pilot`, `/settings/alerts` | DOĞRULANDI |
| 13 | küçük | Biçim/dil karışıklığı: `100.0% marj`, ISO tarihler, `Gelir (Revenue)`, OBSERVE·ORIENT·DECIDE·ACT, `/mo` | DOĞRULANDI |
| 14 | küçük | Şirket adı boşluktan oluşabilir; para birimi tek çağrıyla TRY→USD çevrilir, uyarı yok | DOĞRULANDI (API) |
| 15 | küçük | Eylem reddinde kullanıcı gerekçe vermese de "CEO tarafından uygun bulunmadı" kaydedilir | KODDAN |
| 16 | küçük | Yükleme hata paneli yanlış biçim listesi sunuyor; 500 metni "sistem yöneticisiyle iletişime geçin" diyor | DOĞRULANDI + KODDAN |

Sayım: engel 2, önemli 9, küçük 5.

## Çalışanlar (bulgu değil, kanıt)

- **Tenant yalıtımı**: A şirketinin sahibi ve izleyicisi, B ve C şirketlerinin gerçek kimlikleriyle 25 uç noktayı denedi (`/analysis/{id}`, `/analysis/{id}/transactions`, `/analysis/{id}/decision-packet`, `/dashboard/{id}`, `/analysis/{id}/approve|reject`, `/held-rows/release|reject`, `DELETE /org/invites/{id}`, `DELETE /org/members/{id}`, `/reports/{id}`, `/risk-cascade/from-job`, `/swot/from-job`, `/anomalies/{id}`, `/context/{org}`, `POST /org/switch`, `/negotiation/conflicts/{org}`, `?org_id=` parametresi). Hepsi 403/404; `?org_id=B` verilen `GET /ledger/summary` kendi verisini döndürdü. Sızıntı yok.
- **Roller**: izleyici ve analist; `POST /org/invite`, `PATCH /org/me`, `GET /org/invites`, `POST /org/base-currency`, `POST /privacy/exports`, `PUT /privacy/ai-data-mode`, `GET /decision-records`, `POST /compliance/org-erasure/request`, `DELETE /org/members/*`, `POST /billing/checkout`, `/held-rows/release`, `/briefing/monday/respond`: hepsi 403, Türkçe mesaj. İzleyici yüklemede 403, analist yüklemede 201 (tasarım gereği).
- **Yinelenen yükleme**: aynı banka dosyası ikinci kez yüklenince `new 0, already 6`, satır sayısı ve toplamlar değişmedi. Bir satır eklenmiş yeni dışa aktarım `new 1, already 6`. Katlanma yok.
- **Türkçe biçimler**: `1.234,56`, `-5.000,00`, `31.12.2025` doğru okundu; `32.13.2025` "tarih okunamadı", `abc` "tutar okunamadı" olarak bekletildi. Boş dosya Türkçe ve açık: "Dosya boş — analiz yapılamıyor".
- **Kararlar kaydediliyor**: bülten cevabı (`owner_statement`, kanıt: bülten kimliği + parmak izi), dosya yönü cevabı, bekleyen satır çözümü, para birimi onayı: hepsi `decided_via=human` ile günlükte.
- **Şifre sıfırlama**: bağlantı tek kullanımlık; yeniden kullanım "Bu sıfırlama bağlantısı daha önce kullanılmış."; eski şifre 401. Yanlış şifre mesajı genel ve Türkçe; bilinmeyen adres aynı yanıtı alıyor.
- **Hata durumları** (ağ katmanında simüle): radar 500 → "Nakit radarı yüklenemedi."; takılan istek 15 sn sonra "Nakit radarı hazırlanıyor…"; bağlantı kopması → "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edip yeniden deneyin."; 401 → girişe yönlendirme (bkz. 4).
- Çıkış çalışıyor; çıkıştan sonra korunan sayfa `callbackUrl` ile girişe gidiyor. 375 px genişlikte radar düzgün (yatay taşma 7 px).

## Bulgular

### 1. [engel] Girişten sonraki ilk ekran: Komuta Merkezi (DOĞRULANDI)

**Adımlar**: yeni şirket kur, çıkış yap, tekrar giriş yap (kayıt sonrası `/baslangic`'a gidilir, her sonraki girişte `/command-center`'a). Aynısı yalnızca bekleyen dosyası olan şirkette (D).
**Görülen**: `/command-center` başlığında "Analiz başarısız — Command Center verisi yüklenemedi. Arka uç servisinin çalıştığından emin olun. [Tekrar dene]" (ağda `POST /api/v1/ceo/analyze` 400). Ekran görüntüsü: `denetim-ekran/f-landing.png`. Arka uç sağlıklı; sorun yalnızca verinin olmaması.
Verisi olan şirkette (A) aynı sayfa: "Şirket sağlığı 96/100 — istikrarlı seyir", "İşe alımı durdur: Koşu süresi 9 ayı geçene kadar…" (radar 21,8 ay diyor), "revenue_vs_canonical_inflow (cfo — canonical).güven 20%", "Ajan sağlık servisine ulaşılamıyor — CompanyContext'ten…", "Yönetim katmanı v1.5 | degraded", "System is stable; keep monitoring and run routine verification checks.", "Risk 17g önce", "Denetim 17g önce" (kimsenin çalıştırmadığı adımlar için geçmiş tarih; harness saati 2026-11-25 olduğundan bu satır gerçek dağıtımda farklı çıkabilir).
**Beklenen**: ilk ekran, müşteriye yol gösteren `/baslangic` ya da `/nakit-radari` olmalı; verisiz durum "henüz veri yok, şunu yükleyin" demeli; müşteriye sızan dahili terimler (CompanyContext, canonical, degraded) görünmemeli. "Arka uç … emin olun" teknik bir metin, kullanıcının yapabileceği bir şey değil.
**Kod**: `frontend/src/lib/routes.ts:16` (`APP_HOME = "/command-center"`), `frontend/src/app/auth/login/page.tsx:56`, `frontend/src/app/(dashboard)/command-center/page.tsx:782`, `frontend/src/lib/i18n/messages/tr.ts:3599`.

### 2. [engel] Veri yokken "dengeli" ve "Defterle Doğrulandı" (DOĞRULANDI)

**Adımlar**: yeni şirket, hiç dosya yok, `/nakit-radari` (ve `/bulten`).
**Görülen** (`denetim-ekran/e-radar.png`): aynı kartta hem "başlangıç bakiyeniz bilinmiyor … nakit açığı hesaplanamadı" hem de "ÖNERİLEN AKSİYON — Nakit takibi — Bu hafta nakit durumu dengeli seyrediyor. [Yaptım] [Ertele] [Gerek Yok]"; sağ üstte yeşil "Defterle Doğrulandı" rozeti. API: `GET /briefing/monday` `has_data=false` iken `action_type="monitor"`. `POST /briefing/monday/respond` boş şirkette de kabul edilir; günlüğe "owner_statement / reported_done" yazılır.
**Beklenen**: ilke "eksik veri eksik gösterilir". Veri yokken "dengeli" bir değer yargısıdır ve doğru değildir; öneri ve karar düğmeleri çıkmamalı; "Doğrulandı" rozeti yalnızca doğrulanmış defter varken görünmeli.
**Kod**: `backend/app/services/monday_briefing.py:281-284` (`else` kolu: "monitor"/"dengeli"); `frontend/src/app/(dashboard)/nakit-radari/page.tsx:76` (rozet koşulsuz; `briefing.has_data`/`verified` bakılmıyor).

### 3. [önemli] Sütunları tanınmayan dosya (DOĞRULANDI)

**Adımlar**: `Ad;Soyad;Şehir` başlıklı iki satırlık CSV'yi `/upload`'a bırak (D şirketi; `denetim-ekran/u-apiD-wrongcols-3.png`).
**Görülen**: `/pnl?job=…` sayfası: "Bu analiz onayınızı bekliyor — Sonuçlar aşağıda, ama siz onaylayana kadar şirket görünümüne yazılmadı." ve altında hiçbir şey yok. `/onay`: "wrongcols.csv — Güven puanı %40 … data_ingestion adımı tamamlanamadı: LLM returned no transactions from the document. [Onayla ve tamamla] [Reddet]". "Onay bekleyenler" rozeti 1. Karar Paketi "12 ay gelir 0".
**Beklenen**: "Bu dosyada tarih ve tutar sütunları bulunamadı; başlıkları kontrol edin ya da sütunları eşleştirin" gibi bir cümle, boş sayfa yok, İngilizce neden yok, 0 satırlık analize "onayla" düğmesi yok. (Boş dosyada panel doğru çalışıyor; bu yol onu atlıyor.)
**Kod**: `backend/app/agents/data_ingestion.py:532` (İngilizce `detail`), `backend/app/services/held_analysis.py:25`, `frontend/src/components/held-analyses/HeldReasons.tsx:28` (`step_flagged` ham `detail`'ı gösteriyor).

### 4. [önemli] Oturum süresi dolunca (DOĞRULANDI + KODDAN)

**Adımlar**: giriş yap, API yanıtlarını 401 yaptır (süresi dolmuş token), `/nakit-radari`'na git.
**Görülen**: `/auth/login?reason=session_expired`'a atılır; giriş sayfasında hiçbir açıklama yok (`denetim-ekran/err-expired401.png`). `reason` parametresini okuyan kod yok. Yönlendirme `callbackUrl` taşımıyor; yeniden girişte kullanıcı `/command-center`'a düşer (bkz. 1), yarım kalan işlem kaybolur.
**Beklenen**: "Oturumunuzun süresi doldu, yeniden giriş yapın" ve kaldığı sayfaya dönüş.
**Kod**: `frontend/src/lib/api/client.ts:63,91,94,147` (hedef `?reason=`, `callbackUrl` yok); `frontend/src/app/auth/login/page.tsx` (`reason` okunmuyor).

### 5. [önemli] Giriş hız sınırı (DOĞRULANDI + KODDAN)

**Adımlar**: aynı IP'den 6 yanlış giriş (herhangi adreslerle), ardından doğru şifreyle arayüzden giriş.
**Görülen**: 6. istekte 429; bilinmeyen bir adres de aynı kovada (sınır adrese değil IP'ye bağlı). Doğru şifre arayüzde "E-posta veya şifre hatalı. Lütfen tekrar deneyin." gösteriyor (ağda `CredentialsSignin`).
**Beklenen**: "Çok fazla deneme, 45 saniye sonra tekrar deneyin". Ayrıca, girişi yapan `authorize()` Next.js sunucusundan `fetch` ile arka uca gider ve `X-Forwarded-For` iletmez; `TRUSTED_PROXY_*` ayarı olmadan arka uç yalnızca soket adresini görür. Üretimde bu, tüm müşterilerin girişlerinin tek kovada (5/dk) toplanması demek olabilir: Pazartesi 09:00'da birkaç kişi aynı anda girince birbirini kilitler. (KODDAN; gerçek dağıtım topolojisi bu denetimde yok.) `frontend/e2e/README.md` bu sınırı biliyor ve test hızını buna göre ayarlıyor.
**Kod**: `frontend/src/lib/auth.ts:67-82` (`!res.ok → return null`, 429 ayırt edilmiyor); `backend/app/middleware/rate_limit.py:54`; `backend/app/core/client_ip.py`.

### 6. [önemli] "Raporlar" sayfası (DOĞRULANDI)

**Adımlar**: verisi olan şirkette ana menüden "Raporlar" (`/reports`).
**Görülen**: "Tahmin karnesi okunamadı. Analiz seçilmedi. Raporlarını görmek için bir job kimliğiyle panel açın." Ağda `GET /api/v1/pilot/radar-backtest` 404 (iki kez).
**Beklenen**: "Raporlar" dört ana ekrandan biri. Geçmiş tahmin yoksa bu hata değil "henüz karşılaştırılacak tahmin yok" olmalı; "job kimliği" müşteri dili değil, rapor listesi için kimlik gerekmemeli.
**Kod**: `frontend/src/lib/i18n/messages/tr.ts:1831` (`noJob`), `frontend/src/lib/api/pilot.ts:48`.

### 7. [önemli] Ekranlar birbirini tutmuyor: `/cfo` ve gelir tablosu ile radar (DOĞRULANDI)

**Adımlar**: A şirketi (banka ekstresi + fatura listesi yüklü); `/cfo`, `/pnl?job=<son iş>`, `/nakit-radari`, `/bulten`.
**Görülen**: radar ve bülten: kasa ₺116.500, "Nakit pisti yaklaşık 21,8 ay". `/cfo` "Kritik Uyarılar": "23 Kasım 2026 ekstresindeki bakiyeye göre kasa ₺116.500,00. Üst üste 0 tam ay var; aylık nakit çıkışı için en az 3 tam ay gerekir: nakit pisti hesaplanmadı." Aynı `/cfo` gelir ₺60.000, EBITDA ₺36.000 (yalnızca fatura dosyası); defter özeti geliri 122.500, banka geliri 62.500.
**Beklenen**: bir müşteri iki sekmede iki farklı sonuç görmemeli. `/pnl` kendi tek-dosya doğasını söylüyor ("Bu tablo, yüklenen dosyanın tamamının tek seferlik hesabıdır"); `/cfo` söylemiyor ve kritik uyarı etiketli bir çelişki üretiyor.
**Kod**: `/cfo` iş-bazlı okur; radar/bülten defteri okur (`backend/app/api/ledger.py` cash-radar). Ayrım kaynağı kodda aranmadı.

### 8. [önemli] Plan görünümü ve yükleme kotası (DOĞRULANDI + KODDAN)

**Adımlar**: (a) kayıt sonrası (pilot planı olmayan) şirketten dört dosya yükle; (b) pilot planı satırı olan şirkette `/settings/workspace`, `GET /billing/subscription`, `/org/me`.
**Görülen**: (a) 4. yükleme 402: "Aylık dosya yükleme limitiniz doldu (3/3, paket: Free). Planınızı yükseltmek için /billing sayfasını ziyaret edin"; sayılan üç yükleme arasında aynı dosyanın tekrarı da var. (b) Pilot planı satırı olmasına rağmen çalışma alanı ekranı "Free Plan", `/billing/subscription` `plan: "free"`, `/org/me` `plan: "free"`, kenar çubuğunda "Planı yükselt", `/billing` sayfası "₺990/mo" ile plan satıyor ("Startup'tan enterprise'a yönetim işletim sistemi").
**Beklenen**: pilot müşteri "Pilot" görmeli; ödeme sağlayıcısı kapanırken (Lemon Squeezy 2027-03-31) pilot müşteriye ödeme sayfası sunulmamalı; mükerrer yükleme (`already`) kotadan düşmemeli ya da düşüyorsa söylenmeli.
**Kod**: `backend/app/api/billing.py:97` (`org.subscription_plan`), `backend/app/services/pilot_invites.py:140` ve `backend/app/services/usage_meter.py:128` (yalnızca `BillingSubscription` satırı yazıyor, `org.subscription_plan`'a dokunmuyor). Not: pilot-davet yolunun kendisi çalıştırılmadı; (b) denetimde eşdeğer satır elle eklenerek denendi, kod yolu okunarak teyit edildi.

### 9. [önemli] "Tamamlandı" ile defterin yazılması arasında boşluk (DOĞRULANDI, tek gözlem)

**Adımlar**: 10.000 satırlık, bakiye zinciri tutan CSV (512 KB) yükle (E şirketi); `GET /analysis/{id}` `completed` olunca hemen `GET /ledger/summary` ve `/ledger/cash-radar`.
**Görülen**: iş ~15 sn'de `completed`; o anda `rows: 0`, `revenue: 0`, radar `starting_cash_cents: null`. ~20 sn sonra `rows: 10000`. Sonuç doğru (P&L geliri ₺589.930 = defter 58.993.000 kuruş), ama arada müşteri "tamamlandı" yazısını görüp boş radara bakar.
**Beklenen**: "tamamlandı" yalnızca defter yazıldığında; ya da "defter güncelleniyor" göstergesi.
**Kod**: `company_view.applied/reason: "ledger"` işi tamamlandıktan sonra yazılıyor; tam yer aranmadı. Küçük dosyalarda boşluk gözlenmedi.

### 10. [önemli] E-postalar (DOĞRULANDI; outbox `support/probe.py outbox` ile okundu)

Tetiklenen e-postalar: davet (`org_invite`), şifre sıfırlama (`password_reset`), Pazartesi bülteni (`monday_briefing`; `probe.py monday-tick` ile). Kayıt doğrulama e-postası bu ortamda kapalı olduğundan görülmedi.
**Görülen**:
- Konular: "Davet / Invitation: Sirket A", "Şifre sıfırlama / Password reset", "Pazartesi bülteni — 2026-11-25". Gövdelerin hepsi Türkçe + aynı metnin İngilizcesi; hiçbirinde "Tiphys" geçmiyor (gönderen adı ve imza yok).
- Davet: "Sizi Sirket A şirketine viewer olarak davet ettiler." (rol ham İngilizce kod; davet sayfası aynı rolü "Mali müşavir" diye Türkçe yazıyor).
- Bülten: "Radara dahil değil: vergi ve sgk yükümlülükleri, çek ve senetler, şirket para birimi henüz onaylanmadı: radar yalnızca try kalemlerini içeriyor." (küçük harfli SGK/TRY, iki cümle birleşmiş); konu satırında ISO tarih.
- Bağlantılar çalışıyor (`/auth/accept-invite?token=…`, `/auth/reset-password#token=…`, `/bulten`), yer tutucu metin yok.
**Beklenen**: Türkçe müşteri için tek dilde, "Tiphys" adıyla, rol Türkçe, "25 Kasım 2026" biçimli konu.
**Kod**: `backend/app/services/outbox_immediate.py:113,135,196`; `backend/app/services/briefing_delivery.py:83`; `backend/app/core/currency_totals.py:283` (küçük harfe çevirme `.lower()` ile bozuluyor).

### 11. [önemli] Aydınlatma metni ve koşullar bağlantısız (DOĞRULANDI; ortam ayarı olabilir)

**Adımlar**: ilk girişte çıkan "Devam etmeden önce lütfen okuyun" istemi.
**Görülen**: "Aydınlatma metni — Sürüm taslak-1 — Bu metnin bağlantısı henüz tanımlanmamış. Şirketinizin yöneticisine ya da destek ekibine başvurun." ve aynısı "Kullanım koşulları" için; yine de "Okudum, kabul ediyorum" tek yol ("Kabul etmezseniz uygulama sizin için kapalı kalır"). `/settings/privacy`'de aynı. Kabul kapısı yalnızca arayüzde: kabul etmemiş kullanıcının API çağrıları (yükleme dahil) çalışıyor (`docs/kvkk/muhendislik-notlari.md` bunu arayüz kapısı olarak tarif ediyor).
**Beklenen**: üretimde gerçek sürüm ve bağlantı; bağlantı yokken kabul düğmesi sunulmamalı. Bilinen açık: kontrol listesi madde 9 (KVKK belgeleri, PR #68). Bu denetimde yalnızca ortam değerlerinin boş olduğu doğrulandı.

### 12. [küçük] Boş durumda hata görünümleri (DOĞRULANDI)

- `/smmm` (hesap sahibi, muhasebeci profili yok): "Veri yüklenemedi. Lütfen tekrar deneyin." ve "Son günler yüklenemedi." (üç 404).
- `/risk` (veri yok): "Şirket verisi mevcut. Analizi başlatmak için butona tıklayın." (yanlış: veri yok; `frontend/src/app/(dashboard)/risk/page.tsx:245` `|| orgId` koşulu).
- `/pilot`: sıradan sahibe "Davet Kodu Oluştur" düğmesi gösteriyor; altta 401/403'ler (platform operatörü yetkisi) görünmüyor ama düğme anlamsız.
- `/settings/alerts`: `GET /alerts/preferences` 404 (sayfa yine de açılıyor).
- Radar ve bülten yükleme hatasında ("Nakit radarı yüklenemedi.", "Seyir defteri yüklenemedi.") yeniden deneme düğmesi yok.

### 13. [küçük] Biçim ve dil karışıklığı (DOĞRULANDI)

`100.0% marj` ve `60.0% marj` (nokta ondalık; radar `21,8 ay` virgüllü); başlıkta `2026-11-25 – 2027-02-23`, ödeme takviminde `11-25 – 12-01`; `₺116.500` ile `₺116.500,00` yan yana; `Gelir (Revenue)`, `P&L`, `EBITDA`; `OBSERVE · ORIENT · DECIDE · ACT` şeridi; `What-If Senaryo Simülatörü … Monte Carlo`; `/billing`'de `₺990/mo`; çalışma alanı adresi `/deniz-tekstil-aş` (Türkçe karakterli kısa ad).

### 14. [küçük] Hesap ayarları (DOĞRULANDI, API)

- `PATCH /org/me {"name":"  "}` 200 ile boşluktan oluşan şirket adını kaydediyor.
- `POST /org/base-currency {"currency":"USD"}` TRY verisi olan şirkette tek çağrıyla onay alıyor, uyarı yok. Sonuç dürüst (radar "TRY kalemleri … USD'ye çevrilmedi, radarda yok") ama bülten "başlangıç bakiyeniz bilinmiyor; son banka ekstrenizi yükleyin" diyor (sebep para birimi, ekstre değil). TRY'ye dönüş çalışıyor. Arayüzdeki para birimi alanı denenmedi.

### 15. [küçük] Eylem reddinde yazılmamış gerekçe (KODDAN)

`frontend/src/components/ActionCenter.tsx:56` `rejectAction(id)` gerekçe sormaz; `frontend/src/lib/api/actions.ts:29` boşsa "CEO tarafından uygun bulunmadı" yazar. Günlükte kullanıcının söylemediği bir gerekçe ve yanlış rol kalır.

### 16. [küçük] Yükleme hatası paneli (DOĞRULANDI + KODDAN)

500 durumunda (arka uç yanıtı simüle) panel, sayfa "CSV, XLSX veya PDF" derken "Desteklenen formatlar: .csv, .txt, .tsv" listeliyor (`denetim-ekran/err-upload500.png`). Gerçek 500'ün Türkçe metni "İç sunucu hatası oluştu. Lütfen sistem yöneticisiyle iletişime geçiniz." (`backend/app/main.py:326`): müşterinin "sistem yöneticisi" yok. Karar/tahmin hatası değil ama panik yaratır.

## Test edilemeyenler ve nedenleri

- **Davetle kayıt ve pilot planı yolu** (`REGISTRATION_MODE=invite_only`, `/pilot/invites`): operatör e-postası gerekir; harness "open" modda. Pilot planı elle eklendi (bkz. nasıl denendi).
- **E-posta doğrulaması ve "zaten hesabınız var" e-postası**: harness'te kapalı. Gerçek SMTP, spam, teslim edilebilirlik, görsel (HTML) e-posta yok; yalnızca outbox metni görüldü.
- **Üretim derlemesi**: yalnızca `next dev`. Oturum için dev'de çok sayıda `/api/auth/session` çağrısı görüldü; üretimde aynı olup olmadığı bilinmiyor.
- **Gerçek arka uç çökmesi/zaman aşımı**: arka uç öldürülmedi (başkasının süreci olabilirdi, DB'yi silen başlatıcı betik riski); 500, takılma, 401 ve bağlantı kopması tarayıcı ağ katmanında simüle edildi. 15 sn üstü zaman aşımı ve ters vekil (502/504) yanıtları denenmedi.
- **Redis/işçi yolu**: analiz satır içi çalıştı; kuyruklu, kalıcı analiz ve yükleme sırasında yeniden başlatma denenmedi. Bu yüzden "analiz sürerken ne görünür" yalnızca 7-15 sn'lik satır içi çalışma için görüldü ("Dosya yüklendi — Gelir tablosuna yönlendiriliyorsunuz…").
- **Gerçek dünya dosyaları**: Logo/Paraşüt çıktıları, XLSX, PDF, e-Fatura XML, çoklu para birimli ve çok hesaplı ekstreler, Windows-1254 kodlu CSV. Yalnızca UTF-8 CSV denendi.
- **Muhasebeci (smmm) akışı**, SMMM onayı, bülten yayın tutma ve eşik kuralları, ödeme planı değişikliği: bu denetim şirket sahibi + izleyici/analist ile sınırlı kaldı (e2e bunları kapsıyor).
- **Eşzamanlılık**: iki kullanıcı aynı anda aynı bekleyen kaydı yanıtlarsa; çok kullanıcılı giriş yükü (bkz. bulgu 5, yalnızca koddan).
- **Sürüm tarihleri**: arka ucun saati 2026-11-25'e sabitli; Pazartesi/ay sonu mantığı bu yüzden denenmedi.
- **Arayüzden para birimi/şirket adı değişikliği**: yalnızca API.
- **Erişilebilirlik, klavye ve tarayıcı çeşitliliği**: yalnızca masaüstü ve 375 px Chrome.
