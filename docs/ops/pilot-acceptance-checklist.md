# Pilot kabul listesi (güncel: 2026-12-11)

İlk şirketi davet etmeden önce her satır işaretlenmiş olmalı. Her satırın bir durumu vardır:

- **Hazır**: kanıtı yanında; kutu işaretli (`[x]`).
- **Açık**: eksik olan ve kararı verenin adı (biz = geliştirme, sahip = iş sahibi); kutu boş.
- **Doğrulanamadı**: neden doğrulanamadığı yazılı; kutu boş. Sunucuda yapılacak kontrol.

Kanıtı gösterilemeyen satır işaretlenmez. Nedenler ve derecelendirme: [operational-readiness-2026-11.md](operational-readiness-2026-11.md).
"Engel" satırları ilk şirketten önce kapanmalıdır veya sahip bilerek kabul etmelidir.

## Özet (10 satır)

1. Hazır: kayıt yalnızca davetle; pilot davetiyle açılan şirket `pilot` planı alır (yükleme sınırı `PILOT_UPLOADS_PER_MONTH`, varsayılan 100).
2. Hazır: yedek betiği ve geri yükleme tatbikatı CI "Production stack" işinde kanıtlı; eski `/ceo` ekranı gizli.
3. Dikkat: #198'den önce davet edilen şirketlerin plan satırı yok, ücretsiz sınırda kalırlar.
4. Engel (sahip): üretim sunucusu ve alan adı yok; aşağıdaki B bölümünün çoğu buna bağlı.
5. Engel (sahip): yedek hedefi yok; sunucuda üç gece yedek ve gerçek anahtarla tatbikat yapılmadı.
6. Engel (sahip): uyarı kanalı kurulmadı; deneme uyarısı alınmadı.
7. `/ready` zamanlayıcı `degraded` düzeltildi; sunucuda doğrulanmadı (bkz. B).
8. Açık: Pazartesi bülteni saat metni tutarsız (düzeltiliyor); yükleme analizi dakikalar sürüyor. İzin verilen host ara katmanı eklendi (`ALLOWED_HOSTS`, bkz. B).
9. Açık: KVKK belgeleri (PR #68) birleşmedi; LLM sağlayıcısı ve saklama kararı bekliyor.
10. Sahibin kararı: sunucu ve alan adı, posta, yedek hedefi, uyarı kanalı, LLM sağlayıcısı, silme saklama süresi, KVKK belgeleri.

## A. Sahibin vereceği kararlar

- [ ] **Açık (sahip, D8).** Sunucu sağlayıcısı seçilmedi, Türkiye'de VPS yok. Kanıt: sözleşme.
- [ ] **Açık (sahip, D8).** Alan adı yok; `APP_DOMAIN` ve `API_DOMAIN` sunucuya çözülmüyor. Kanıt: `dig +short` çıktısı.
- [x] **Hazır.** Kayıt politikası karar verildi ve uygulandı (D1: yalnızca davet; `REGISTRATION_MODE=invite_only`, varsayılan). Kanıt: `backend/app/config.py` (`registration_mode`); `backend/tests/test_pilot_onboarding.py::test_register_without_an_invite_creates_nothing`.
- [ ] **Doğrulanamadı.** İlk operatör hesabı: sunucu olmadan sınanamaz. Betik `backend/scripts/issue_pilot_invite.py` (eski sürümde yolu yanlış yazılıydı), adımlar [runbooks/onboard-company.md](runbooks/onboard-company.md). Kanıt, sunucuda: operatör giriş yapar ve `GET /api/v1/pilot/invites` 200 verir.
- [ ] **Açık (sahip, D2).** Posta sağlayıcısı seçilmedi; SPF, DKIM, DMARC yok. Kanıt: gelen davetin "orijinali göster" çıktısı ([mail.md](mail.md)).
- [ ] **Açık (sahip, D3).** Yedek hedefi seçilmedi (Türkiye'de, VPS sağlayıcısından ayrı). Kanıt: `rclone lsd` çıktısı.
- [ ] **Açık (sahip, D4).** Uyarı kanalı seçilmedi: `/api/v1/ready` için dış izleme ve yedek nabız. Kanıt: alınan deneme uyarısı.
- [ ] **Açık (sahip, D6).** LLM sağlayıcısı karar verilmedi (varsayılan DeepSeek, `LLM_DATA_MODE` varsayılanı `masked`). Karar not olarak yazılmalı.
- [ ] **Açık (sahip + avukat, D7).** Silme saklama süresi (D7) ve KVKK belgeleri (PR #68, birleşmedi) avukata gösterilmedi. Kanıt: avukatın yanıtı.
- [ ] **Açık (sahip).** #198'den önce davet edilmiş şirket varsa (plan satırı yok, ücretsiz sınırda) `pilot` planı verilmeli. Varsa listesi yok.

## B. Sunucu yapılandırması

Bu bölümün satırları çalışan bir sunucu gerektirir. CI'ın aynı şeyi sıfırdan kurulan yığında yaptığı yerde bu yazılıdır.

- [ ] **Doğrulanamadı** (sunucu yok). `APP_ENV` üretim ve `REGISTRATION_MODE` `open` değil. Kod tarafı Hazır: Postgres ile `APP_ENV` zorunlu (`core/preflight.py` `_env_findings`), `docker-compose.prod.yml` varsayılanı `production`. Kanıt, sunucuda: `/api/v1/version` ve `/auth/registration` yanıtları.
- [ ] **Doğrulanamadı** (sunucu yok). `.env` kipi 600, git dışı ve preflight temiz: `dc run --rm --no-deps backend python -m app.core.preflight --db` çıkış 0, `FATAL` yok. CI aynı komutu atılabilir değerlerle sınar (`scripts/stack-ci.sh preflight`); gerçek `.env` için sunucuda çalıştırılmalı ([configuration.md](configuration.md)).
- [ ] **Doğrulanamadı** (sunucu yok). Kabul etmediğiniz `WARN` kalmamalı: posta göndericisi, LLM anahtarı, `SENTRY_DSN`, `TRUSTED_PROXY_COUNT=1`, `FIELD_ENCRYPTION_KEY`, `ERASURE_PSEUDONYM_SECRET` (kendi rastgele değeri, hiç değişmez), `PRIVACY_NOTICE_URL` ve `TERMS_URL` (üretimde zorunlu, açılan https bağlantısı; eksik veya bozuksa FATAL), `PLATFORM_OPERATOR_EMAILS` (iki operatör), `SUPPORT_CONTACT`. Kanıt: aynı çıktı.
- [ ] **Doğrulanamadı** (sunucu yok). `DEMO_MODE` ayarsız, `NEXT_PUBLIC_DEMO_MODE=false`, `NEXT_PUBLIC_LEGACY_DASHBOARDS=false` (derlemede). Kod tarafı Hazır: compose derleme argümanları bu değerleri verir (`docker-compose.prod.yml`), `/ceo`, `/cto` ve diğer eski ekranlar "bulunamadı" verir (`frontend/src/lib/legacy-dashboards.ts`, `frontend/src/__tests__/legacy-dashboards.test.tsx`; PR #199). Kanıt, sunucuda: `/ceo` ve `/cto` oturum açıkken "bulunamadı" gösterir.
- [ ] **Doğrulanamadı** (sunucu yok). Bellek alt sınırı: API (`backend`) en az 2,5 GB (`mem_limit: 2560m`), worker en az 2 GB (`2g`), Postgres ve Redis ile toplam yaklaşık 8,8 GB; 12 GB sunucu planlayın. Kubernetes'te backend sınırı `2560Mi`. Kod tarafı Hazır: `docker-compose.prod.yml` değerleri, `core/preflight.py` `_parser_memory_findings`. Kanıt, sunucuda: `docker inspect -f '{{.HostConfig.Memory}}'` ve preflight çıktısında `parser_memory_exceeds_container` yok ([parser-sizing.md](parser-sizing.md)).
- [ ] **Doğrulanamadı** (sunucu yok). Dışarıdan yalnızca 22, 80, 443 erişilebilir; Postgres ve Redis değil. Kod tarafı: compose'ta yalnızca Caddy port açar (`docker-compose.prod.yml`). Kanıt, sunucuda: başka makineden `nmap`.
- [ ] **Doğrulanamadı** (sunucu yok). `./scripts/smoke-test.sh --api ... --app ... --expect-commit <sha> --strict` `SMOKE TEST PASSED` ile biter. CI duman testini kendi yığınında çalıştırır (`.github/workflows/stack.yml`); gerçek sunucu için çalıştırılmalı.
- [ ] **Doğrulanamadı** (sunucu yok). `GET /api/v1/ready` beş dakika sonra `ready` demeli. Daha önce görülen kalıcı `scheduler: degraded` düzeltildi (PR #200 ve sonrası): outbox geçişi worker açıldıktan 30 sn sonra ve her 5 dakikada bir çalışır; CI "Production stack" `scheduler` aşaması nabzın yazıldığını ve kontrolün `ok` olduğunu sınar. Açılıştan sonraki ilk dakikada `degraded` beklenir (CI `edge` ve `smoke` aşamaları o anda koşar). Nabzı yalnızca zamanlayıcının işi yazar. Kanıt, sunucuda: açılıştan beş dakika sonra `smoke-test.sh --strict`.
- [x] **Hazır.** İzin verilen host ara katmanı var: `ALLOWED_HOSTS` (virgülle ayrılmış) dışındaki `Host` 400 alır; üretim ve staging'de boşsa preflight FATAL. Compose `API_DOMAIN,localhost,127.0.0.1,backend` verir. Kubernetes örnek yapılandırmasında yalnızca `localhost,127.0.0.1` var; gerçek alan adı eklenmeli. `*` değeri şu an reddedilmiyor. Kanıt: `backend/tests/test_allowed_hosts_and_db_timeouts.py`.

## C. Yedekler

- [x] **Hazır.** Yedek betiği mekaniği: `scripts/backup.sh` şifreli arşiv üretir, uzak hedefe koyar, başarı işareti yazar. Kanıt: CI "Production stack" işi `backup` aşaması (`scripts/stack-ci.sh` `phase_backup`, `.github/workflows/stack.yml`).
- [x] **Hazır.** Geri yükleme tatbikatı betiği: `scripts/restore-drill.sh` `RESULT: OK` ile biter; şirket, kullanıcı ve yüklenen dosya geri gelir (PR #197). Kanıt: CI "Production stack" işi `restore` aşaması (`scripts/stack-ci.sh` `phase_restore`).
- [x] **Hazır.** Dump, geri yükleme, migrate, sağlık mekaniği CI'da: `Migrations on Postgres` işinde "Backup and restore roundtrip" adımı. Kanıt: [ci.yml](../../.github/workflows/ci.yml), `scripts/restore-roundtrip.sh`.
- [ ] **Açık (sahip), engel.** Gece yedeği sunucuda en az üç gece çalışmadı; yedek hedefi yok (D3). En yeni uzak arşiv 24 saatten genç olmalı. Kanıt: `rclone lsl` ([runbooks/db-restore.md](runbooks/db-restore.md)).
- [ ] **Açık (sahip), engel.** Sahibin gerçek anahtarıyla sunucuda geri yükleme tatbikatı yapılmadı; gerçek veri girmeden önce `RESULT: OK` gerekir. CI yalnızca atılabilir anahtarı sınar. Kanıt: tatbikat çıktısı ve tarih.
- [ ] **Açık (sahip).** `docs/ops/staging.md` §4 adım 10'daki cron satırı artık `report-backup.sh ok|failed` çağırıyor (PR #207; yalnızca belge, sunucuda çalıştırılmadı); `OPS_REPORT_TOKEN` hâlâ verilmedi, o olmadan başarısız veya bayat yedek haber vermez. Kanıt: token verildi, cron satırı sunucuda bir kez elle çalıştırıldı.
- [ ] **Açık (sahip).** age özel anahtarı sahibin parola yöneticisinde ve sunucuda değil. Kanıt: sahibin onayı.

## D. İşletme

- [ ] **Açık (sahip, D4), engel.** Uyarı gerçekten sahibe ulaşmalı: `/api/v1/ready` bozulunca (dış izleme) ve yedek çalışmayınca (`OPS_REPORT_TOKEN` verilmiş, `scripts/report-backup.sh failed` bilerek bir kez çağrılmış, bir operatöre `[Tiphys] Yedekleme başarısız` postası gelmiş). Uygulama tarafı Hazır: `backend/app/services/operator_alerts.py`, `services/ops_watch.py`, `tests/test_operator_ops.py`. Kanıt: bilerek yapılmış deneme.
- [ ] **Doğrulanamadı** (sunucu ve posta yok). Pazartesi bülteni bir test şirketine, Pazartesi günü, zamanlayıcıdan (elle değil) e-postayla gelmeli ([runbooks/briefing-not-sent.md](runbooks/briefing-not-sent.md)). Zamanlayıcı Pazartesi 07:00 UTC'de çalışır (`backend/app/scheduler.py:908`). Kanıt: posta ve `worker` günlük satırı.
- [ ] **Açık (biz).** Pazartesi bülteni saat metni tutarsız (ekran ve belge ile zamanlayıcı saati uyuşmuyor); ayrıca düzeltiliyor. Düzelince bu satır kapanır.
- [x] **Hazır.** Kaçan bülten telafisi kodda ve testte: defter `scheduled_job_runs`, açılıştan sonra ve her 10 dakikada telafi işi. Kanıt: `backend/tests/test_schedule_catchup.py`. Sunucuda deneme (07:00-07:10 arası worker yeniden başlat, yaklaşık 11 dakikada bülten gelmeli) ayrıca **Doğrulanamadı**, sunucu yok.
- [ ] **Doğrulanamadı** (posta sağlayıcısı yok). Doğrulama, sıfırlama, şirket daveti ve pilot daveti postalarının her biri gerçek bir posta kutusuna ulaşmalı ([runbooks/login-and-email.md](runbooks/login-and-email.md)). Kanıt: gelen üç posta.
- [x] **Hazır.** Posta yokken dürüst yanıt: gönderilemeyen davet reddedilir ve oluşturulmaz; üretimde göndericisiz davetle kayıt FATAL. Kanıt: `backend/tests/test_pilot_onboarding.py`; `core/preflight.py` `_mail_findings`.
- [ ] **Doğrulanamadı** (sunucu yok). IP izin listesi acil çıkışı bir test şirketinde bir kez çalıştırılmalı ([runbooks/ip-allowlist-lockout.md](runbooks/ip-allowlist-lockout.md)). Kanıt: karar kaydı.
- [ ] **Açık (sahip).** Sahip [runbooks/](runbooks/) altındaki 13 sayfayı okuyup komutların yerini bilmeli. Sayfalar yazılı (Hazır); okunduğunun kanıtı yok.

## E. Veri ve güvenlik

- [ ] **Doğrulanamadı** (sunucu yok). Bir test şirketinin yüklemeden bültene kadar akışı sunucuda gerçek biçimli dosyayla çalışmalı. Kod tarafı Hazır: Playwright "Pilot flow" işi (`.github/workflows/e2e.yml`, `frontend/e2e/pilot-flow.spec.ts`) kodu sınar, sunucuyu değil. Kanıt: ekran görüntüleri.
- [ ] **Açık (sahip karar verir).** Yükleme analizi dakikalar sürüyor (iş zaman aşımı 600 sn, `backend/app/worker.py`). Yükleme ekranı metinleri sadeleştirildi (PR #199) ama süre kısalmadı. Müşteriye bunun söylenmesi veya sürenin kısaltılması gerekir. Koddan bakış (2026-12-23, ölçüm yok): model çağrıları sıralı (parser tanımazsa belge en çok 6 parça, ardından anlatılar); her çağrı en çok 45 sn × 2 deneme. Ekranda adım ilerlemesi yok; 3 dakikadan sonra geçen süre gösterilir. Karar: sahip.
- [ ] **Doğrulanamadı** (sunucu yok). NextAuth oturumunun çerez bayrakları (`Secure`, `HttpOnly`, `SameSite`) tarayıcıda bir kez kontrol edilmeli (denetim 1.13). Kanıt: devtools ekran görüntüsü.
- [ ] **Doğrulanamadı** (sunucu yok). API ve uygulamanın yanıt başlıkları sunucuda duman testiyle kontrol edilmeli. Kod tarafı Hazır: API CSP'si ve ön yüz nonce'lu CSP (`backend/app/middleware/security_headers.py`, `frontend/src/middleware.ts`). `CSP_REPORT_ONLY` sunucuda boş olmalı.
- [ ] **Açık (sahip).** Bir test şirketinin silinmesi istenmeli, onaylanmalı ve doğrulanmalı ([runbooks/offboard-and-erasure.md](runbooks/offboard-and-erasure.md)). Kod tarafı Hazır: `backend/tests/test_org_erasure.py`. Kanıt: kanıt kaydı.
- [ ] **Açık (sahip).** Kabul edilen açıklar sahip tarafından okunup kabul edilmeli: yükleme sınırları (zip-bomba, PDF sayfa; denetim 8.6), bağımlılık denetimi yok (8.10), veritabanı rolü (8.12), şirket verisi dışa aktarımı yok (9.3), saklama süresi (9.4). Kanıt: bu sayfada baş harf ve tarih.

## F. İlk şirket

- [ ] **Açık (sahip).** [runbooks/onboard-company.md](runbooks/onboard-company.md) şirketle birlikte yapılmalı, onlar yerine değil. Önce yukarıdaki engeller kapanmalı.
- [ ] **Açık (sahip).** Şirket şunları bilmeli: kime yazacağı (`SUPPORT_CONTACT`), yedeklerin gecelik olduğu, "bekleyen kayıt" nedir, yedi günden eski rakamların "son bilinen" yazdığı. Kod tarafı: son bilinen etiketi `frontend/src/lib/i18n/messages/tr.ts`.
