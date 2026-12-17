# Yerel pilot kipi (tek Windows dizüstü, rehberli pilot)

Bu belge mühendisler içindir. Sahibin bir sayfalık rehberi: [`PILOT-BASLATMA.md`](PILOT-BASLATMA.md).

Amaç: sahibin, kendi dizüstünde, terminal açmadan, Tiphys'i rehberli bir pilotta çalıştırabilmesi. Hosting yok, posta yok, Redis yok.

## Parçalar

| Ne | Nerede |
|---|---|
| Çift tıklanan dosyalar | `Tiphys-Baslat.cmd`, `Tiphys-Durdur.cmd`, `Tiphys-Pilot-Verisini-Sil.cmd` (depo kökü) |
| Betik | `scripts/pilot/pilot.ps1` (Windows PowerShell 5.1; UTF-8 BOM'lu; çağıran `.cmd` işlem düzeyinde `-ExecutionPolicy Bypass` verir, sistem ayarı değişmez) |
| Kip | `backend/app/core/local_pilot.py` (`LOCAL_PILOT_MODE`, `LOCAL_PILOT_BIND`) |
| Üretim güvencesi | `backend/app/core/preflight_local_pilot.py`, `backend/app/middleware/local_pilot_guard.py` |
| Pilot verisi | `<depo>\pilot-veri\` (git'e girmez): `veri\` (SQLite dosyaları, `uploads\`), `gizli.env`, `kayit\` |
| Kurulum | `<depo>\.venv-pilot`, `frontend\node_modules` (veri değildir, silinmez) |

## Kip ne yapar (yalnızca kip açıkken)

1. Kayıt davetsiz açılır (`services/registration.py`: `mode()` "open" döner).
2. Doğrulama e-postası istenmez (`services/email_verification.py: required()` False).
3. `POST /org/create` ile açılan şirket, var olan **pilot** plana yazılır (`usage_meter.grant_pilot_plan`, davetli pilot şirketleriyle aynı satır). Hiçbir planın limiti, varsayılanı, fiyatı değişmez (`tests/test_local_pilot_mode.py::test_no_plan_limit_default_or_price_changed`).

## Üretimde açılamaz

`LOCAL_PILOT_MODE=true` yalnızca şunların HEPSİ doğruysa etkindir (`local_pilot.active()`): SQLite, `APP_ENV` production/prod/staging değil, `LOCAL_PILOT_BIND` bir loopback adresi (127.0.0.0/8 ya da ::1; `localhost` gibi bir ad kabul edilmez). Aksi hâlde:

- `preflight` **FATAL** `local_pilot_unsafe` üretir ve `enforce` süreci **her ortamda** durdurur (diğer FATAL bulgular yalnızca üretimde durdurur; bu, "üretim değil" bir dizüstünde yanlışlıkla açık kalmasın diye).
- Çalışma zamanı kapalı kalır (`active()` False): kayıt davetli, doğrulama istenir, plan değişmez.
- Etkinken ara katman (`LocalPilotGuardMiddleware`) loopback olmayan her eşe 403 döner: yanlış bağlanmış bir soket bile yabancıya hizmet etmez.
- Betik uvicorn'u `--host 127.0.0.1`, ekranı `next start -H 127.0.0.1` ile başlatır.

Sınırlar (dürüstçe): `LOCAL_PILOT_BIND` bir beyandır, ağ yığınından okunmaz; ikinci kilit eş adresi denetimidir. Bir ters vekil (reverse proxy) arkasında eş adresi vekilin adresi olur; yerel pilotta vekil yoktur.

## Silme

- Şirket silme işi (7 gün sonra) artık SQLite dosyalarını da temizler: `checkpoint_data.erase_org_checkpoints_file` (LangGraph `checkpoints`/`writes`) ve `sqlite_erasure.erase_org_agent_memory_file` (`agent_memory.db`). Silme `secure_delete=ON` ile yapılır, WAL katlanır, dosya `VACUUM` edilir; boş sayfalarda isim kalmaz (`tests/test_sqlite_erasure.py` dosyayı baytlarıyla tarar). Postgres yolu zaten işlem içinde siliyordu (`erase_org_checkpoints`).
- "Bütün pilot verisini sil": `Tiphys-Pilot-Verisini-Sil.cmd`. Neyi sileceğini listeler, `SIL` yazdırır, yalnızca `<depo>\pilot-*` altındaki, işaret dosyası (`.tiphys-pilot-veri`) olan, bağlantı (junction/symlink) içermeyen klasörü siler, sonra yok olduğunu doğrular (`tests/test_pilot_wipe_script.py`).
- Denetim günlüğü (`audit_logs`): bkz. PR açıklaması. Satır kalır, e-posta/IP/gövde silinir (`org_erasure.RETAINED`, 5 yıl, "never deleted" kararı).

## Dışarı giden yollar (pilot kipinde)

Betik, derlemeden sonra kendi ortamından kullanıcının bütün değişkenlerini siler (yalnızca Windows'un gerektirdikleri kalır: PATH, SystemRoot, TEMP, ...), sonra kendi değerlerini koyar. Böylece kullanıcının `OPENAI_API_KEY`, `DATABASE_URL`, `SENTRY_DSN`, `OTEL_*`, `SMTP_*`, proxy, `REDIS_URL`, `PYTHONPATH` gibi değişkenleri arka uca ve ekrana geçmez. Çalışma klasörü `pilot-veri\veri` olduğu için `.env` yüklenmez (orada yok). Ayrıca: `LLM_DATA_MODE=off`, `LLM_ORG_MAY_RELAX=false`, `SMTP_HOST=`, `SENTRY_DSN=`, `TCMB_API_KEY=`, `OTEL_SDK_DISABLED=true`, `OUTBOX_TRANSPORT=noop`, `NEXT_TELEMETRY_DISABLED=1`.

Açıkken kalan yollar:
1. Kurulum (yalnızca ilk seferde ve paket değişince): pip/npm paket indirir (PyPI, npm kayıt defteri). Kullanıcı verisi yok.
2. Tarayıcı: `frontend/src/components/ui/lottie-player.tsx` animasyonları `https://lottie.host/...` adresinden alır (GET; veri gönderilmez, IP görünür). Ürün ekranına dokunmadım; istenirse ayrı iş.
3. Kullanıcının kendi kurduğu bağlantılar (Ayarlar/Entegrasyonlar: Slack/Teams/özel webhook, GİB, açık bankacılık, GitHub, Parasut): yalnızca sahip bir adres/anahtar girerse ve ilgili ekranı kullanırsa. Anahtarsız hiçbiri çağrılmaz.
4. Kur servisi (TCMB EVDS) anahtar ister (`TCMB_API_KEY`); anahtar temizlenir, çağrı yapılmaz. LLM `off` modunda hiçbir LLM/gömme çağrısı yapılmaz (`platform/llm_egress/policy.py`).

Ölçüm: çalışan arka uç ve ekran süreçlerinin açık TCP bağlantıları yalnızca 127.0.0.1 idi (dinleyenler 127.0.0.1:8000 ve :3000).
