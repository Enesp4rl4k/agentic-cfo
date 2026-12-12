# Operasyonel hazırlık denetimi (güncel: 2026-12-12)

Kapsam: `origin/master` (PR #209 dahil) üzerindeki uygulama; hedef, tek bir VPS üzerinde, ters vekilin
(Caddy) arkasında çalışacak üç pilot şirket. Yöntem: kod, yapılandırma, compose dosyaları, CI iş akışları ve
testler okundu. Hiçbir sunucuya erişilmedi; bu belge için yığın çalıştırılmadı. CI'ın kanıtladığı şeyler
"CI" diye belirtilir. Çalışan bir sunucu gerektiren şey "Doğrulanamadı" yazılır, tahmin edilmez.

Bu belge ilk pilot müşterinin başlayıp başlayamayacağına karar vermek için kullanılır.
Her satırın üç durumundan biri vardır:

- **Hazır**: kanıtı yanında (dosya yolu veya test adı).
- **Açık**: eksik olan şey ve kimin karar verdiği yazılır: **biz** (geliştirme) veya **sahip** (iş sahibi).
- **Doğrulanamadı**: neden doğrulanamadığı yazılır.

<!-- summary -->
## Özet (10 satır)

1. Hazır: kayıt yalnızca davetle (PR #139), üretim açılış denetimi (preflight), geri yükleme tatbikatı (PR #197) ve yedek betiği CI'da kanıtlı; yükleme yapısal sınırları (PR #209) ve giriş kilidi (PR #208) kodda ve testte kanıtlı (virüs taraması hâlâ yok, 8.6).
2. Hazır: pilot daveti ile açılan şirket gerçek `pilot` planı alır; yükleme sınırı `PILOT_UPLOADS_PER_MONTH` (varsayılan 100) (PR #198).
3. Hazır: eski `/ceo` ekranı eski panolar bayrağının arkasında gizli; yükleme ekranı metinleri sadeleştirildi (PR #199).
4. Dikkat: PR #198'den önce davet edilen şirketlerin plan satırı yoktur; ücretsiz sınırda kalırlar. Gerekirse elle plan verilmeli.
5. Engel (sahip): üretim sunucusu ve alan adı yok. Sunucu olmadan yedek, uyarı ve posta doğrulanamaz.
6. Engel (sahip): yedek hedefi seçilmedi; sunucuda üç gece yedek ve gerçek anahtarla tatbikat yapılmadı.
7. Engel (sahip): uyarı kanalı seçilmedi; bilerek gönderilmiş bir deneme uyarısı alınmadı.
8. Hazır: `/ready` içindeki `scheduler: degraded` düzeltildi (PR #200); outbox geçişi başlangıçtan 30 sn sonra da çalışır. Yeniden denemeler artık geri çekilmeli (7.2).
9. Açık: KVKK belgeleri (PR #68) birleşmedi; yükleme analizi dakikalar sürüyor.
10. Sahibin kararı: sunucu ve alan adı (D8), posta (D2), yedek hedefi (D3), uyarı kanalı (D4), LLM sağlayıcısı (D6), silme saklama süresi (D7), KVKK belgeleri.
<!-- /summary -->

Bağlantılar: [configuration.md](configuration.md) (tüm değişkenler) · [pilot-acceptance-checklist.md](pilot-acceptance-checklist.md) ·
[runbooks/](runbooks/) · [mail.md](mail.md) · [staging.md](staging.md) · [first-deploy-checklist.md](first-deploy-checklist.md) ·
[auth-abuse-and-outbound.md](auth-abuse-and-outbound.md).

## 1. Yapılandırma

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 1.1 | Hazır | Tüm ayarlar `docs/ops/configuration.md` içinde tek tabloda; `.env.example` ile kod iki yönde eşleşiyor. | `tests/test_configuration_docs.py` |
| 1.2 | Hazır | Üretimde güvensiz sırlar reddedilir (şablon değeri, yer tutucu, 32 karakter alt sınırı, `changeme` veritabanı şifresi). | `backend/app/core/preflight.py` `_secret_findings`; `tests/test_preflight.py` |
| 1.3 | Hazır | Postgres kullanılıyorsa `APP_ENV` zorunlu; verilmezse açılış durur. Üretim compose dosyası varsayılan olarak `APP_ENV=production` verir. | `core/preflight.py` `_env_findings`; `docker-compose.prod.yml` (`APP_ENV: ${APP_ENV:-production}`) |
| 1.4 | Hazır | Doğrulama gerekli ama posta göndericisi yoksa: hata günlüğü ve açılış uyarısı; üretimde preflight bunu FATAL sayar (bkz. 7.4). | `core/preflight.py` `_mail_findings` |
| 1.5 | Hazır | `TRUSTED_PROXY_*` ayarsızsa açılışta uyarı verilir. | `core/preflight.py` (`_degraded_findings`), `core/client_ip.py` |
| 1.6 | Hazır | `SUPPORT_CONTACT`, `PLATFORM_OPERATOR_EMAILS`, LLM anahtarı, SMTP, Sentry, alan şifreleme anahtarı eksikse sonucu yazan uyarı çıkar. | `core/preflight.py` `_degraded_findings` |
| 1.7 | Hazır | Joker (`*`) CORS ve kimlik bilgisi birlikteyse FATAL; üretimde demo modu ve localhost bağlantıları FATAL. | `core/preflight.py` `_exposure_findings`; `tests/test_preflight.py` |
| 1.8 | Doğrulanamadı | Hata ayıklama bayrağının olmadığı yalnızca arama ile görüldü; `LOG_LEVEL=DEBUG` uyarısı için ayrı kanıt aranmadı. | - |
| 1.9 | Hazır | `ALLOWED_HOSTS` (virgülle ayrılmış) ile Starlette `TrustedHostMiddleware`; listede olmayan `Host` 400 alır. Boşsa (geliştirme, test) ara katman kapalı. `APP_ENV=production\|staging` iken boş olması preflight FATAL `allowed_hosts_missing`. Üretim compose: `API_DOMAIN,localhost,127.0.0.1,backend` (Caddy herkese açık adı aynen iletir; API sağlık kontrolü `localhost` kullanır). Kubernetes ve Helm yoklamaları `Host: localhost` gönderir. | `backend/app/main.py`, `core/preflight.py` (`_host_findings`), `docker-compose.prod.yml`, `k8s/20-backend.yaml`; `tests/test_allowed_hosts_and_db_timeouts.py` (`test_the_middleware_answers_listed_hosts_and_refuses_others`, `test_production_without_allowed_hosts_is_fatal_and_development_only_warns`, `test_the_production_stack_allows_the_public_api_host_and_the_health_check_hosts`) |
| 1.10 | Hazır | `SENTRY_DSN` ortam değişkeninden okunur. DSN verilmezse hata izleme kapalıdır. DSN kararı: bkz. D5. | `backend/app/services/sentry_monitoring.py`; `tests/test_log_redaction_and_headers.py` |
| 1.11 | Hazır | Kayıt kapalı: `REGISTRATION_MODE` (`open` / `invite_only` varsayılan / `closed`). Davet olmadan hiçbir şey oluşmaz (403). Tek yol: operatör davet gönderir. | `services/registration.py`, `services/pilot_invites.py`; `tests/test_pilot_onboarding.py` (`test_register_without_an_invite_creates_nothing`) |
| 1.12 | Açık | Bağlayıcı sırları `FIELD_ENCRYPTION_KEY` ile şifrelenir; boşsa `BACKEND_SECRET_KEY`'den türetilir. JWT sırrı değişirse saklı bağlayıcı sırları kaybolur. İlk bağlayıcıdan önce anahtar verilmeli. Karar: sahip. | `backend/app/connectors/crypto.py` |
| 1.13 | Doğrulanamadı | NextAuth çerez bayrakları (`Secure`, `HttpOnly`, `SameSite`) tarayıcıda görülmedi. Arka uç çerez koymaz. | Çalışan bir sunucu gerekir |
| 1.14 | Hazır | **Pilot planı (PR #198).** Pilot davetiyle açılan şirkete gerçek bir `plan='pilot'` satırı yazılır; aylık yükleme sınırı `PILOT_UPLOADS_PER_MONTH` (varsayılan 100). **Dikkat: #198'den önce davet edilen şirketlerin plan satırı yoktur, ücretsiz sınırda kalırlar.** | `services/usage_meter.py` (`grant_pilot_plan`), `services/pilot_invites.py`, `config.py` (`pilot_uploads_per_month`); `tests/test_pilot_onboarding.py::test_a_pilot_invited_company_gets_a_recorded_pilot_plan_and_is_not_held_to_the_free_limit` |
| 1.15 | Açık | #198 öncesi davet edilmiş şirket varsa onlara `pilot` planı vermek gerekir. Böyle bir şirketin olup olmadığı koddan görülemez. Karar: sahip (hangi şirket davetliydi). | Veritabanına bakılmadı |
| 1.16 | Hazır | **Eski panolar (PR #199).** `/ceo`, `/cto` ve diğer eski ekranlar `NEXT_PUBLIC_LEGACY_DASHBOARDS` bayrağı kapalıyken "bulunamadı" sayfası verir. `/ceo` listeye eklendi. Üretim compose dosyasında bayrak varsayılan `false`. | `frontend/src/lib/legacy-dashboards.ts`, `frontend/src/app/(dashboard)/ceo/layout.tsx`, `frontend/src/__tests__/legacy-dashboards.test.tsx`; `docker-compose.prod.yml` |

## 2. Açılış güvenliği

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 2.1 | Hazır | Üretim preflight'ı hem API'de hem ARQ worker'da çalışır; FATAL bulgu süreci kapatır. CI üretim yığınında, bir zorunlu ayar silinince preflight'ın başarısız olduğunu da sınar. | `core/preflight.py` `enforce_or_exit`; `backend/app/main.py:53`; `tests/test_preflight.py`; `scripts/stack-ci.sh` (`preflight`) |
| 2.2 | Hazır | Şema, kodun tek head'i ile karşılaştırılır (`python -m app.core.preflight --db`, `/api/v1/ready`). Postgres'te yedekten dönüş ve bir adım geri/ileri CI'da kanıtlı. | `.github/workflows/ci.yml` işi `migrations-postgres`; `scripts/restore-roundtrip.sh` |
| 2.3 | Hazır | API, üretim benzeri ortamda (Postgres veya `APP_ENV` production/staging) şema kodun head'inin gerisindeyse açılmayı reddeder (çıkış 1, "database schema is behind … alembic upgrade head"); geliştirmede yalnızca uyarır. Veritabanına hiç ulaşılamazsa şema eski sayılmaz (`/ready` söyler). `alembic upgrade head` `app.main`'i içe aktarmadığı için engellenmez; sıra compose'ta `migrate` → `backend`. `restore-roundtrip.sh` bir adım geri adımı artık "API açılmayı reddeder" diye sınar. | `backend/app/core/schema_guard.py`; `backend/app/main.py` (lifespan); `tests/test_scheduler_lock_and_schema_guard.py`; `scripts/restore-roundtrip.sh` |
| 2.4 | Hazır | `/docs`, `/redoc`, `/openapi.json` üretimde (Postgres) ve demo modunda kapalı. | `backend/app/core/docs_exposure.py`, `backend/app/main.py` |

## 3. Veritabanı

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 3.1 | Hazır | Tek migration head'i (`081_login_attempts`). CI zinciri sıfırdan uygular, modeli karşılaştırır, tabana indirir, tekrar çıkar. | `tests/test_preflight.py::test_the_real_migrations_have_one_head`; `ci.yml` işi "Migrations on Postgres" |
| 3.2 | Hazır | 81 migration dosyasının hiçbirinin `upgrade()` içinde `drop_column` veya `drop_table` yok (betikle tarandı). Her birinde `downgrade()` var; CI tam geri dönüşü dener. | `backend/alembic/versions`; `ci.yml` |
| 3.3 | Hazır | "Kim, ne zaman, hangi yedekle `alembic upgrade` çalıştırır" Türkçe işletme kitabında: yedek, sonra `migrate` tek seferlik işi. Kubernetes'te yedek adımı yok; pilot sunucusu o değil. | `docs/ops/runbook.md` §1; `docker-compose.prod.yml` (`migrate`); `k8s/05-migration-job.yaml` |
| 3.4 | Hazır | API bağlantılarında Postgres `statement_timeout` (varsayılan 30 sn) ve `lock_timeout` (5 sn); `DB_STATEMENT_TIMEOUT_MS` / `DB_LOCK_TIMEOUT_MS`, 0 = kapalı. ARQ işçileri (analiz, bakım) ve içlerindeki cron'lar ayrı çifti kullanır (`WORKER_DB_*`), varsayılan kapalı: uzun meşru sorguları (yedekleme doldurma, saklama, analiz) öldürmemek için, kısa olduklarına dair kanıt yok. Alembic, `pg_dump`/geri yükleme ve LangGraph kayıtçısı kendi bağlantılarını kullanır, etkilenmez. SQLite etkilenmez. Havuz boyutu ayrı konu (§ yapılandırma). | `backend/app/database.py` (`postgres_server_settings`, `set_process_role`), `worker.py` (`_start_crons`, `_start_maintenance`); `tests/test_allowed_hosts_and_db_timeouts.py` (`test_api_connections_get_the_default_limits`, `test_workers_are_exempt_by_default_and_configurable`, `test_postgres_engine_carries_the_server_settings_and_sqlite_does_not`) |
| 3.5 | Doğrulanamadı | Pilot akışı için indeksler: pilot hacminde sorgu planı kanıtı yok; yük testi (`scripts/load-baseline.sh`) yalnızca `/system/ops` çağırır. | `ci.yml` `load-baseline` |
| 3.6 | Doğrulanamadı | Worker'da uzun işlem ve kilitler profillenmedi. | Pilot hacminde `pg_stat_activity` ile çalıştırma gerekir |

## 4. Yedekleme ve geri yükleme

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 4.1 | Hazır | `scripts/backup.sh` var: pg_dump, yüklemeler, age şifreleme, rclone ile uzak kopya, başarı işareti. CI üretim yığınında çalıştırır ve şifreli arşivin uzak hedefte olduğunu doğrular. | `scripts/backup.sh`; `scripts/stack-ci.sh` (`phase_backup`); `.github/workflows/stack.yml` |
| 4.2 | Hazır | **Geri yükleme tatbikatı (PR #197).** `scripts/restore-drill.sh` yedeği şifre çözüp boş Postgres'e yükler, migration revizyonunu, satır sayılarını ve yüklenen dosyaları denetler; `RESULT: OK` ile biter. CI "Production stack" işinde `restore` aşamasında şirket, kullanıcı ve yükleme geri gelmezse başarısız olur. #197, tatbikatın Postgres'i TCP üzerinden beklemesini düzeltti. | `scripts/restore-drill.sh`; `scripts/stack-ci.sh` (`phase_restore`); `.github/workflows/stack.yml` |
| 4.3 | Hazır | Çıkış ve dönüş mekaniği (dump, geri yükleme, migrate, sağlık) her PR'da CI'da koşar. | `ci.yml` adımı "Backup and restore roundtrip"; `scripts/restore-roundtrip.sh` |
| 4.4 | Açık | **Yedek hedefi yok** (S3 uyumlu depolama, VPS sağlayıcısından ayrı). Gerçek hedefle `backup.sh` hiç çalışmadı. Karar: sahip (D3). | `docs/ops/staging.md` §4 |
| 4.5 | Açık | Gerçek anahtarla tatbikat yapılmadı. age özel anahtarı sahipte; CI'da atılabilir anahtar kullanıldı. Sunucuda gerçek veriden önce `restore-drill.sh` çalıştırılmalı. Karar: sahip. | `docs/ops/staging.md` §4 adım 11 |
| 4.6 | Hazır (belge) | **Yedek bildirimi (PR #207).** `docs/ops/staging.md` §4 adım 10 gece yedeği cron satırı artık `backup.sh` sonrası `report-backup.sh ok` (başarısızsa `failed` ve çıkış kodu) çağırır; `OPS_REPORT_TOKEN` ve `API_URL` crontab'ın en üstünde tanımlanır (cron `.env` okumaz), token yoksa betik `OPS_REPORT_TOKEN is not set` ile çıkar. **Yalnızca belge:** satır gerçek bir sunucuda çalıştırılmadı, `OPS_REPORT_TOKEN` verilmedi. Karar: sahip (token, D4). | `docs/ops/staging.md` §4 adım 10; `scripts/report-backup.sh`; `docs/ops/configuration.md` (`OPS_REPORT_TOKEN`) |
| 4.7 | Hazır (kısmen: gerçek sunucuda çalıştırılmadı) | Kodda `/app/data` altına yazılan tek şey boardroom hafızasıdır: `BoardroomMemoryService` `data/boardroom_memory/debates.json` dosyasına (WORKDIR `/app`) atomik JSON yazar; münazara kayıtları ve eylem kararları (`get_boardroom_memory().get_action_by_id`, `/api/v1/actions`) yalnız orada durur, Postgres'te karşılığı yok. Yani kaybı önemlidir: bu bir "yeniden üretilebilir" önbellek değildir (önceki not yanlıştı). LangGraph checkpoint'i bellekte (`checkpoint_sqlite_path` yalnız sqlite seçilirse kullanılır, prod'da değil; staging.md §5) ve `/app/data`'ya yazmaz. **Düzeltme:** `docker-compose.prod.yml` `boardroom_data:/app/data` adlı hacmini bağlar (`uploads_data` ile aynı ortak `x-backend` bloğu); `scripts/backup.sh` `data.tar.gz` + `data_file_count.txt` yazar, MANIFEST sha256'sına girer; `scripts/restore-drill.sh` dosya sayısını doğrular (eski arşivde `data.tar.gz` yoksa UYARI, hata değil); `scripts/stack-ci.sh` hacme bir dosya yazıp tatbikatta `data (boardroom memory): 1 files` arar; runbook §5 geri yükleme komutu eklendi. **Kanıtlanmayan:** hiçbiri gerçek sunucuda veya yerelde çalıştırılmadı (Docker yok); CI `stack` işi (`stack-ci.sh`) yedek+tatbikat adımlarını koşacak, yeni hacmin appuser'a yazılabilir olması ilk CI koşusunda görülecek. Not: `debates.json` birden çok konteynerde aynı hacimde paylaşılır ama her süreç belleğine yükler (çok yazıcılı tutarlılık bu satırın konusu değil). | `backend/app/services/negotiation/boardroom_memory.py:4-22,65-100`; `docker-compose.prod.yml`; `scripts/backup.sh`; `scripts/restore-drill.sh`; `scripts/stack-ci.sh`; `docs/ops/runbook.md` |

## 5. Sağlık, hazır olma, gözlem

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 5.1 | Hazır | Canlılık `/health`; hazır olma `/api/v1/ready`: zorunlu kontroller 503, danışma niteliğindekiler `degraded` ile 200. Anonim çağıran yalnızca durumları görür; revizyon, outbox sayıları ve son yedek raporu operatör içindir. | `backend/app/api/ops.py`; `tests/test_operator_ops.py` |
| 5.2 | Hazır | Worker sağlık anahtarı 30 sn'de bir yenilenir; compose'ta worker sağlık kontrolü var. | `backend/app/worker.py` (`health_check_interval = 30`); `docker-compose.prod.yml` |
| 5.3 | Hazır | **`/ready` içinde `scheduler: degraded`.** Production stack koşusunda zamanlayıcı kontrolü `degraded` görüldü; neden ayrıca inceleniyor. CI `ready` veya `degraded` kabul ettiği için bunu yakalamıyor. Zamanlayıcıya doğrudan sorulamaz; outbox geçişi nabzından çıkarılır. Pilot için `ready` olmalı. **Düzeltildi (PR #200):** outbox geçişi başlangıçtan 30 sn sonra da bir kez çalışır, nabız beş dakika beklemeden oluşur. | `scripts/stack-ci.sh` (satır 177: `ready` veya `degraded` kabul); `backend/app/api/ops.py`, `core/heartbeat.py`; `backend/app/scheduler.py` (`outbox_delivery`, `first_run=now+30s`) |
| 5.4 | Hazır | Günlüklerde e-posta, IBAN, bearer jeton ve `anahtar=değer` sırları maskelenir. | `backend/app/core/log_redaction.py`; `tests/test_log_redaction_and_headers.py` |
| 5.5 | Hazır | İstek kimliği: her yanıt ve günlük `X-Request-ID` taşır. | `backend/app/middleware/request_id.py`, `main.py` |
| 5.6 | Açık | Metrik uç noktası yok (Prometheus istemcisi `requirements`'ta yok). Pilotta zorunlu değil; karar: biz. | `backend/requirements*.txt` |
| 5.7 | Açık, **engel** | **Uyarı kanalı.** Uygulama tarafı hazır: `operator_alert` outbox satırı operatörlere gider (zamanlanmış iş hatası, tekrarlayan teslim hatası, kaçan bülten, başarısız veya bayat yedek raporu). Ama kimse bilerek gönderilmiş bir deneme uyarısını almadı ve dış izleme (`/api/v1/ready`) kurulmadı. "Hazır olma uzun süre bozuk" uyarısını uygulama kendisi veremez; dış izleme gerekir. Karar: sahip (D4). | `backend/app/services/operator_alerts.py`, `services/ops_watch.py`; `tests/test_operator_ops.py` |
| 5.8 | Hazır | **Giriş koruması (PR #208).** Her başarısız girişte `login_attempts` satırı yazılır (adresin SHA-256'sı, IP, zaman; parola ve adres saklanmaz). Aynı adreste son başarılı girişten beri 15 dakika içinde 10 başarısızlık hesabı 15 dakika kilitler (kilit sırasında yanıt yanlış parolayla aynı genel 401 + `Retry-After`; reddedilen denemeler sayılmaz, kilit uzamaz, doğru parola sayacı sıfırlar). Kilit başladığında hesap sahibine tek e-posta gider; sistem genelinde 15 dakikada 50 başarısızlık her operatöre pencere başına en çok bir `operator_alert` yollar. IP başına kilit yok, onun freni dakikada 5 giriş sınırıdır. Bilinen ödünleşim (modül belgesinde yazılı): bir yabancı dakikada yaklaşık bir istekle bir hesabın girişini kapalı tutabilir; kabul edildi, parola sıfırlama çalışmaya devam eder. Ayarlar: `LOGIN_GUARD_ENABLED`, `LOGIN_LOCK_THRESHOLD`, `LOGIN_FAILURE_WINDOW_MINUTES`, `LOGIN_LOCK_MINUTES`, `LOGIN_FAILURE_ALERT_THRESHOLD`. **Postgres'te CI dışında çalıştırılmadı.** | `backend/app/services/login_guard.py`; `backend/app/config_limits.py`; `backend/alembic/versions/081_login_attempts.py`; `backend/app/api/auth.py`; `backend/tests/test_login_guard.py` |

## 6. Arka plan işleri

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 6.1 | Hazır | Her cron `_exclusive` (Redis kilidi) içinde; şirket işleri defter ile tekrar-güvenli. Zamanlayıcı yalnızca `worker` konteynerinde; CI bunu doğrular (arka uç "Scheduler not started" der, bakım worker'ı başlatmaz). | `backend/app/scheduler.py`; `models/job_run.py`; `scripts/stack-ci.sh` (satır 291-293) |
| 6.2 | Hazır | Redis ayarlı ama ulaşılamazken `_exclusive` kapalı geçer: iş o tur atlanır, uyarı yazılır, `degraded` sayacına `scheduler.lock_unavailable.<iş>` düşer. Yalnızca veritabanının zaten tekrarı zararsız kıldığı beş iş kilitsiz çalışır: `weekly_summary`, `morning_brief`, `nightly_intelligence_run`, `hourly_proactive_kri_scan` (defterin benzersiz anahtarı) ve `outbox_delivery` (`skip locked` + benzersiz anahtar). Redis bilerek kapalıysa (geliştirme, test, `DISABLE_REDIS`) iş yerelde çalışır. | `backend/app/scheduler.py` (`_SAFE_WITHOUT_LOCK`, `_exclusive`); `tests/test_scheduler_lock_and_schema_guard.py`; `tests/test_schedule_catchup.py` |
| 6.3 | Hazır | Kaçan zamanlanmış işler bir kez telafi edilir: defter (`scheduled_job_runs`), açılıştan sonra ve her 10 dakikada telafi işi; her iş için `misfire_grace_time`, `max_instances=1`. | `services/schedule_runner.py`, `services/job_runs.py`; `tests/test_schedule_catchup.py` |
| 6.4 | Hazır | Yeniden deneme: analiz işleri `max_tries = 2`, `job_timeout = 600` sn; outbox 5 deneme sonra `failed` + neden; takılan işleri kiralama temizleyicisi bitirir. | `backend/app/worker.py`; `services/outbox.py`; `services/job_reaper.py` |
| 6.5 | Hazır | Düzgün kapanma: worker `job_completion_wait` bekler, compose `stop_grace_period` bunun üstünde. | `backend/app/worker.py` (`job_completion_wait`); `docker-compose.prod.yml` |
| 6.6 | Hazır | Şirket sahibi/yöneticisi gönderilemeyen e-postaları görür ve tek tek yeniden gönderir: `GET /notifications/failed-emails` (başarısız + yeniden denenmeyi bekleyen satırlar, neden Türkçe, gövde ve ham hata yok) ve `POST /notifications/failed-emails/{id}/retry` (yalnızca `failed` satır, tek koşullu UPDATE ile `pending`, deneme sayacı 0; tekrar çağrı değişiklik yapmaz; denetim kaydı `outbox.email_retry`; gönderimi teslimat turu yapar, bu uç göndermez). Başka şirketin satırı 404. Ekran: Ayarlar > Uyarılar ve çalışma alanı sayfasındaki "Gönderilemeyen e-postalar" kartı. Kapsam dışı: takılı iş görünümü (analiz işleri) ve Slack/webhook satırlarının yeniden denemesi; tarayıcıda elle görülmedi. | `backend/app/api/notifications.py`; `services/failed_email.py`; `tests/test_failed_email_api.py`; `frontend/src/components/org/FailedEmailsCard.tsx`; `__tests__/failed-emails-card.test.tsx` |
| 6.7 | Doğrulanamadı | İki zamanlayıcı örneği gerçek Redis ve Postgres ile birlikte çalıştırılmadı. | - |
| 6.8 | Hazır | Pazartesi bülteni saat metni tutarsız: zamanlayıcı bülteni Pazartesi 07:00 UTC'de çalıştırır (`CronTrigger(day_of_week="mon", hour=7, minute=0)`), ekranlarda ve belgelerde verilen saat bununla uyuşmuyor. **Düzeltildi (PR #200):** ekran metni artık "Her pazartesi 10.00" (İstanbul saati; 07:00 UTC). | `backend/app/scheduler.py:908`; `frontend/src/lib/i18n/messages/tr.ts` ("Her pazartesi 10.00") |

## 7. Outbox ve e-posta

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 7.1 | Hazır | Tek gönderici; durumlar pending, sent, failed, held; benzersiz anahtar; kilit; deneme sayacı; hata nedeni saklanır. | `backend/app/services/outbox.py`, `models/outbox_message.py` |
| 7.2 | Hazır | Yeniden deneme üstel geri çekilmeli: başarısız denemeden sonra 5, 10, 20, 30 dk (üst sınır 30 dk) beklenir; beşinci başarısızlıkta satır `failed` olur ve bir daha denenmez. Zamanı gelmemiş satır atlanır; gönderilmiş satır bir daha gönderilmez. Yeni sütun: `outbox_messages.next_attempt_at` (migrasyon 080, ekleyici). Karar: biz. | `backend/app/services/outbox.py` (`retry_delay`); `backend/tests/test_outbox_backoff.py` |
| 7.3 | Açık | Geri dönen (bounce) ve şikayet işlenmez: SMTP kabul eder, outbox `sent` der. Azaltma SPF/DKIM/DMARC; yalnızca belge. Karar: sahip (D2). | `docs/ops/mail.md` |
| 7.4 | Hazır | Posta yoksa dürüst yanıt: `mail_delivery` (`live` / `dev_recorded` / `not_configured`); gönderilemeyen davet 503 ile reddedilir ve oluşturulmaz; üretimde "davetle kayıt + gönderici yok" FATAL. | `services/mail_capability.py`, `core/preflight.py` `_mail_findings`; `tests/test_pilot_onboarding.py` |
| 7.5 | Açık | Alan adı, SPF/DKIM/DMARC kayıtları ve gönderici sağlayıcı seçilmedi. Karar: sahip (D2, D8). | `docs/ops/mail.md` |

## 8. Yayına çıkış güvenliği

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 8.1 | Hazır | TLS ve HSTS Caddy'de; uygulama da HSTS gönderir. CI, Caddy'nin kendi CA'sıyla TLS'i dener; Let's Encrypt gerçek alan adı olmadan denenemez (bkz. 10.6). | `deploy/Caddyfile`; `backend/app/middleware/security_headers.py`; `scripts/stack-ci.sh` (`tls`) |
| 8.2 | Hazır | API başlıkları: nosniff, `X-Frame-Options: DENY`, Referrer-Policy, Permissions-Policy, COOP ve CSP. | `backend/app/middleware/security_headers.py` |
| 8.3 | Hazır | Ön yüz CSP'si her istekte nonce ile `middleware.ts` içinde verilir; `CSP_REPORT_ONLY` ile yalnızca rapor moduna alınabilir. `CSP_REPORT_ONLY` kapalıyken başlık zorlayıcıdır; sunucuda değerin boş olduğu görülmeli. | `frontend/src/middleware.ts`, `frontend/src/lib/csp.ts` |
| 8.4 | Hazır | CORS: açık kaynaklar; joker reddedilir. | `backend/app/main.py`; `core/preflight.py` |
| 8.5 | Hazır | Yüklemeler: uzantı izin listesi, 10 MB sınır (`max_upload_size_mb`), sihirli bayt, `.xml` DTD reddi, ayrıştırıcılar alt süreçte (PR #154). | `backend/app/config.py`, `services/upload_service.py`, `core/xml_safety.py` |
| 8.6 | Açık (kısmen kapandı) | **Yapısal yükleme sınırları (PR #209) var, virüs taraması hâlâ YOK.** Dosya saklanmadan önce, ayrıştırıcıdan önce yapısına bakılır ve reddedilir: ZIP tabanlı dosyalarda (.xlsx, .xlsm, .docx, .zip) parça sayısı (2000), toplam (200 MB) ve tek parça (100 MB) açılmış boyutu, 1 MB üstü parçalarda sıkıştırma oranı (100), iç içe arşiv; PDF'te sayfa sayısı (200); CSV ve .xlsx'te satır sayısı (200 000); `.xml`'de DTD/ENTITY. Sınırlar `UPLOAD_*` ayarlarıyla değişir. Zararlı yazılım taraması (ClamAV vb.) yok: yüklenen dosya içeriği virüs açısından denetlenmez. Karar: sahip kabul eder, taramayı biz ekleriz. | `backend/app/services/ingest/upload_limits.py`; `backend/app/config_limits.py`; `services/upload_service.py`; `backend/tests/test_upload_limits.py` |
| 8.7 | Hazır (kısmen: Caddy çalıştırılmadı) | `deploy/Caddyfile` sunucu düzeyinde açık zaman aşımları taşır: `read_header 10s` (yavaş başlık), `read_body 300s` (12 MB üst sınır 0,5 Mbit/s'de 192 sn; uygulama sınırı `MAX_UPLOAD_SIZE_MB`=10, kenar `max_size 12MB`), `idle 5m`; üst akış `response_header_timeout 300s` (uzun analiz) korunur. **`write` bilerek yok:** Caddy 2.8'de tüm yanıt için mutlak son tarihtir, herhangi bir değer SSE akışlarını (süre sınırı yok) ve 300 sn'lik istekleri keser. `backend/tests/test_caddyfile_timeouts.py` bu sayıları ve tutarlılığı (kenar sınırı > uygulama sınırı, read_body sığar, `write` yok) sabitler. **Kanıtlanmayan:** `caddy` yerelde kurulu değil, `caddy validate` yerelde koşmadı; CI `stack` işi (`scripts/stack-ci.sh`, `caddy:2.8-alpine ... caddy validate`) dosyayı doğrular ama yavaş istemciyi sınamaz; gerçek yavaş istemci/yük testi yapılmadı. | `deploy/Caddyfile`; `backend/tests/test_caddyfile_timeouts.py`; `scripts/stack-ci.sh:167` |
| 8.8 | Hazır | Rota sınıfına göre hız sınırı (giriş, kayıt, sıfırlama, yükleme, sohbet), Redis destekli. | `backend/app/middleware/rate_limit.py` |
| 8.9 | Hazır | Her rota kimlik doğrular ya da gerekçeyle `PUBLIC_ROUTES`'tadır; durum değiştiren rotalar yetki sınıfı taşır. | `tests/test_route_access.py`, `tests/test_route_authorisation.py` |
| 8.10 | Açık (kısmen: elle çalışan betik var, otomatik denetim yok) | **`scripts/dep-audit.sh` eklendi (pip-audit + npm audit); ELLE çalıştırılır, otomatik DEĞİLDİR, çünkü `.github/` dondurulmuş.** Her sürümden önce ve ayda bir çalıştırılır; Dependabot yok. 2026-12-12 ilk çalıştırma: arka uç 7 bulgu (1 kritik, 1 yüksek, 1 düşük, 4 derecesiz); python-jose ve ecdsa PyJWT ile değiştirilerek kapandı, arka uç 5 bulguya indi (1 düşük + 4 derecesiz orjson, düzeltilmiş sürümü olmayan ve erişilemez olarak kabul edildi); ön yüz üretim 34 bulgudan 31'e (3 yüksek `npm audit fix` ile giderildi), ardından aynı gün Next 15.5.29 / React 19 geçişiyle 31'den 0'a (28 `next` bulgusu, 3 kritik dahil, ve gömülü `postcss` 4 bulgu kapandı; playwright 1.65.1); ön yüz tam denetim 54'ten 19'a (kalanı yalnız vitest/vite geliştirme araçları, imajda yok). Kabul listesi ve tarihleri `docs/ops/dependency-audit.md`; hazır ama KURULMAMIŞ workflow örneği orada. Karar: sahip (workflow'u ekleme; Next geçişi yapıldı). | `scripts/dep-audit.sh`; `scripts/dep-audit-accepted.txt`; `docs/ops/dependency-audit.md` |
| 8.11 | Hazır | Arka uç konteyneri uid 1001 ile çalışır; imaja yalnızca uygulama kodu girer. | `backend/Dockerfile` (satır 37-38, 68) |
| 8.12 | Hazır (kısmen: gerçek sunucuda ve CI'da henüz koşmadı) | **İki Postgres rolü + Redis parolası (tek VPS yığını).** Sahip rolü (`POSTGRES_USER`) şemanın sahibidir, yalnızca `migrate` (alembic + LangGraph checkpoint tabloları), `pg_dump` ve operatör kullanır. Servisler (`backend`, `worker`, `worker-maintenance`) `POSTGRES_APP_USER` rolüyle bağlanır: `LOGIN`, `CONNECT`, `public`'te `USAGE`, tablolarda `SELECT/INSERT/UPDATE/DELETE`, sequence'lerde `USAGE/SELECT` (+ sahibin sonradan yarattıkları için `ALTER DEFAULT PRIVILEGES`); süper kullanıcı, `CREATEDB`, `CREATEROLE`, `CREATE`, `TRUNCATE` yok. Çalışma anındaki DDL: `agent_memory_episodes` migrasyon 082'ye, LangGraph tabloları `migrate` adımına taşındı (uygulama yalnızca 'tablo yok' kolunda yaratır). Redis `requirepass` ile açılır, tüm istemciler `REDIS_URL`'yi okur. Ön kontrol: `redis_no_password` ve `db_role_too_privileged` (compose'ta FATAL, `DB_REQUIRE_LEAST_PRIVILEGE`/`REDIS_REQUIRE_PASSWORD`; Helm/k8s'te yalnız UYARI). Yeni kurulumda rolü postgres init betiği kurar; var olan volume için tek seferlik adım `docs/ops/runbook.md` §7. **Kanıtlanmayan:** hiçbiri gerçek bir sunucuda ya da yerelde (Docker yok) koşmadı; kanıt CI `Production stack (compose)` işidir (uygulama rolü `CREATE TABLE`'da `permission denied` almalı, okuma/yazma çalışmalı, yedek + geri yükleme tatbikatı yetkileri doğrulamalı). Sahip rolü hâlâ postgres imajının süper kullanıcısıdır (yalnız `migrate`'e verilir); Helm/k8s rolleri kurmaz. Karar: biz. | `docker-compose.prod.yml`; `deploy/postgres/10-app-role.sh`; `backend/app/core/preflight_datastores.py`; `scripts/stack-ci.sh`; `scripts/restore-drill.sh`; `docs/ops/runbook.md` §7 |
| 8.13 | Hazır (Helm `helm template` ile çalıştırılmadı) | **Kubernetes bildirimleri (PR #207).** `k8s/` ve `k8s-overlays/` altındaki imajlar `:latest` yerine bilerek geçersiz `REPLACE_WITH_RELEASE_TAG` taşır; sürüm etiketi dağıtımda `kustomize edit set image` veya overlay `images:` ile verilir, unutulursa imaj çekme hatası alınır. Test `:latest` veya etiketsiz imajda başarısız olur. **Helm grafiği de aynı kuralda:** `helm/agentic-cfo/values.yaml` ve `values-dev.yaml` içindeki dört `tag: latest` bilerek geçersiz `REPLACE_WITH_RELEASE_TAG` oldu; etiket `--set backend.image.tag=... --set frontend.image.tag=...` ile verilir (`docs/ops/kubernetes.md`). `backend/tests/test_k8s_image_tags.py` Helm değer dosyalarını ve şablonlarda sabit `:latest` olmamasını da sınar. **Kanıtlanmayan:** `helm` yerelde kurulu değil; `helm template`/`lint` koşmadı, CI'da Helm'i çalıştıran bir iş yoktur (yalnız bu YAML testi koşar). Pilot sunucusu Kubernetes veya Helm değil. Karar: biz. | `k8s/kustomization.yaml`; `k8s/20-backend.yaml`; `backend/tests/test_k8s_image_tags.py`; `helm/agentic-cfo/values.yaml`; `docs/ops/kubernetes.md` |
| 8.14 | Açık | LLM sağlayıcısı: varsayılan `llm_base_url` DeepSeek; `LLM_DATA_MODE` varsayılanı `masked` (`raw` seçilirse ve sağlayıcı yerel değilse preflight uyarır). Maskeleme koruması kodda var; hangi sağlayıcıya hangi verinin gideceği KVKK kararıdır. Karar: sahip + avukat (D6). | `backend/app/config.py` (`llm_data_mode`, `llm_base_url`); `core/preflight.py` `_llm_egress_findings`; `tests/test_llm_egress_preflight.py`; `docs/kvkk/yapay-zeka-veri-akisi.md` |

## 9. Veri yaşam döngüsü ve KVKK

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 9.1 | Hazır | Şirket silme: iki adım; kapsam şemadan hesaplanır; tek işlem; dosyalar silinir; zincirli kanıt kaydı. | `backend/app/services/org_erasure.py`, `api/org_erasure.py`; `tests/test_org_erasure.py` |
| 9.2 | Açık | `anonymise` defter ve denetim kaydını tutar; `hard_delete` kapalı (`org_erasure_hard_delete_enabled=False`). Silme isteği gelmeden sahip ve avukat saklama süresine karar vermeli. Karar: sahip (D7). | `backend/app/config.py:267` |
| 9.3 | Hazır | **Şirketin tüm verisinin dışa aktarımı vardı; eski satır yanlıştı.** Yalnızca şirket sahibi (`owner`) `POST /privacy/exports` ile ister; iş kuyrukta zip paketini kurar, sahip süreli indirir (`DATA_EXPORT_TTL_HOURS`), süre dolunca dosya silinir. Ekran: Gizlilik sayfasındaki `CompanyPrivacy`. PR #206 pakete giden iletilerin üst verisini ekledi (`outbox_messages.jsonl`: alıcı, konu, durum, deneme sayısı, tarih; ileti metni ve hata metni yok). **Sınırlama:** denetim kaydı (audit log) şirket bazında tutulmadığı için güvenle ayrılamaz ve pakete bilerek girmez; pakette bu açıkça yazılıdır. Kişi bazlı dışa aktarım ayrıca duruyor. Tarayıcıda elle görülmedi. | `backend/app/api/privacy_data.py`; `services/privacy/export_flow.py`, `export_bundle.py`; `frontend/src/components/privacy/CompanyPrivacy.tsx`; `backend/tests/test_privacy_export.py` |
| 9.4 | Açık | Otomatik saklama süresi silmesi yok; yüklemeler süresiz kalır. Karar: sahip. | `backend/app/api/compliance_gdpr.py` |
| 9.5 | Açık | **KVKK belgeleri (PR #68) birleşmedi:** veri envanteri, aydınlatma metni ve VİS taslakları hâlâ açık PR'da (`docs/kvkk/` altında master'da yalnızca mühendislik notları, avukata sorular ve yapay zeka veri akışı var). Karar: sahip + avukat. | PR #68 (OPEN); `docs/kvkk/` |
| 9.6 | Hazır | **Silme kanıtı zinciri her gece doğrulanır (PR #207).** Doğrulanan şey denetim kaydı değil, şirket silme kanıt zinciridir (`org_erasure_records`, hash zinciri). `audit_chain_verify` işi her gün 04:20 UTC'de zinciri sayfa sayfa yürür; bozuk halka bulunursa her operatöre `operator_alert` gider (gün ve operatör başına tek; yalnızca adet ve sıra numaraları, şirket veya kişi yok). Temiz tur defterde `done`. Uyarı kanalı kurulmadığı için (5.7) uyarının ulaşması sunucuda doğrulanmadı. | `backend/app/services/audit_chain_watch.py`; `backend/app/scheduler.py` (`audit_chain_verify`); `backend/app/services/org_erasure.py` (`verify_chain`); `backend/tests/test_audit_chain_watch.py` |
| 9.7 | Açık | `PRIVACY_NOTICE_URL` ve `TERMS_URL` üretimde zorunlu (herkese açık https bağlantısı); bu bağlantıların göstereceği metinler yazılmadı. Karar: sahip + avukat. | `scripts/stack-ci.sh` `MINIMAL_KEYS` |

## 10. Dağıtım ve geri alma

| # | Durum | Bulgu | Kanıt / eksik |
|---|---|---|---|
| 10.1 | Hazır | **Üretim yığını CI'da sıfırdan kalkıyor.** "Production stack" işi `scripts/up-prod.sh` ile yığını kurar, migration, preflight, Caddy üzerinden `/ready`, smoke test, davet, yedek, geri yükleme ve zamanlayıcıyı sınar. Yalnızca Caddy dışarı port açar. | `.github/workflows/stack.yml`; `scripts/stack-ci.sh`; `docker-compose.prod.yml` |
| 10.2 | Hazır | Geri alma, migration'lı durum dahil, belgelenmiş. | `docs/ops/runbook.md` §2 |
| 10.3 | Hazır | Dağıtım sonrası duman testi ve `/api/v1/version` ile işlenen sürüm kontrolü. | `scripts/smoke-test.sh`; `backend/app/api/ops.py` |
| 10.4 | Açık | Kesinti: `up -d` konteynerleri yeniden oluşturur; kısa kesinti olur. Üç şirket için kabul edilebilir; mesai dışında dağıtım. Karar: sahip. | `docs/ops/runbook.md` §1 |
| 10.5 | Hazır (kısmen: derlenmiş imaj denenmedi) | Neden: Next.js `NEXT_PUBLIC_*`'ı derleme anında gömer; `frontend/src/lib/branding.ts` zaten harfiyen okuyordu (doğru), ama `frontend/Dockerfile` ve `docker-compose.prod.yml` build bölümü marka değişkenlerini derleme argümanı olarak almıyordu, `.env` yalnız çalışan konteynere/`env_file`'a gidiyordu. **Düzeltme:** Dockerfile altı `NEXT_PUBLIC_BRAND_*` ARG/ENV'i alır, compose bunları `.env`'den build args olarak verir (boş = varsayılan; ad `Tiphys`); `.env.example` ve `docs/ops/staging.md` §5 "değiştirince imajı yeniden derleyin" der (`configuration.md` zaten "build time" diyordu; yeni ayar eklenmedi). **Kanıtlanmayan:** imaj derlenmedi (Docker yok), paket içinde marka adı aranmadı; kontrol komutu staging.md §5'te. Yerel `docker-compose.yml` değişmedi. | `frontend/Dockerfile`; `docker-compose.prod.yml` frontend build args; `docs/ops/staging.md` §5; `.env.example` |
| 10.6 | Açık, **engel** | **Üretim sunucusu ve alan adı yok.** CI'ın kanıtlayamadıkları: Let's Encrypt sertifikası, gerçek posta, gerçek yedek hedefi, DNS. Hiçbiri gerçek bir sunucuda çalışmadı. Karar: sahip (D8). | `docs/ops/first-deploy-checklist.md` ("elle doğrulayın" satırları) |

## 11. İşletme kitapları

[runbooks/](runbooks/) altında 13 kısa sayfa var (giriş ve e-posta, takılı yükleme, bülten gönderilmedi, yanlış sayı, IP izin listesi, disk dolu, veritabanı geri yükleme, sır döndürme, kişisel veri ihlali, operatörler, şirket ekleme, şirket silme, dağıtım ve geri alma). Durum: yazılı olarak **Hazır**; sunucuda hiçbiri çalıştırılmadı, bu yüzden uygulanabilirliği **Doğrulanamadı**.

## 12. Pilot kabul

[pilot-acceptance-checklist.md](pilot-acceptance-checklist.md): tek sayfa; her satırın durumu ve kanıtı yazılı.

## Sunucu bellek alt sınırı (yüklenen dosya ayrıştırıcıları)

Yüklenen her PDF, .xlsx ve CSV bir alt süreçte ayrıştırılır (PR #154). Bu yüzden:
**API konteyneri (`backend`) en az 2,5 GB (`2560m`), worker en az 2 GB (`2g`), ayrıca Postgres ve Redis (640 MB).**
Sınırların toplamı yaklaşık 8,8 GB; 12 GB'lık sunucu planlayın. Ayrıntı: [parser-sizing.md](parser-sizing.md).
Kanıt: `docker-compose.prod.yml` (`mem_limit` satırları), `core/preflight.py` `_parser_memory_findings`.

## Yükleme analizi dakikalar sürüyor

Durum: **Açık** (sahip karar verir). Analiz işi arka planda çalışır ve zaman aşımı 600 sn'dir (`backend/app/worker.py`). Yükleme ekranı bunu bekleyen kullanıcıya anlatmalıdır; PR #199 yalnızca metni sadeleştirdi, süreyi kısaltmadı. Müşteriye "dakikalar sürer" denmeli mi, yoksa süre önce kısaltılmalı mı, kararı sahip verir.

## Sahibin kararları

| # | Karar | Önerilen varsayılan | Gereken ayar |
|---|---|---|---|
| D1 | Kim kayıt olabilir | **Karar verildi ve uygulandı:** pilot için yalnızca davet | `REGISTRATION_MODE=invite_only` (varsayılan) |
| D2 | Posta sağlayıcısı ve alan adı | Türkiye veya AB bölgeli işlem odaklı sağlayıcı; `NOTIFICATION_FROM` alanında DKIM | `SMTP_HOST/PORT/USER/PASSWORD`, `NOTIFICATION_FROM`, DNS ([mail.md](mail.md)) |
| D3 | Yedek hedefi | Türkiye'de, VPS sağlayıcısından ayrı S3 uyumlu depolama | `AGE_RECIPIENT`, `BACKUP_RCLONE_REMOTE`, `BACKUP_RETENTION_DAYS=14` |
| D4 | Uyarı kanalı | `/api/v1/ready` için dış izleme ve yedek sonu nabız; e-posta ve telefon | izleme adresi, `OPS_REPORT_TOKEN` |
| D5 | Hata izleme | Sentry (AB) yalnızca KVKK kontrolünden sonra; yoksa ayarsız bırak | `SENTRY_DSN`, `SENTRY_ENVIRONMENT` |
| D6 | LLM sağlayıcısı | Gerçek şirket verisi girmeden avukatla karar | `OPENAI_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` |
| D7 | Silme saklama süresi | `anonymise` tek mod kalsın | `ORG_ERASURE_HARD_DELETE_ENABLED=false` |
| D8 | Sunucu sağlayıcısı ve alan adları | Sahip seçer; D2 ve D3'ü açar | `APP_DOMAIN`, `API_DOMAIN`, `ACME_EMAIL` |

## İlk pilot için engeller

| Engel | Durum |
|---|---|
| Üretim sunucusu ve alan adı (10.6) | **Açık**, sahip (D8) |
| Yedek hedefi, sunucuda üç gece yedek, gerçek anahtarla tatbikat, `OPS_REPORT_TOKEN` (4.4, 4.5, 4.6) | **Açık**, sahip; mekanik CI'da kanıtlı (4.1, 4.2), cron satırı belgede hazır (4.6) |
| Uyarı kanalı denemesi (5.7) | **Açık**, sahip (D4) |
| `/ready` zamanlayıcı `degraded` (5.3) | **Hazır** (PR #200) |
| Posta sağlayıcısı (7.5) | **Açık**, sahip (D2) |
| LLM sağlayıcısı ve KVKK belgeleri (8.14, 9.5) | **Açık**, sahip + avukat |
| Kayıt kapalı (1.11), posta yokken dürüst yanıt (7.4), kaçan bülten telafisi (6.3) | **Hazır** (PR #139) |
| Pilot planı (1.14), eski `/ceo` gizli (1.16) | **Hazır** (PR #198, #199) |

## Bu güncellemede değişen

Yalnızca belgeler güncellendi, kod değişmedi. 2026-12-12: 4.6, 5.8, 8.6, 8.13, 9.3 ve 9.6 PR #206-#209 sonrası master'daki koda göre yeniden yazıldı. 2026-12-11: denetim ve pilot kabul listesi güncellendi; her satır 2026-12-11 itibarıyla master'daki koda, teste ve CI yapılandırmasına bakılarak yazıldı. Eski sürümde yanlış kalan satırlar düzeltildi (aşağıdaki PR gövdesi ve rapora bakın).
