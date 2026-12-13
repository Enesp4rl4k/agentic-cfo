# Dayanıklılık denetimi (2026-12-13)

Soru: pilot yolculuğunda (kayıt → çalışma alanı → banka ekstresi / muhasebe dosyası yükleme → `/cfo` ve Komuta Merkezi'nde kasa, nakit pisti, tahmin → haftalık bülten → önerilen eylemleri onayla/reddet) bir şey ters gittiğinde ürün çöküyor mu, donuyor mu, veri kaybediyor mu, yanlış sayı mı gösteriyor?

**Yalnızca bulgu içerir; ürün kodu ve testler değiştirilmedi.** Taban: `origin/master`.

## Nasıl bakıldı

Ana yöntem kod okumaktı. Her bulguda "kodda görüldü" (satır numarasıyla okunan davranış) ile "çıkarım" (koddan beklenen ama çalıştırılmadı) ayrıldı. Tam test takımı ve Playwright akışı çalıştırılmadı (makine yoğun). Tek çalıştırma: iki küçük, geçici Python denemesi (SQLite, kendi klasörü; denetim sonunda silindi): boş dosyanın yükleme kapısından geçip geçmediği ve CSV doğrulayıcının boş/bozuk/Windows-1254 girdide ne dediği.

Önemli: bu kod tabanı daha önce çok sertleştirilmiş (bkz. `pilot-yolculugu-denetimi-2026-12-12.md`, `pilot-yeniden-denetim-2026-12-13.md`, `operational-readiness-2026-11.md`). Aşağıda "sağlam" denen yerler, bulgu uydurmamak için açıkça yazıldı. Bu belge o denetimlerde olmayan, hata durumuna odaklanan açıkları listeler.

Önem etiketleri: **ENGEL** (pilot-blocking), **PİLOT ÖNCESİ** (should fix before pilot), **SONRA** (later). Çaba: S (saatler), M (gün), L (hafta).

---

## 1. Yükleme ve iş hattı

### Sağlam olanlar (kanıtla)

- **Çok büyük dosya:** akış halinde diske yazılır, 64 KB'lık parçalar, sınır aşılırsa yarım dosya silinir (`backend/app/services/upload_service.py:115-191`); zip bombası, sayfa ve satır sınırı ayrıca kapıda reddedilir (`backend/app/services/ingest/upload_limits.py`, ZIP/PDF/CSV/XLSX kolları). Üretimde Caddy gövdeyi 12 MB'a kırpıyor (`deploy/Caddyfile:16`, `:68`), yani `/data-quality/validate-and-upload`'ın dosyayı bellekte okuması (`backend/app/api/data_quality.py:159`) üretimde sınırlı.
- **Yanlış kodlama:** Windows-1254 (Türkçe) CSV'de doğrulayıcı hata vermiyor, 95/100 "excellent" döndü (denemede görüldü). Bozuk baytlar da hata fırlatmıyor, 0/100 "critical" veriyor.
- **Aynı dosya iki kez:** satır kimliği içeriktir (şirket, gün, imzalı tutar, yön, normalize açıklama); ikinci yükleme deftere satır yazmaz, kota iade edilir (`backend/app/services/ledger.py:1-30`, `:203` `on_conflict_do_nothing`; `backend/app/services/usage_meter.py:191-250`). Önceki denetim ücretsiz planda 3 kez aynı ekstreyi ekranda doğrulamış.
- **İki yükleme aynı anda:** defter yazımı şirket satırını `SELECT … FOR UPDATE` ile kilitliyor (`ledger.py:141`), yani eşzamanlı ekleme sıraya girer. İş çifte teslimi atomik "claim" ile engelleniyor (`backend/app/services/job_state.py:45-85`).
- **İşçi ölürse:** claim bir kira (lease, 900 sn) taşıyor; süresi geçince 10 dakikada bir çalışan temizleyici işi `failed` yapıyor (`job_state.py`, `backend/app/services/job_reaper.py`, `backend/app/scheduler.py:1008-1010`). Hata durumunda yarım yazılmış satırlar geri alınıyor (`backend/app/worker.py:742-780`). Tekrar çalıştırmada eski çıktı silinip yenisi yazılıyor, yani birleşim olmuyor.

### Bulgular

**D1. Kuyruk (Redis) yükleme anında erişilemezse iş sonsuza dek "bekliyor" kalır, ekran sonsuza dek "işleniyor" der.** — PİLOT ÖNCESİ, S
- Bugün (kodda görüldü): iş diske ve veritabanına yazılıyor, sonra kuyruğa atma deneniyor. Atılamazsa istisna yutuluyor, `dispatch="failed"` dönüyor (`backend/app/api/upload.py:135-142`; UI'nin kullandığı yolda `backend/app/api/data_quality.py:278-300`). Satır içi (inline) yedek yalnızca SQLite'ta açık (`backend/app/config.py:537-538`), üretimde kapalı. Zaman aşımı kirası yalnızca başarılı kuyruğa atmadan sonra yazılıyor (`worker.py:1059-1068`, `enqueue_analysis` içinde `_stamp_enqueue_lease`'ten önce istisna çıkıyor) ve temizleyici kirası olmayan işe dokunmuyor (`job_reaper.py` başlık notu: "A job nobody enqueued … never touched").
- Kullanıcı ne görür: UI "işleniyor"u (`pending` durumu `isRunning` sayılıyor: `frontend/src/hooks/useCFO.ts:25-26`) iki saniyede bir yoklayarak sonsuza kadar "çalışıyor" gösterir (`frontend/src/app/(dashboard)/pnl/page.tsx:508-520`). Üstelik UI yükleme sonucunda `started:false` görünce `blocked_reason` ("Dosya yüklendi ancak analiz başlatılamadı…") cümlesini göstermiyor, "inceleme" paneline düşüyor (`frontend/src/app/(dashboard)/upload/page.tsx:418-437`; `blocked_reason` yalnızca zorla yükleme yolunda okunuyor, `:462`). Yükleme kotası da düşmüş kalıyor (`meter_upload` kuyruktan önce, `upload.py:122-123`).
- En küçük çözüm: `dispatch=="failed"` ise işi hemen `failed` işaretle (açık Türkçe neden) ya da yine de `mark_enqueue_lease` yaz, böylece temizleyici 60 dakikada alır; UI `blocked_reason`'ı göstersin.

**D2. Bir iş "işleniyor"da sonsuza dek kalabilir; ekranda süre sınırı ve "uzun sürdü" mesajı yok.** — PİLOT ÖNCESİ, S
- Bugün (kodda görüldü): işçi ölürse iş en geç 900 sn kira + 10 dk'lık temizleyici döngüsü = yaklaşık 25 dakika sonra `failed` oluyor (`config.py:434-441`). O süre boyunca `RunningState` yalnızca animasyonlu "devam ediyor" gösteriyor, geçen süre ya da "beklenenden uzun sürüyor" yok (`pnl/page.tsx:508-520`). Yoklama hiç durmuyor (`useCFO.ts:61-62`).
- Kullanıcı: 25 dakika boyunca donmuş ekran, sonra (bkz. D3) belirsiz bir hata.
- En küçük çözüm: işin `created_at`'ine göre 3-5 dakikadan sonra "Beklenenden uzun sürüyor; sayfayı kapatabilirsiniz, bitince bildireceğiz" notu; kira süresini 900 sn yerine ölçülen en uzun işin 2 katına indirmek.

**D3. Başarısız iş: ne olduğu söylenmiyor, yeniden deneme düğmesi yok; `/cfo`, `/cashflow`, `/forecast` başarısızlığı "veri yok, dosya yükleyin" gibi gösteriyor.** — PİLOT ÖNCESİ, S-M
- Bugün (kodda görüldü): `/pnl` `failed` durumunu ayırıp "Bu analiz tamamlanamadı" gösteriyor (`pnl/page.tsx:539-548, 590-591`). Ama pilotun asıl bakacağı `/cfo` yalnızca `!dashboard` görünce `CFOEmptyState` ("önce dosya yükleyin") diyor (`frontend/src/app/(dashboard)/cfo/page.tsx:639-645`); `/cashflow` (`:429`) ve `/forecast` (`:467`) aynı. Başarısız işte `/dashboard/{id}` 404 döndüğü için (`backend/app/api/dashboard.py:47-52`) bu hep böyle. Hiçbir ekran `error`/`error_message` alanını göstermiyor (frontend'de yok), ve "yeniden çalıştır" API'si (`POST /analyze/{job_id}`, `analysis.py:40-80`) var ama arayüzde hiçbir yerden çağrılmıyor (`useStartAnalysis` yalnızca tanımlı, kullanılmıyor).
- Kullanıcı: yükledi, "veri yok" gördü, yeniden yükledi (kota harcayarak; kira süresi dolan işler için kota iadesi de yok, `job_reaper.py`'de `return_upload` çağrısı yok). Gerçek neden hiç söylenmedi.
- En küçük çözüm: `useDashboard` zaten `job.status` biliyor; `/cfo`, `/cashflow`, `/forecast`'ta `failed` ve "işleniyor" dallarını `/pnl`'deki gibi ayır ve bir "Yeniden dene" düğmesi koy.

**D4. Boş dosya yükleme kapısından geçiyor.** — SONRA, S
- Bugün (denemede görüldü): `stream_to_disk` boş `xlsx`, `pdf`, `csv` için **kabul** etti, boyut 0 (magic-byte denetimi yalnızca ilk parçada çalışıyor, boş dosyada parça yok: `upload_service.py:152-159`). `.xlsx`/`.pdf` için doğrulayıcı CSV dışında çalışmadığından (`data_quality.py:195-198`) iş oluşuyor; çıkarım: işçide "okunamadı" ile `failed` olur ve kota iade edilir (`job_unreadable.py`, `worker.py:786-790`). Boş `.csv` ise 0/100 puanla "veri kalitesi çok düşük" mesajına düşüyor (`data_quality.py:231-237`) ve "yine de yükle" seçeneği sunuyor.
- Kullanıcı: "dosya boş" yerine kalite puanı mesajı ya da bir işin başarısız olması.
- En küçük çözüm: `stream_to_disk`'te `total_bytes == 0` ise `FileValidationError("Dosya boş.")`.

**D5. UI yüklemesi 30 saniyelik genel zaman aşımına bağlı.** — PİLOT ÖNCESİ, S
- Bugün (kodda görüldü): ortak axios istemcisi 30 sn (`frontend/src/lib/api/client.ts:10`); `validateAndUpload` bunu aşmıyor (`frontend/src/lib/api/data_quality.ts:72-92`), oysa başka bir yükleme çağrısı 120 sn kullanıyor (`frontend/src/lib/api/veri.ts:83`). 10 MB'lık dosya yavaş bir ofis bağlantısında (1 Mbps ≈ 80 sn) 30 sn'yi aşar.
- Kullanıcı: "Sunucu zamanında yanıt vermedi" (`client.ts:22`), oysa sunucu dosyayı alıp iş oluşturmuş olabilir; yeniden denerse ikinci bir iş doğar (defter yinelemeyi engeller, kota iadesi var, ama listede iki iş görünür). (Çıkarım: ağ yavaşlığı koşulu koddan, denenmedi.)
- En küçük çözüm: yükleme çağrısına `timeout: 120_000` ve ilerleme göstergesi.

**D6. Başarısız işin ham hata metni API'den çıkıyor; temizleyici mesajları İngilizce.** — SONRA, S
- Bugün (kodda görüldü): işçi `error=str(exc)` yazıyor (`worker.py:777`), `GET /analysis/{id}` bunu `"error"` olarak aynen döndürüyor (`analysis.py:278`). Temizleyicinin cümleleri İngilizce ("Analysis lease expired…", `job_reaper.py:59`, `:80`). Şu an arayüz alanı göstermiyor (D3), gösterilmeye başlandığında iç ayrıntı sızar.
- En küçük çözüm: kullanıcıya dönük ayrı bir Türkçe `user_message` alanı; ham metin yalnızca operatör ucunda.

---

## 2. Arka uç hata kipleri

### Sağlam olanlar

- **Yapay zekâ sağlayıcısı kapalı/yavaş/çöp:** tek çıkış kapısı `platform/model_gateway.py` her çağrıya zaman aşımı ve en fazla deneme sayısı koyuyor (`:12-13`, `complete(... timeout_s, max_attempts)`); anahtar yoksa ya da veri kapalıysa `LLMUnavailable` fırlıyor ve ana uygulama bunu 503 + Türkçe cümleye çeviriyor, "Sayısal analizler etkilenmez" diyor (`backend/app/main.py:295-317`). JSON dönmeyen yanıt `NOT_JSON` olarak ele alınıyor (`model_gateway.py:268-275`). (Her ajanın kendi yedeğini tek tek doğrulamadım.)
- **Dış HTTP:** kod tabanında zaman aşımsız `httpx.AsyncClient(` bulunmadı; çıkış ortak `core/outbound.py` ile bağlantı + toplam zaman aşımı ve gövde boyut sınırıyla yapılıyor (`:243-300`); TCMB çağrısı 10 sn (`backend/app/services/tcmb_macro.py` `_fetch_series`).
- **Veritabanı:** `pool_pre_ping`, `pool_recycle=1800`, ifade ve kilit zaman aşımı (`backend/app/database.py:58-94`). Başlangıçta şema geride ise üretimde süreç çıkıyor (`backend/app/core/schema_guard.py`), taşıma işi ayrı (`docker-compose.prod.yml:207-210`).
- **Bilinmeyen hata:** genel işleyici düz Türkçe mesaj, istek kimliği ve (varsa) destek adresi döndürüyor, ayrıntı sızdırmıyor (`main.py:329-352`).

### Bulgular

**B1. Veritabanı erişilemezse kullanıcı 503 yerine genel 500 görür; havuz dolarsa istek 30 sn bekler.** — SONRA, S
- Bugün: `OperationalError`/zaman aşımı için özel işleyici yok (`main.py`'de yalnızca `LLMUnavailable`, `PDFRenderError`, genel `Exception`). `create_async_engine` çağrısında `pool_timeout` verilmemiş (SQLAlchemy varsayılanı 30 sn; `database.py:80-94`) — çıkarım, denenmedi. Ön uç da 30 sn'de pes ediyor.
- Kullanıcı: "Beklenmeyen bir hata oluştu… Hata kodu: …" (okunaklı, ama "geçici, tekrar deneyin" demiyor, yeniden deneme önerilmiyor).
- Çözüm: `OperationalError` için 503 + `Retry-After` işleyicisi; `pool_timeout=5`.

**B2. Makro veri: dış kaynak yoksa 2024 Ocak değerleri gösterilir (rozetle).** — SONRA, S
- Bugün (kodda görüldü): `EVDS` anahtarı yoksa ya da erişilemezse `_STATIC_FALLBACK` (USD/TRY 32,5, politika faizi %45, `as_of: 2024-01-01`; `tcmb_macro.py:42-52`) dönüyor. Ön yüz bunu açıkça etiketliyor: stres testi kartı yalnızca "gerçek" kaynağı gösteriyor (`frontend/src/components/macro/MacroStressTestCard.tsx:31, :111`), `/analytics` sayfası rozet ve tarih basıyor (`analytics/page.tsx:107-115`). Yani "bayat sayı taze gibi" **değil**; ama `/analytics` yine 32,50 gibi 2024 sayısını sayı olarak gösteriyor ve `POST /macro/simulate` aynı yedekle çalışıyor (`backend/app/api/macro.py:63-66`).
- Çözüm: yedek kaynakta sayıları gösterme ("canlı veri yok").

**B3. Kota kontrolü ile sayma arası yarış.** — SONRA, S
- Bugün (kodda görüldü): sınır kontrolü (`check_upload_limit`) ve sayım (`meter_upload`) ayrı adımlar (`upload.py:83`, `:123`). Çıkarım: aynı anda iki yükleme sınırın bir altında ikisi de geçer (3 kotalı planda 4 dosya). Zararı küçük.

**B4. Hız sınırlayıcı süreç içi bellekte.** — SONRA, M
- Bugün (kodda görüldü): `backend/app/middleware/rate_limit.py:2` "in-memory (per-process)" ve üretimde 2 uvicorn işçisi (`backend/Dockerfile:75-76`): giriş sınırı (5/dk) fiilen ~10/dk, yeniden başlatmada sıfırlanıyor. Dosyanın kendi notu Redis'e geçmeyi öneriyor (`:28-29`).

---

## 3. Ön yüz

### Sağlam olanlar

- Hata sınırları: kök `app/error.tsx`, `app/(dashboard)/error.tsx` (sayfa türüne göre ipucu, ağ/yetki/sunucu ayrımı), `app/not-found.tsx`, `(dashboard)/not-found.tsx`.
- 401: istek öncesi oturum denetimi ve 401 işleyicisi kullanıcıyı `callbackUrl`'li giriş sayfasına yolluyor, "Oturumunuzun süresi doldu" mesajıyla (`client.ts:71-108`); önceki denetim bunu ekranda doğruladı.
- Ağ yok: axios hatası Türkçe "Sunucuya ulaşılamadı…" cümlesine çevriliyor (`client.ts:20-21`, `:61`).
- Yükleme sayfası: 25 hata dalı, kota/biçim mesajları (`upload/page.tsx`).
- Boş/yükleniyor durumları: `/cfo`, `/pnl`, `/cashflow`, `/forecast`, Komuta Merkezi iskelet ve boş durum gösteriyor.
- Çökme riski: pilot ekranlarının beslendiği `dashboard_json` her zaman `pnl`, `cashflow`, `forecast`, `cashflow.monthly_series` alanlarını varsayılanlarla üretiyor (`backend/app/agents/report_agent.py:57-59, 125-150`), bu yüzden `cashflow.monthly_series.map` (`cfo/page.tsx:241`) ve `.toFixed` kullanımları normal veride patlamaz. Patlarsa `(dashboard)/error.tsx` yakalar.

### Bulgular

**F1. `global-error.tsx` yok.** — SONRA, S
- Bugün (kodda görüldü): `frontend/src/app/` altında yalnızca `error.tsx` var; kök yerleşimin (`layout.tsx`/`providers.tsx`) kendi çökmesini `error.tsx` yakalamaz (Next.js bunun için `global-error.tsx` ister). Hiç `loading.tsx` de yok (sayfa geçişlerinde sayfa içi iskelet var, sorun değil).
- Kullanıcı: yerleşim hatasında boş beyaz sayfa. Olasılığı düşük.

**F2. Giriş yenileme tek ağ kopmasında oturumu kapatıyor.** — PİLOT ÖNCESİ, S
- Bugün (kodda görüldü): erişim jetonu 30 dakika; yenileme çağrısı başarısız olursa her durumda (`!res.ok`, ağ hatası, 5xx, arka uç yeniden başlıyor) `REFRESH_FAILED` işaretleniyor (`frontend/src/lib/authRefresh.ts:52, :58`) ve API istemcisi ilk istekte kullanıcıyı çıkış yaptırıp giriş sayfasına atıyor (`client.ts:84`).
- Kullanıcı: bir dağıtım ya da 3 saniyelik ağ kopması sırasında 30. dakikada çalışırken "Oturumunuzun süresi doldu" ve giriş ekranı; yarım yazılmış bir form kaybolur. (Çıkarım: tetik koşulu koddan, denenmedi.)
- Çözüm: yalnızca 400/401 yanıtında `REFRESH_FAILED`; ağ hatası ve 5xx'te jetonu değiştirmeden bırak (sonraki istek yeniden dener). Yenileme jetonu 7 gün ve dönmüyor, paralel yenileme güvenli.

**F3. Haftalık bülten ve karar düğmeleri: hata sessiz.** — PİLOT ÖNCESİ, S
- Bugün (kodda görüldü): `/nakit-radari`'ndaki bülten bölümü sorgu başarısız olursa hiçbir şey çizmiyor (`nakit-radari/page.tsx:44-69`, `if (!briefing) return null`; `isError` okunmuyor). "Yaptım / Ertele / Gerek yok" mutasyonunun `onError`'ı yok (`:50-59`): ağ ya da sunucu hatasında düğme yalnızca eski haline dönüyor, mesaj yok. Yerleşik alt bölümde yükleme/hata var, bülten bölümünde yok. Benzer şekilde karşılaştırma ("benchmark") kartı hata durumunu göstermiyor (`pnl/page.tsx:797-830`).
- Kullanıcı: bülten "yok" gibi görünür (ya da karar kaydedildi sanıp tekrar tıklar). Kararı kaydedilemediğini bilmez.
- Çözüm: `isError` için "Bülten yüklenemedi, yeniden dene" kartı ve mutasyona `onError` bildirimi.

**F4. Çevrimdışı algısı yok.** — SONRA, S
- Bugün: `navigator.onLine` yalnızca `system-status`/`usePlan`'da; genel bir "bağlantı yok" şeridi yok. Sorgu yeniden deneme sayısı 1 (`providers.tsx:46-47`). Tek tek hata mesajları var (yukarıda), sadece merkezi bir bildirim eksik.

---

## 4. Para doğruluğu

### Sağlam olanlar (kanıtla)

- **Tutarlar tamsayı kuruş** (`amount_cents`) ve para birimleri ayrı: bir satır başka para biriminin aylık toplamına eklenmiyor (`backend/app/services/company_runway.py:33-48`); para birimi/yönü bilinmeyen satır "bekleyen kayıt"ta tutuluyor, rakama girmiyor (`worker.py` kalıcılaştırma bölümü, `held_rows`).
- **Nakit pisti:** `compute_runway` bakiye bilinmiyorsa "hesaplanamadı" (`NO_BALANCE`), tahakkuk esaslıysa "nakit esaslı değil", son 3 ardışık **tam** aydan az varsa "yetersiz geçmiş" diyor (`backend/app/services/runway.py:390-470`). Ortalama net ≥ 0 ise `not_burning` (sıfıra bölme yok, sonsuz ay yok, `:453-463`); bakiye ≤ 0 ise 0,0 ay (`:466`). Eksik ekstre ayı "sessiz ay" sayılmıyor, "eksik" işaretleniyor (`company_runway.py:51-62`).
- **Zaman dilimi:** "bugün", ay ve çeyrek tek bir iş saatinden okunuyor (`backend/app/core/clock.py:97-109`, `business_today`, `business_month`).
- Veri olmayan ay: boş aylar seriye girmiyor, boşluk "veri yok" olarak anılıyor (`runway.py:442-446`).

### Bulgular

**P1. Bir ajan atlandığında ya da hesaplanamadığında panel "0" sayısı gösterebilir.** — PİLOT ÖNCESİ, M
- Bugün (kodda görüldü): `_build_dashboard_json` her alanı `.get(..., 0)` ile dolduruyor (`report_agent.py:57-59, :119-130, :145-150`). Önceki denetim bunun görünen sonucunu bildirmişti ("12 Aylık Tahmin: +₺0, Hesaplanmadı"; Y3). Tahminde `computed:false` işareti var ve sayfa bunu söylüyor (`report_agent.py:163-168`), ama gelir, brüt kâr, net nakit değişimi gibi alanlarda "hiç hesaplanmadı" ile "gerçekten 0" ayırt edilmiyor.
- Kullanıcı: yalnızca fatura dosyası yükleyen biri nakit akışı için "₺0" ve "net değişim 0" görür; gerçek sıfır gibi okunur. Ürün ilkesiyle ("eksik veri eksik gösterilir") çelişir.
- Çözüm: ajan çalışmadıysa alanı `None` yaz ve ön yüz "—" göstersin (ön yüz `fmt` bilmeli).

**P2. Gelecek tarihli satırlar.** — SONRA, S (çıkarım, doğrulanmadı)
- Bugün: CSV doğrulayıcı gelecek tarihi uyarıyor ve puandan 5 düşüyor (`backend/app/services/csv_validator.py:566-582`) ama reddetmiyor, ve `ingest` ya da `ledger` katmanında gelecek tarihi ayıran bir kod bulunamadı (grep'te yok). Hesap yalnızca "tam ay" kuralına dayanıyor; yıl yazım hatası olan tek bir satır (ör. 2062) kendi ayını kurabilir. Tam ay kapsamı ekstre kapsamından geldiği için (`coverage`), bu ay büyük olasılıkla "eksik" sayılır ve nakit pistini bozmaz. Test edilmedi.

---

## 5. Çok kiracılık ve oturum

### Sağlam olanlar

- Kimlikle okuyan tüm uç noktalar tarandı (`db.get(AnalysisJob|Report|Transaction|Anomaly|AgentJob|CanonicalTransaction, …)`, yaklaşık 36 kullanım). Hepsinde şirket denetimi var: `load_owned_job` / `owned_job` bağımlılığı (`backend/app/api/access.py:69`; `dashboard.py:44`, `reports.py:35-39`, `anomalies.py:242-246`, `corrections.py:58-60, :182-184`, `alerts.py` `Depends(owned_job)`, `chat.py`, `datasource.py`), `job.org_id != org_id` (`agent_jobs.py:444-447, :502-505, :556-559`), `ensure_tenant` (`ledger.py:341-344`, `ledger_aliases.py:75-78, :97-100`), `current_user_org_matches` (`runs.py`). Başkasının kaydı "yok" gibi 404 dönüyor (`anomalies.py:275-281`). Kod yorumları daha önce kapatılmış açıkları anlatıyor (`reports.py:36-38`, `anomalies.py:244-245`). Sahipsiz bulunan uç nokta çıkmadı.
- Oturum: erişim jetonu 30 dk, oturum 7 gün, yenileme tarayıcıda otomatik (`authRefresh.ts` başlık notu); eski 401 sorunu düzelmiş.

(Bulgu yok; tek eksik F2, yukarıda.)

---

## 6. İşletme

### Sağlam olanlar

- Yapılandırılmış günlük: varsayılan JSON (`main.py:32`), istek kimliği her yanıtta ve hata cümlesinde (`middleware/request_id.py`, `main.py:329-352`), Sentry başlatılıyor (`main.py:35-38`).
- Sessiz hata koruması: "bilinen bir hata durumu" ile "programlama hatası" ayrımı ve sayaç (`backend/app/core/degraded.py`; `/ready` operatöre `degraded_since_start` gösteriyor).
- Hazır olma: `/api/v1/ready` veritabanı, şema, üretimde Redis'i zorunlu; işçi/zamanlayıcı/outbox'ı uyarı sayıyor (`backend/app/api/ops.py:1-25`).
- Yedek: her gece 02:15 `pg_dump` + yüklemeler + MANIFEST, şifreli, uzak kopya, 14 gün saklama, aylık geri yükleme tatbikatı betiği (`docs/ops/runbook.md:56-80`).
- Yeniden başlatma: kuyruk dayanıklı (`redis --appendonly yes`, `docker-compose.prod.yml:176-190`), Postgres temiz kapanma süresi, işçi iş süresi 600 sn ve claim'li iş tekrar teslimi güvenli (`worker.py:1213-1255`). Haftalık bülten şirket başına ayrı çalışıyor, bir şirketin hatası ötekini durdurmuyor (`scheduler.py:262-300`).

### Bulgular

**O1. Konteyner sağlık denetimi `/health` (yalnızca "süreç yaşıyor"); `/ready` hiçbir yerde kullanılmıyor.** — SONRA, S
- Bugün (kodda görüldü): `docker-compose.prod.yml:246-247` ve `helm/agentic-cfo/templates/backend.yaml:37-52` `/health`'e bakıyor (`main.py:356-358`, sabit `{"status":"ok"}`). Veritabanı düşse de konteyner "healthy". Tek arka uç olduğundan yönlendirme kazancı küçük; asıl kayıp, izleyicinin veritabanı kesintisini fark etmemesi. `/ready` var (`ops.py`) ama zamanlanmış bir dış izleyici belgelenmemiş (bkz. bakılamayanlar).

**O2. Yükleme ve iş dosyaları diskte; taşıma/yedek kapsamı sunucuya bağlı.** — bilgi
- Yedek `uploads/`'ı da alıyor (runbook); ama Kubernetes tarafı `PersistentVolumeClaim` kullanıyor ve orada yedek betiği yok (`helm/.../backend.yaml:30-60`). Pilot Compose ile mi çıkıyor, bilmiyorum; bakılamayanlara eklendi.

---

## Sıralı ilk 10 düzeltme

| # | Düzeltme | Bulgu | Önem | Çaba |
|---|----------|-------|------|------|
| 1 | Kuyruğa atılamazsa işi hemen "başarısız (açık Türkçe neden)" yap ve yükleme ekranında `blocked_reason`'ı göster | D1 | PİLOT ÖNCESİ | S |
| 2 | `/cfo`, `/cashflow`, `/forecast`'ta "başarısız" ve "işleniyor" dallarını ayır; "Yeniden dene" düğmesi ekle (API hazır) | D3 | PİLOT ÖNCESİ | S-M |
| 3 | "İşleniyor" ekranına süre sınırı ve "beklenenden uzun sürüyor" notu; kira süresini kısalt | D2 | PİLOT ÖNCESİ | S |
| 4 | Giriş yenileme: yalnızca 400/401'de çıkış yaptır; ağ hatası ve 5xx'te beklet | F2 | PİLOT ÖNCESİ | S |
| 5 | Yükleme çağrısına 120 sn zaman aşımı ve ilerleme göstergesi | D5 | PİLOT ÖNCESİ | S |
| 6 | Bülten bölümü ve karar düğmeleri için hata durumu / `onError` | F3 | PİLOT ÖNCESİ | S |
| 7 | Hesaplanmayan alanı "0" yerine "—" göster (`None`) | P1 | PİLOT ÖNCESİ | M |
| 8 | Boş dosyayı kapıda "Dosya boş" diye reddet | D4 | SONRA | S |
| 9 | Kullanıcıya dönük Türkçe hata cümlesi; ham `str(exc)` ve İngilizce temizleyici mesajı API'den çıkmasın | D6 | SONRA | S |
| 10 | Veritabanı kesintisi için 503 + `Retry-After`, `pool_timeout=5`; `global-error.tsx` ekle | B1, F1 | SONRA | S |

Sıradakiler (sonra): makro yedek sayılarını gizle (B2), kota yarışı (B3), hız sınırlayıcıyı Redis'e taşı (B4), `/ready`'yi dış izleyiciye bağla (O1), gelecek tarihli satırı kapıda uyar (P2).

## Bakılamayanlar

- **Canlı davranış:** hiçbir şey ayağa kaldırılıp denenmedi; D1, D2, D5, F2, B1, P2 kodda görülen ama çalıştırılmamış çıkarımlardır. Yalnızca "boş dosya kabul edilir" ve CSV doğrulayıcı davranışı çalıştırılarak görüldü.
- **Gerçek işçi ölümü / Redis kesintisi:** yerel ortamda kuyruk ve işçi yok (önceki denetimde de öyle); kira ve temizleyici akışı koddan okundu, süre çizelgesi (≈25 dk) hesaplanmış değer.
- **Büyük dosya yükü altında diğer ekranlar:** önceki denetimde satır içi çalışmada süreç 90 sn yanıt vermemişti; işçili kurulumda ayrıca denenmedi.
- **Her yapay zekâ ajanının kendi yedeği** ve çıktıdaki "çöp" yanıt davranışı tek tek doğrulanmadı; yalnızca ortak geçit okundu.
- **Üretim sunucusu:** gerçek yedeğin çalışıp çalışmadığı (`last-success`), dış izleme/uyarı, Caddy'nin gerçek ayarı, Kubernetes ingress gövde sınırı (`helm`/`k8s` dizinlerinde gövde sınırı bulunamadı), disk doluluğu.
- **Ödeme sağlayıcısı, e-posta teslimi** ve e-posta içindeki bağlantıların hata durumları bu denetimin dışında.
- **Her pano sayfasının her alanı:** `.toFixed`/`.map` taraması örnekleme ile yapıldı (`/cfo`, `/pnl`, `/cashflow`, `/forecast`, Komuta Merkezi, `/upload`); ~60 sayfanın tamamı tek tek açılmadı.
