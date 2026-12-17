# Runbook: tek VPS staging

*Kurulum: [staging.md](staging.md). Buradaki her komut sunucuda, `/opt/agentic-cfo` içinde, `deploy` kullanıcısıyla çalışır.*

```bash
alias dc='docker compose -f docker-compose.prod.yml'
```

## 1. Deploy

Sıralı kontrol listesi (ilk kurulum ve yükseltme): [staging.md §6](staging.md#6-deploy-kontrol-listesi). Aşağıdaki komut bloğu onun özetidir.

```bash
git fetch origin && git checkout <sha veya origin/master>
PREV=$(grep '^IMAGE_TAG=' .env | cut -d= -f2)      # geri alma için not edin
NEW=$(git rev-parse --short HEAD)
./scripts/backup.sh                                 # deploy öncesi yedek — atlamayın
./scripts/up-prod.sh                                 # IMAGE_TAG=$(git rev-parse --short HEAD) → build → migrate (alembic + preflight --db) → up -d → waits for healthy; logs of every service on failure
dc ps                                               # migrate "exited (0)", diğerleri healthy
./scripts/smoke-test.sh --api https://<API_DOMAIN> --app https://<APP_DOMAIN> --expect-commit "$NEW"
curl -fsS https://<API_DOMAIN>/api/v1/ready         # "status": "ready" (ilk 5 dk "degraded" olabilir)
```

- Bellek alt sınırı: `backend` en az **2560m**, `worker` en az **2g** (artı Postgres ve Redis); bunun altında yüklenen dosyaları ayrıştırırken `OOMKilled` görürsünüz ([staging.md §2](staging.md#2-sunucu), [parser-sizing.md](parser-sizing.md)).
- backend, worker ve worker-maintenance her başlangıçta `python -m app.core.preflight --db` çalıştırır: `FATAL` bulgu (şablon gizli, localhost bağlantıları, demo modu...) ya da head'de olmayan şema konteyneri **başlatmaz**; `dc logs <servis>` nedeni söyler.
- `migrate` sıfırdan farklı çıkarsa backend **başlamaz**, eski konteynerler çalışmaya devam eder: `dc logs migrate`.
- Eski imajlar etikettiyle diskte kalır (geri alma bunlara dayanır). Ayda bir: son 5 etiket dışındakileri `docker image rm` ile silin.

## 2. Geri alma (rollback)

**Önce bakın: deploy bir migration çalıştırdı mı?**

```bash
git diff --stat $PREV $NEW -- backend/alembic/versions
```

**Migration yoksa:**

```bash
sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$PREV/" .env
git checkout $PREV
dc up -d
```

**Migration varsa:** eski imajın `migrate` adımı veritabanındaki yeni revizyonu tanımaz ve backend'i başlatmaz. Önce şemayı **yeni** imajla geri indirin, sonra etiketi değiştirin:

```bash
OLD_HEAD=$(docker run --rm agentic-cfo-backend:$PREV alembic heads | awk '{print $1}')
dc run --rm migrate alembic downgrade $OLD_HEAD      # IMAGE_TAG hâlâ $NEW
sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$PREV/" .env && git checkout $PREV
dc up -d
```

Downgrade bir sütun/tabloyu düşürüyorsa o sütundaki veri gider (CLAUDE.md DISPATCH: sahibe sorun). Downgrade başarısızsa: deploy öncesi yedekten geri yükleyin (§5).

## 3. Yedek

- Her gece 02:15'te `scripts/backup.sh` (cron, [staging.md §4.10](staging.md)). Log: `/var/log/aicfo-backup.log`.
- İçerik: `pg_dump -Fc` + `uploads/` + `data/` (boardroom hafızası) + `MANIFEST` (sha256'lar, alembic revizyonu, tablo başına satır sayısı, dosya sayısı) → tek tar → `age` ile şifreli → `BACKUP_RCLONE_REMOTE`'a.
- Saklama: uzakta 14 gün (`BACKUP_RETENTION_DAYS`), sunucuda son 2 arşiv.
- Şifre çözme anahtarı **sunucuda yoktur**; sahibin parola yöneticisindedir.
- Başarı işareti: `/var/backups/aicfo/last-success` (uzak kopya doğrulanınca yazılır, [staging.md §9](staging.md#9-yedek-başarısını-izlemek)).
- Kontrol: `rclone lsl $BACKUP_RCLONE_REMOTE | tail` — en yeni dosya 24 saatten eski olmamalı. Eskiyse logda `backup:` satırlarına bakın; betik herhangi bir hatada sıfırdan farklı çıkar.

## 4. Geri yükleme tatbikatı

Ayda bir, ve her yedek değişikliğinden sonra. Canlı sistemi etkilemez: kendi geçici ağında, port yayınlamayan boş bir Postgres açar ve sonunda siler.

```bash
install -m 600 /dev/stdin /tmp/aicfo-backup.key     # parola yöneticisinden yapıştırın, Ctrl-D
AGE_IDENTITY_FILE=/tmp/aicfo-backup.key ./scripts/restore-drill.sh     # uzaktaki en yeni arşiv
shred -u /tmp/aicfo-backup.key
```

Kontroller: arşiv sha256 → şifre çözme → MANIFEST sha256'ları → boş Postgres'e `pg_restore --exit-on-error` → `alembic current` = yedekteki revizyon → tablo başına satır sayısı (veri olan bir tablo boş ya da eksik gelirse HATA; birkaç satırlık fark, dump ile sayım arasındaki yazmalardır ve UYARI) → uploads dosya sayısı → `scripts/golden_path_check.py` (kodun yapısal kontrolü; veriyi değil, verinin çalışacağı kodu doğrular).

`RESULT: OK` görmeden tatbikat geçmiş sayılmaz. Sonucu ve tarihi bir yere yazın.

## 5. Gerçek geri yükleme (canlıya)

Veri bozulması ya da kaybında. **Önce o anki durumu da yedekleyin** (`./scripts/backup.sh`), sonra:

```bash
dc stop caddy frontend backend worker worker-maintenance       # yazmayı durdur
install -m 600 /dev/stdin /tmp/k && age -d -i /tmp/k <arşiv>.tar.age | tar -C /tmp -xf - && shred -u /tmp/k
B=/tmp/aicfo-<tarih>
dc exec -T postgres dropdb -U aicfo aicfo
dc exec -T postgres createdb -U aicfo aicfo
dc exec -T postgres pg_restore -U aicfo -d aicfo --no-owner --exit-on-error < $B/db.dump
dc exec -T postgres sh /docker-entrypoint-initdb.d/10-app-role.sh   # uygulama rolünün yetkileri (§7); dump onları taşır, ama bu rolden ÖNCE alınmış arşivde yoktur
dc run --rm --no-deps -T --entrypoint sh backend -c 'rm -rf /app/uploads/* && tar -C /app -xzf -' < $B/uploads.tar.gz
[ -f $B/data.tar.gz ] && dc run --rm --no-deps -T --entrypoint sh backend -c 'rm -rf /app/data/* && tar -C /app -xzf -' < $B/data.tar.gz   # boardroom hafızası; eski arşivde yoktur
rm -rf $B
dc up -d
```

Arşivin alembic revizyonu çalışan imajdan eskiyse `migrate` onu ileri taşır; yeniyse o revizyonun imajına geçin (§2).
Roller veritabanı dökümünde değil kümededir (§7): `dropdb`/`createdb` rolü silmez; sıfırdan bir volume'a geri yüklüyorsanız rolü postgres konteynerinin ilk açılışı kurar.

## 6. Olay adımları

İlk 10 dakika: **ne bozuk, ne zamandan beri, kim etkileniyor** — bir yere yazın, sonra:

| Belirti | Bakılacak | Olası çözüm |
|---|---|---|
| Site hiç açılmıyor / TLS hatası | `dc ps`, `dc logs caddy` | DNS IP'yi gösteriyor mu; 80/443 açık mı; `caddy_data` volume'u silinmediyse sertifika oradadır. |
| Servisler "password authentication failed" / "permission denied" / `db_role_too_privileged` / `redis_no_password` ile başlamıyor | `dc logs backend \| head -40` | §7: uygulama rolü kurulmamış ya da parolası `.env` ile uyuşmuyor; Redis parolası boş. |
| 502 | `dc ps backend frontend`, `dc logs --tail=200 backend` | `migrate` başarısız mı (§1); Postgres/Redis healthy mi. |
| Analizler "analyzing"de kalıyor | `dc logs worker`, `dc exec redis redis-cli ZCARD arq:queue:analysis` | Worker çalışıyor mu; reaper 10 dakikada bir süresi geçmiş işleri kapatır. `dc restart worker`. |
| Zamanlanmış işler çalışmıyor | `dc logs worker \| grep -i scheduler` | `CFO Scheduler started` yoksa `SCHEDULER_PROCESS`/`SCHEDULER_ENABLED`'a bakın. API'de "not started … owned by worker" satırı beklenen durumdur. |
| Disk doluyor | `df -h`, `docker system df` | Eski imajlar (§1), `/var/backups/aicfo`. Loglar konteyner başına 5×20 MB ile sınırlı. |
| Postgres "too many connections" | `dc exec postgres psql -U aicfo -c 'select count(*) from pg_stat_activity'` | Süreç sayısı artırıldıysa `DB_POOL_SIZE`'ı düşürün (`backend/app/config.py` hesabı). |
| **Veri sızıntısı şüphesi** | Erişim logları (`dc logs caddy`), `JobLog`/audit tabloları | Sahibi hemen arayın. KVKK: ihlal Kurul'a ve ilgili kişilere bildirilir — süre ve içerik için hukukçuya danışın; kanıtı silmeyin, konteynerleri yeniden oluşturmadan önce logları kopyalayın. |

### 6.1 Bir hatayı loglardan okumak

Loglar müşteri verisi taşımaz. Bir istisnanın **mesajı** (`str(exc)`) hiçbir logda, Sentry olayında, 500 yanıtında ya da `agent_runs.error` / iş `error_message` alanında yer almaz: ayrıştırıcılar, SQLAlchemy ve pydantic bu metni hatalı satırın kendisinden kurar (karşı taraf adı, IBAN, tutar, açıklama). Yani logdan "ne yazıyordu" değil, **"nerede, hangi türde, hangi kayıtta"** okunur. Bunu `backend/app/core/log_guard.py` tek yerden sağlar; her süreç (API, worker, bakım worker'ı, zamanlayıcı, MCP sunucusu, alembic, `scripts/*.py`, PDF/tablo alt süreçleri) `app` paketini içe aktarırken onu kurar.

**Ne kalır:** istisnanın sınıfı (`ValueError`), zincirdeki sınıflar (`__cause__`/`__context__`/grup üyeleri), her çerçevenin `dosya:fonksiyon:satır`ı, `request_id`, iş/organizasyon kimlikleri, sayılar, sütun adları. **Ne gider:** istisna mesajı, `args`, notlar, yerel değişkenler, `traceback.format_exc()` ile yazıya çevrilmiş izin mesaj satırları (`ValueError: [message withheld]` olur), uyarı (`warnings`) metni (yalnızca kendi kodumuzdan gelenler kalır), dış çağrı URL'lerinin ve erişim logunun sorgu dizgesi (`?[query removed]`).

**Başarısız bir yükleme.** Müşteri "Analiz beklenmeyen bir hatayla durdu … (hata kodu: analiz_basarisiz)" görür. Worker logunda şu satır vardır (`dc logs worker | grep "job=<iş kimliği>"`):

```
ERROR app.worker ARQ worker: job=22118348-57e5-4a4f-ad2e-7dee8a4d1e7e failed: ValueError at rows.py:emit:210 < ingest.py:read:41 < worker.py:run_cfo_analysis:417
```

(`LOG_FORMAT=json` iken aynı metin `msg` alanındadır; `request_id` yükleme isteğinin kimliğidir.) Okuma: ilk parça sınıf, sonra en içten dışa üç çerçeve. Bu yetmezse: `analysis_jobs.result_metadata -> worker_failure` (`error_type`, `retryable`), `agent_runs` satırı (`error` = `Sınıf at dosya:fonksiyon:satır`) ve sentetik veriyle yerelde yeniden üretim; sorunlu dosyayı müşteriden istemek ya da loga "değer yazdırmak" çözüm değildir.

**Beklenmedik 500.** Yanıttaki `Hata kodu` = `request_id`. `dc logs backend | grep <kod>`: `CRITICAL UNHANDLED ERROR on GET /yol: Sınıf at ...` satırı ve uvicorn'un `Exception in ASGI application` izi (sınıf + çerçeveler). Sentry'de aynı olayın istisna `value` alanı boştur; yığın izi ve sürüm vardır.

**Mesajı korunanlar (dar, açık liste).** `backend/app/core/log_guard.py` içindeki `_ALLOWED`: yalnızca sabit altyapı cümleleri, örn. `ConnectionRefusedError [Errno 111] Connect call failed ('10.0.0.5', 5432)`, Redis `Error 111 connecting to redis:6379`, `password authentication failed for user "aicfo_app"`, bağlantı aşamasındaki SQLAlchemy `OperationalError` (içinde `[SQL: ...]` yoksa) ve sorgusuz URL'li `HTTPStatusError`. Başlangıçta durduran satırlar (`STARTUP ABORTED — ...`: yapılandırma bulguları) bizim yazdığımız cümlelerdir; kodda `# log-guard: ok` işaretiyle açıkça yazdırılır. Başka her şey gizlenir.

**Mesajsız kalınca ne yapılır.**
- Veritabanı hatası (kısıt, kilit, SQL): Postgres'in kendi logu (`dc logs postgres`) hatayı ve gerekirse deyimi verir; o log müşterinin kendi sunucusunda kalır, uygulama logları gibi dışarı aktarılmaz.
- Başlangıçta `Settings()` doğrulama hatası: mesaj gizlenir (pydantic değeri içerir, gizli anahtar olabilir). Hangi alan olduğunu görmek için `python -m app.core.preflight` çıktısına (yazdığımız cümleler) ve `docs/ops/configuration.md`'ye bakın.
- Dış servis hatası: sınıf ve çerçeve kalır (`HTTPStatusError`, `ConnectError`, `ReadTimeout`); `HTTPStatusError`'ın durum satırı yalnızca URL'de sorgu dizgesi yoksa korunur. Sorgulu bir URL'nin ardındaki yanıtı görmek için dış servisin kendi panelini ya da erişim logunu kullanın.
- Yeni bir altyapı cümlesinin görünmesi gerekiyorsa `_ALLOWED`'a, nedeniyle birlikte, bir satır eklenir (yalnızca sabit cümle; parametre yankılayan mesaj eklenmez) ve `tests/test_log_privacy_behaviour.py`'deki allowlist testi güncellenir.

**Kod yazarken.** `logger.exception("...")`, `exc_info=True` ve `%s` ile istisna geçmek güvenlidir (korumanın içinden geçer). Güvenli olmayan tek şey mesajı **önceden** metne çevirmektir: `f"... {exc}"`, `str(exc)`, `repr(exc)`, `exc.args`, `extra={"x": str(exc)}`. `tests/test_log_privacy_guard.py` bunları `app/` içinde bulur ve CI'ı kırar; yerine `exc_summary(exc)` (`app/core/log_safe.py`) kullanın. Kendi yazdığımız bir yapılandırma cümlesini bilerek yazdırıyorsanız satıra `# log-guard: ok <neden>` ekleyin.

Olay kapandıktan sonra: ne oldu, neden, neyi değiştirdik — kısa bir not ve gerekiyorsa bu runbook'a bir satır.

## 7. Veritabanı rolleri ve Redis parolası

Uygulama Postgres'e **iki rolle** bağlanır (hazırlık tablosu 8.12). Postgres imajı `POSTGRES_USER`'ı süper kullanıcı olarak kurar; bu rol **sahip**tir ve yalnızca şemayı değiştirenler kullanır:

| Rol | Env | Kim kullanır | Yetki |
|---|---|---|---|
| Sahip | `POSTGRES_USER` / `POSTGRES_PASSWORD` | `migrate` (alembic + LangGraph checkpoint tabloları), `backup.sh` (`pg_dump`), `restore-drill.sh`, siz (`dc exec postgres psql -U aicfo`) | şemanın sahibi, süper kullanıcı |
| Uygulama | `POSTGRES_APP_USER` (varsayılan `aicfo_app`) / `POSTGRES_APP_PASSWORD` | `backend`, `worker`, `worker-maintenance` | `LOGIN`, veritabanına `CONNECT`, `public` şemasında `USAGE`; tüm tablolarda `SELECT/INSERT/UPDATE/DELETE`, tüm sequence'lerde `USAGE/SELECT`; sahibin sonradan yarattıkları için `ALTER DEFAULT PRIVILEGES`. **Yok:** süper kullanıcı, `CREATEDB`, `CREATEROLE`, `REPLICATION`, `BYPASSRLS`, herhangi bir şemada `CREATE`, `TRUNCATE`, sahiplik (`ALTER/DROP/CREATE INDEX` yapamaz) |

Çalışma anında DDL yapan her yer ya migrasyona taşındı ya da "tablo yoksa" kolu bıraktı: `agent_memory_episodes` (migrasyon 082; kod yalnızca tablo yokken, geliştirmede yaratır), LangGraph checkpoint tabloları (`python -m app.agents.checkpoint_setup`, `migrate` içinde; uygulama yalnızca kitaplığın migrasyon tablosunu okur). `pg_advisory_*` kilitleri, `ON CONFLICT`, `SELECT ... FOR UPDATE` ve `pg_roles`/`pg_catalog` okumaları ek yetki istemez. Önyükleme betiği: [`deploy/postgres/10-app-role.sh`](../../deploy/postgres/10-app-role.sh) (idempotent).

**Yeni kurulum.** `.env`'e `POSTGRES_APP_PASSWORD` ve `REDIS_PASSWORD` ekleyin (`openssl rand -hex 24`; Redis parolası URL'ye girer, bu yüzden yalnızca hex/alfanümerik olmalı), `./scripts/up-prod.sh`. Postgres boş volume'da betiği kendisi çalıştırır.

**Var olan volume'u yükseltmek (bir kez, deploy'dan ÖNCE).** Postgres'in `docker-entrypoint-initdb.d` dizini yalnızca boş volume'da okunur, bu yüzden:

```bash
# 1. .env'e POSTGRES_APP_PASSWORD ve REDIS_PASSWORD ekleyin (POSTGRES_APP_USER isteğe bağlı)
./scripts/backup.sh                                                       # önce yedek
dc up -d postgres                                                          # yeni compose ile, betik konteynere bağlanır
dc exec -T postgres sh /docker-entrypoint-initdb.d/10-app-role.sh        # rolü yaratır, mevcut tablolara yetki verir; tekrar çalıştırmak zararsızdır (parolayı da yeniler)
./scripts/up-prod.sh                                                       # migrate (sahip) → servisler (uygulama rolü); Redis parolayla yeniden başlar
```

Redis `requirepass` ile yeniden başlar: kuyrukta bekleyen işler AOF'tan döner, eski parolasız istemci kalmaz (hepsi `REDIS_URL`'yi okur).

**Kontrol.** `dc exec backend python -m app.core.preflight --db` → `PREFLIGHT ok (production)`, `db_role_too_privileged` ya da `redis_no_password` yok. Elle: `dc exec -T postgres psql -U aicfo -d aicfo -c "\du"` (uygulama rolünde yalnızca `Login` özniteliği olmalı) ve `dc exec redis redis-cli ping` (konteynerde `REDISCLI_AUTH` var: `PONG`).

**Parola döndürme.** `.env`'de `POSTGRES_APP_PASSWORD`'ü değiştirin, betiği yeniden çalıştırın (`ALTER ROLE ... PASSWORD`), `dc up -d`. Redis için `REDIS_PASSWORD`'ü değiştirip `dc up -d redis backend worker worker-maintenance`.

**Sınırlar (olduğu gibi).** Sahip rolü hâlâ süper kullanıcıdır (postgres imajının kuruluşu) ve parolası `.env`'dedir; yalnızca `migrate` konteynerine verilir, uzun süre çalışan servislere verilmez. Helm/k8s bildirimleri bu rolleri henüz kurmaz: orada `DB_REQUIRE_LEAST_PRIVILEGE` ve `REDIS_REQUIRE_PASSWORD` kapalıdır (bulgular UYARI olur). Hiçbiri gerçek bir sunucuda çalıştırılmadı; kanıt CI'daki `Production stack (compose)` işidir (`scripts/stack-ci.sh migrations`/`preflight`/`backup`/`restore`).
