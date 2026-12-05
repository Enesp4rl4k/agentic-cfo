# Demo modu: konuk girişi, örnek şirket, golden org

LinkedIn bağlantısından gelen test kullanıcıları tek tıkla bir **konuk çalışma alanı** alır (`POST /api/v1/demo/guest`).
Konuk, önceden hesaplanmış "golden" org'un (`slug=demo-golden`) kopyasıdır. Golden org şunları taşır:

- **Örnek Ticaret A.Ş.** (kurgusal): iki banka ekstresi, TL ve USD hesap, Ağustos-Kasım 2026, maaş, kira, vergi/SGK, kredi
  taksiti, tedarikçi ödemeleri, müşteri tahsilatları, POS aktarımları. Üretici `backend/app/services/demo_ornek_ekstre.py`
  (sabit tohum: aynı bitiş tarihi her seferinde aynı baytları verir; CLI: `backend/scripts/ornek_ekstre_uret.py`).
  **Golden org'a giren ekstreler çalışma tarihine göre üretilir** (son gün = o günün İstanbul takvimindeki dünü, bkz. bölüm 5).
  `demo/ornek_sirket/` içindeki dosyalar ise 30 Kasım 2026'da biten, sabit tarihli kanonik örnektir ve yalnızca
  "Örnek ekstre indir" bağlantısının kaynağıdır. Ad, IBAN ve karşı taraflar uydurmadır;
  IBAN'lar `TR00` sağlama hanesiyle yazılmıştır, hiçbir gerçek hesap olamaz.
- Ekstreler **gerçek yükleme yolundan** geçer (yükleme kapısı, worker, defter): el yazması sonuç yoktur. Nakit radarı,
  bekleyen kayıtlar ve nakit pisti sistemin kendi hesabıdır. Eksik olan eksik görünür.
- Logo Tiger 2024 örnek CSV'si (eskisi gibi) ve altı rol ajanının örnek girdileri.

Sistemin bu veriden hesapladığı değerler tarihe bağlıdır (rakamlar bitiş tarihiyle değişir). Testler saati sabitler:
2 Aralık 2026 için kasa ₺307.395,00 (1 Aralık 2026 bakiyesi; dayanak "varsayım": blokaj satırları bakiye zincirinin dışında
kalıyor), USD hesap 193.518,00 USD (TRY'ye çevrilmez, ayrı gösterilir), **4 bekleyen kayıt**: 3 provizyon/blokaj satırı
(bakiye sütunu boş, `balance_outside_chain`) ve 1 sıfır tutarlı satır (`amount_zero`). Parser değişirse test düşer, demo
sessizce değişmez.

## 1. Demo asla gerçek şirketlerin olduğu yığında çalışmaz

> **`docker-compose.demo.yml` yalnızca localhost içindir; herkese açık bir dağıtım DEĞİLDİR.** Düz HTTP çalışır, Postgres
> (5432) ve Redis (6379) portları ana makineye yayımlanır (varsayılan parola `demo-local-only`), sırlar `.env.demo.example` örnek dosyasından gelir, CORS sabittir
> (`http://localhost:3000,http://127.0.0.1:3000`) ve frontend API adresi `http://localhost:8000` olarak derlenir. İnternete
> açılan demo için **`docker-compose.demo-public.yml`** kullanılır (bölüm 8); bu dosyayı bir sunucuya koymayın.

`DEMO_MODE=true` iken `APP_ENV=production` ya da `staging` ise preflight **FATAL** verir (konuk girişi ve örnek veri,
gerçek şirketlerin imzaladığı yerde çalışmamalı). Bu bilerek böyledir. Demo için **ayrı bir yığın** kurun: kendi veritabanı,
kendi volume'leri, kendi alan adları, `APP_ENV=demo`.

- Yerel / hızlı deneme (yalnızca kendi makineniz): `docker compose -f docker-compose.demo.yml up --build -d` (APP_ENV=demo, frontend `NEXT_PUBLIC_DEMO_MODE=true`).
- Sunucuda (herkese açık): `docker-compose.demo-public.yml` + `.env.demo-public` (bölüm 8). Frontend `NEXT_PUBLIC_DEMO_MODE=true` ile
  **derleme zamanında** (`build.args`) derlenir: `NEXT_PUBLIC_*` değişkenleri tarayıcı paketine build sırasında gömülür
  (`frontend/Dockerfile`), çalışma zamanı `environment` ile değişmez. `docker-compose.demo.yml` bu değişkenleri yalnızca
  `environment` ile veriyordu, yani demo imajında banner ve örnek veri kapalı derleniyordu; iki demo compose dosyasında da
  `build.args` ile düzeltildi. Mevcut bir demo imajınız varsa `--build` ile yeniden derleyin.

`.env` (demo yığını):

```
APP_ENV=demo
DEMO_MODE=true
DEMO_COMPANY_NAME=Örnek Ticaret A.Ş.     # golden org, konuklar ve ekstrelerdeki hesap sahibi aynı ad olsun
DEMO_GUEST_TTL_HOURS=24                  # konuk çalışma alanı 24 saat sonra silinir (saatlik cron)
```

LLM anahtarı **gerekmez**: yol deterministiktir, anlatım metinleri şablon yedeğine düşer (preflight `no_llm_key` uyarısı normaldir).

## 2. Golden org'u doldur (bir kez; imaj `demo/` ve `scripts/demo_prefill.py` içermez)

Backend imajı yalnızca `app/`, `alembic/` ve iki operatör betiğini taşır; demo betiği ve örnek dosyalar imajda yoktur. Çalışan
backend konteynerine kopyalayıp orada çalıştırın (repo kökünden; `dc` = `docker compose -f <demo-compose-dosyası>`):

```bash
dc cp ./demo backend:/demo                                                    # /demo/ornek_sirket ve /demo/data/logo_tiger_2024.csv
dc cp ./backend/scripts/demo_prefill.py backend:/app/scripts/demo_prefill.py
dc exec backend python scripts/demo_prefill.py          # ~2-3 dk; idempotent: eksik parçayı tamamlar
dc exec backend python scripts/demo_prefill.py --check  # yazmaz; hazır değilse çıkış kodu 1
```

(Kopyalar kök yetkisiyle yazılır, uygulama kullanıcısı okuyabilir. `/demo` yolu kod tarafından `parents[3]` ile bulunur: imajda `/`.)

Çıktının sonunda `nakit_radari:` satırı sistemin hesabını verir (`golden_nakit_tam: True` olmalı). Betik, nakit verisi yoksa
ya da kasa bilinmiyorsa **çıkış kodu 1** verir.

Yenileme (`--force`): golden'ın işlerini, defterini ve bekleyen satırlarını siler, her şeyi baştan üretir. Ekstre tarihi
ilerlediğinde bunu kullanın (aşağıda).

## 3. Doğrulama

```bash
dc exec backend python -m app.core.preflight --db       # DEMO_MODE açıkken golden hazır değilse WARN [demo_golden_missing]
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://<api-alan-adı>/api/v1/demo/guest    # 201 beklenir
```

Golden yoksa ya da boşsa `/demo/guest` **503** döner ve hiçbir org/kullanıcı oluşturmaz (eskiden boş bir konuk org'u verirdi).
Operatör logunda `Demo konuğu verilemedi (neden=...)` satırı bu betiğe yönlendirir. Golden'da yalnızca Logo verisi varsa
(eski biçim) konuk açılır ama log `nakit radarı ekstreleri eksik` uyarısı verir: `demo_prefill.py`'yi yeniden çalıştırın.

## 4. Test kullanıcısı ne görür

1. Tek tık konuk girişi, dolu panel. **Nakit Radarı**: kasa ₺399.648,00 (varsayım olarak işaretli), 13 haftalık düzenli
   ödemeler ve vergi/SGK tahminleri, USD hesap ayrı satırda, nakit pisti 2,9 ay (uyarı seviyesi). Radarın "dahil değil"
   satırlarında "4 kayıt incelemenizi bekliyor", "Çek ve senetler" ve şirket para birimi sorusu da görünür.
2. **Bekleyen kayıtlar** ekranı: 4 gerçek soru (neden kodlarıyla). Karar kullanıcıdadır; sistem kendi başına varsayım yapmaz.
3. **Yükle** ekranında "Örnek ekstre indir": iki CSV (TL ve USD). Kendi verisini yüklemek istemeyen davetli kullanıcı bunları
   birer birer yükler (iki hesap = iki ayrı iş).
4. Konuk, kendi org'unda çalışır; başka konuğu ve golden'ı göremez. 24 saat sonra silinir.

Logo Tiger 2024 örnek analizinin satırları golden'da para birimi belirsiz olduğu için hep bekler (163 satır); bunlar konuğa
**klonlanmaz** (eskiden de klonlanmıyordu), "Bekleyen kayıtlar" yalnızca ekstre sorularını gösterir.

## 5. Bakiye bayatlaması: ekstreler çalışma tarihine göre üretilir

Radar, ekstre bakiyesini `RADAR_BALANCE_STALE_AFTER_DAYS` (varsayılan 7) günden eskiyse "bayat" sayar, "son bilinen" diye
etiketler ve nakit pistinde varsayım diye işaretler. Sabit tarihli ekstreler bu yüzden vitrinde bayatlar. Çözüm:

- **Prefill**: `demo_prefill.py` ekstreleri bellekte üretir (`ekstreleri_yukle(..., bitis=dün)`); dosya okumaz. Aynı bitiş tarihi
  aynı baytları verir (sabit tohum). Ekstre bitişten sonraki hareketleri içermez ve son satır son iş gününe düşer.
- **Otomatik yenileme**: zamanlayıcı (`demo_golden_refresh`, saatlik, yalnızca `DEMO_MODE=true`) golden'ın kanıtlı bakiyesi
  `RADAR_BALANCE_STALE_AFTER_DAYS - 3` günden (varsayılanda 4) eskiyse ekstreleri yeniden üretip yükler. Eşik radarın
  bayatlık sabitinden türer, onun altında kalır. Yenilemeden önce eski ekstreler **silinmez**: yeniler başarıyla tamamlanınca
  eskiler (satırları, bekleyen soruları, defter kayıtlarıyla) silinir; yenileme düşerse yarım yeniler geri alınır ve eski golden
  olduğu gibi kalır. Zamanlayıcı yalnızca ekstre kısmını yeniler; Logo analizi ve rol ajanları için `demo_prefill.py` gerekir.
- **Yenileme düşerse**: `/demo/guest` eski golden'ı sunmaya devam eder (asla boş org vermez), radar bakiyeyi bayat etiketiyle
  gösterir (çökmez) ve preflight `WARN [demo_golden_stale]` verir. Operatör worker logunda `Demo golden yenileme hatasi` satırını
  arar; çözülmezse `demo_prefill.py --force` çalıştırır.
- Konuklar golden'dan kopyalanır; golden o gün taze ise konuk da taze görür. Konuk ekranlarında "Örnek veri — Örnek Ticaret
  A.Ş. (kurgusal şirket)" etiketi kalıcıdır (Nakit Radarı ve Bekleyen kayıtlar) ve USD ekstresinin güven kapısını
  sistemin değil demo kurulumunun onayladığını söyler.

`demo/ornek_sirket/` ve `frontend/public/ornek-ekstre/` hâlâ 30 Kasım 2026'da biten kanonik örnektir; indirme metni bunun
sabit tarihli olduğunu söyler. Başka bir örnek dönem isterseniz:
`cd backend && python scripts/ornek_ekstre_uret.py --bitis 2027-02-28` ve çıktıyı iki klasöre de kopyalayın (testler ikisinin
birebir aynı olmasını ve üreticiyle eşleşmesini kilitler).

## 6. Bilinen sınırlar

- Bu doküman bir sunucuda baştan sona **koşturulmadı**: komutlar yerel SQLite üzerinde (`demo_prefill.py` tam koşu,
  `--check`, `--force` yolu testte) doğrulandı; `docker cp`/`exec` adımları ve demo yığınının prod compose'tan türetilmesi
  elle doğrulanmalıdır.
- Ücretsiz planın yükleme sınırı (ayda 3) yükleme kapısında uygulanır. Golden'a yazılan 2 yükleme sayaca girer; `--force` ve
  otomatik yenileme sayacı sıfırlar (golden'ın sahibi yoktur). Konuklara klon yazılırken sayaç artmaz, her konuk kendi 3 yüklemesini kullanır.
- Prefill'in Logo adımı `demo/data/logo_tiger_2024.csv` bulunamazsa 25 satırlık yedek CSV'ye düşer (logda uyarı): `/demo`
  kopyalamasını atlamayın.
- `/demo/guest` IP başına dakikada 5 ve günde 30 konukla sınırlıdır (mevcut limitleyici: Redis'te ortak; güvenilir vekil
  kurallarıyla istemci IP'si). Aşılınca düz Türkçe bir 429 döner. Vekil arkasında `TRUSTED_PROXY_CIDRS`/`TRUSTED_PROXY_COUNT`
  doğru ayarlanmazsa herkes tek IP görünür.
- 24 saatlik temizlik konuğun tüm işlerini (hangi dosya adıyla yüklenmiş olursa olsun), bekleyen satırlarını, defterini,
  kullanım sayacını ve yalnızca demo'ya ait kimlik satırlarını (`@demo.local` kullanıcı ve konuk org'u) siler. Kimlik satırları
  `/demo/guest`'in ürettiği, rastgele parolalı, başka kimsenin bağlanmadığı satırlardır; konuk parmak izi taşımayan bir org'a
  dokunulmaz.

## 7. Açık madde listesi (tarihsel): herkese açık demo yığını

Bu liste, yığın kurulmadan önceki eksikleri sayıyordu. **Bölüm 8 maddelerin çoğunu karşılar** (1, 2, 3, 4, 5 ve 6'nın bir kısmı: TLS, kapalı portlar, zorunlu sırlar, güvenilir vekil, derleme zamanı demo bayrağı, ayrı proje/volume/ağ). Karşılanmayanlar bölüm 8.7'de dürüstçe sayılır.

1. **TLS ve alan adı**: ters vekil (HTTPS), `NEXT_PUBLIC_API_URL` ve CORS'un gerçek alan adlarına göre ayarlanması.
2. **Postgres ve Redis portlarını kapatmak**: `5432` ve `6379` yayımı kaldırılmalı, `DEMO_POSTGRES_PASSWORD` güçlü ve gizli olmalı.
3. **Gizli anahtarlar**: JWT/oturum sırları ve diğer sırlar yerel varsayılanlarla bırakılamaz.
4. **Güvenilir vekil ayarı**: `TRUSTED_PROXY_CIDRS` ya da `TRUSTED_PROXY_COUNT`; aksi halde konuk hız sınırı vekil adresini sayar.
5. **Frontend derlemesi**: `NEXT_PUBLIC_DEMO_MODE=true` ile ayrı derleme (prod compose `false` gömer) ve ayrı proje adı/volume.
6. **Operasyon**: yedekleme/izleme, worker ve zamanlayıcı süreçlerinin çalıştığının doğrulanması (konuk temizliği ve golden
   yenilemesi zamanlayıcıdadır), `demo_golden_stale` uyarısına alarm bağlanması.
7. **Kötüye kullanım**: IP başına sınırın ötesinde (bot koruması, genel yük) bir koruma düşünülmedi.

## 8. Herkese açık demo kurulumu

> **Bu yığın birleştirilebilir ama bu maddeler kapanmadan herkese açık paylaşılmamalı.** Maddeler 8.7'dedir; özellikle (b) kapanmadan gizlilik metni "24 saat sonra her şey silinir" diye vaat etmemelidir.

Bu bölüm, LinkedIn'den gelen ziyaretçilerin kayıt olmadan konuk girebildiği internete açık demoyu anlatır. Altyapı:
`docker-compose.demo-public.yml` (kendi proje adı `aicfo-demo-public`, kendi imaj/volume/ağları), `deploy/Caddyfile.demo`,
`.env.demo-public.example`. Alan adı ve barındırma sağlayıcısı **henüz seçilmedi**: her şey değişkenlerle ayarlanır, bu PR
hiçbir şeyi dağıtmadı.

> **Bu yığın bir sunucuda baştan sona çalıştırılmadı.** `docker compose config` ile yapısı doğrulandı (sırlar eksikse
> başlamaz, portlar, ağlar, build arg'ları); imaj derlenmedi, konteyner başlatılmadı, Caddyfile makinede doğrulanmadı.
> İlk kurulumda 8.3'teki kontrolleri sırayla yapın.

### 8.1 Önkoşullar

- Bir VPS: **önerilen 4 vCPU / 8 GB RAM / 40 GB disk**, asgari 2 vCPU / 4 GB (swap ile). Servis bellek tavanları toplamı
  yaklaşık 5,5 GB'dır (backend 1,5 GB, worker 1,5 GB, Postgres 0,75 GB, bakım worker'ı 0,5 GB, migrate geçici 0,5 GB, frontend 0,4 GB,
  Redis 0,2 GB, Caddy 0,1 GB); hepsi aynı anda tavana çıkmaz ama 4 GB'ta PDF yükleme sırasında sıkışabilir. Backend tavanı
  parser kuralının (800 MB çocuk + 350 MB süreç) altına inmemelidir (preflight FATAL/WARN verir).
- Docker Engine + Compose v2 (sunucuda), git, `python3` (sır üretmek için ya da `openssl`).
- **İki DNS A kaydı** aynı sunucu IP'sine: `DEMO_DOMAIN` (frontend) ve `DEMO_API_DOMAIN` (backend API). İki ayrı ad
  gerekir: `/api/auth/*` frontend'in (NextAuth), `/api/v1/*` backend'indir; tek ad + yol yönlendirmesi girişi bozar (üretimle aynı).
- Sunucuda **80 ve 443 (tcp, 443/udp HTTP/3)** gelen trafiğe açık (bulut güvenlik grubu ve `ufw`). Başka hiçbir port açılmaz.
  Sertifika alınması için DNS yayılmış olmalıdır (Let's Encrypt hız sınırları var; sık sık `down -v` yapmayın, `caddy_data`
  sertifikaları tutar).
- Aynı sunucuda üretim yığını olmamalı; olsa bile bu yığın ayrı ad/volume/ağ/imaj kullanır, ama 80/443'ü ikisi birden alamaz.

### 8.2 Kurulum (komutlar)

```bash
git clone <depo-adresi> && cd agentic-cfo
cp .env.demo-public.example .env.demo-public
# Sırları ayrı ayrı üretip dosyaya yazın (her biri farklı olsun; çıktıyı kayda geçirmeyin):
python3 -c "import secrets; print(secrets.token_hex(32))"      # POSTGRES_PASSWORD, BACKEND_SECRET_KEY, NEXTAUTH_SECRET, ERASURE_PSEUDONYM_SECRET için dörder kez
nano .env.demo-public                                           # DEMO_DOMAIN, DEMO_API_DOMAIN, ACME_EMAIL ve sırlar; SMTP_* EKLEMEYİN
chmod 600 .env.demo-public

dc() { docker compose -f docker-compose.demo-public.yml --env-file .env.demo-public "$@"; }
dc config -q                                                    # eksik zorunlu değişken varsa burada hata verir
dc run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile   # Caddyfile.demo sözdizimi
dc up -d --build                                                # migrate -> backend -> worker -> caddy; derleme birkaç dakika sürer
dc ps                                                           # hepsi healthy; migrate "exited (0)" olmalı
```

Golden org'u doldurun (bölüm 2; yalnızca bir kez). `./demo` ve `demo_prefill.py` backend imajında YOK; bu yığında compose bunları depodan
backend konteynerine **salt-okunur bind mount** eder (`/demo` ve `/app/scripts/demo_prefill.py`). `dc cp` kullanılmaz: kopyalanan dosyalar
`up -d --build` konteyneri yeniden yaratınca kaybolurdu (sonra `--force` düşer, `./demo` yoksa betik sessizce 25 satırlık yedek CSV'ye
düşerdi). Mount sayesinde depo sunucuda durduğu sürece her yeniden yaratmada hazırdır; `./demo` yoksa konteyner başlamaz (sessiz yedek yok).

```bash
dc exec backend python scripts/demo_prefill.py           # ~2-3 dk
dc exec backend python scripts/demo_prefill.py --check   # hazırsa çıkış kodu 0
```

### 8.3 Doğrulama

| Ne | Komut / beklenen |
|---|---|
| Sağlık | `curl -fsS https://<DEMO_API_DOMAIN>/health` 200; `curl -fsSI https://<DEMO_DOMAIN>/` 200 ve geçerli sertifika |
| HTTP -> HTTPS | `curl -sI http://<DEMO_DOMAIN>/` 308 ile https'e yönlendirir |
| Konuk girişi | `curl -s -o /dev/null -w "%{http_code}\n" -X POST https://<DEMO_API_DOMAIN>/api/v1/demo/guest` 201 (golden hazır değilse 503). Tarayıcıda `https://<DEMO_DOMAIN>/` açıp konuk girişi yapın, panel dolu gelmeli |
| Demo banner'ı | Panelde demo banner'ı ve "Örnek veri" etiketi görünür (görünmüyorsa frontend imajı eski derlenmiştir: `dc build --no-cache frontend && dc up -d frontend`) |
| noindex | `curl -sI https://<DEMO_DOMAIN>/ \| grep -i x-robots-tag` -> `noindex, nofollow`; API adında da aynı; `curl -s https://<DEMO_DOMAIN>/robots.txt` -> `Disallow: /` |
| HSTS | `curl -sI https://<DEMO_DOMAIN>/ \| grep -i strict-transport` |
| DB/Redis dışarıdan kapalı | **Kendi bilgisayarınızdan**: `nc -zv <sunucu-ip> 5432` ve `nc -zv <sunucu-ip> 6379` reddedilmeli/zaman aşımı. Sunucuda `dc ps` çıktısında yalnızca caddy'de `0.0.0.0:80->80, 443` görünür; `ss -ltnp` yalnızca 22, 80, 443 dinlemeli |
| Preflight | `dc exec backend python -m app.core.preflight --db`: FATAL yok. **Beklenen (normal) uyarılar**: `demo_mode`, `outbox_noop` (posta bilerek kapalı), `no_llm_key` (anahtarsızsa), `no_error_tracking` (SENTRY_DSN yok), `no_field_key` (FIELD_ENCRYPTION_KEY yok), `no_operator` (PLATFORM_OPERATOR_EMAILS boş), `no_support_contact` (SUPPORT_CONTACT boş), `no_notice_url` (metin bağlantıları boşsa), `retention_dry_run`, golden doldurulmadan önce `demo_golden_missing`. `mail_required_no_sender` **beklenmez** (compose `EMAIL_VERIFICATION_REQUIRED=false` verir). Listede olmayan her uyarı yenidir: inceleyin. Not: liste kaynak koda göre yazıldı, çalışan yığında doğrulanmadı |
| Frontend -> API adı | NextAuth'un sunucu tarafı `authorize` çağrısı sunucunun kendi herkese açık API adına ulaşmasını ister: `dc exec frontend wget -qO- https://<DEMO_API_DOMAIN>/api/v1/system/health` yanıt vermeli. Yanıt yoksa konuk girişi tarayıcıda "giriş başarısız" olur: sağlayıcının hairpin NAT/DNS davranışını kontrol edin |
| Cron'lar | `dc logs worker \| grep -i "demo_guest_ttl_purge\|demo_golden_refresh"` (zamanlayıcı kayıtları; saat :25 ve :40'ta tetiklenir) |
| IP sınırı | `/demo/guest`'e art arda 6 istek: altıncı 429 dönmeli. Hepsi aynı IP'den geliyorsa ve herkes tek bucket'a düşüyorsa `TRUSTED_PROXY_COUNT=1` ve Caddy'nin `header_up X-Forwarded-For` ayarını kontrol edin |
| Posta kapalı | `dc exec backend printenv OUTBOX_TRANSPORT` -> `noop`; `printenv \| grep SMTP` boş |

### 8.4 Günlük işletme

- Günlükler: `dc logs -f --tail=100 backend worker caddy` (dönen günlük: 10 MB x 3 dosya/servis). Caddy erişim günlüğü JSON'dur;
  sorgu dizesindeki `token`, `access_token`, `refresh_token`, `code`, `state` ve `Authorization`/`Cookie` başlıkları maskelenir.
- Golden bayatladı mı: `dc exec backend python -m app.core.preflight --db` içinde `demo_golden_stale` ve worker günlüğünde
  `Demo golden yenileme hatasi`. Bunun için **alarm yoktur** (8.7); gün aşırı bakın.
- Güncelleme: `git pull && dc up -d --build` (migrate her seferinde çalışır; demo dosyaları bind mount olduğundan yeniden kopyalama gerekmez, depo sunucuda kalmalı). Geri alma: `IMAGE_TAG`'i önceki SHA'ya çevirip `dc up -d`.
- Yedek: demo verisi (konuk) geçicidir; golden `demo_prefill.py` ile yeniden üretilebilir. Yine de `postgres_data` hacmi
  `dc exec postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > yedek.sql` ile alınabilir.

### 8.5 Sıfırlama ve kaldırma

```bash
dc exec backend python scripts/demo_prefill.py --force   # golden'ı baştan üretir (konuklara dokunmaz; dosyalar bind mount'tan gelir)
dc restart backend worker worker-maintenance             # yapılandırma değişikliğinden sonra
dc down                                                  # durdurur; veri (hacimler) kalır
dc down -v                                               # TÜM demo verisini siler: yalnızca bu yığının hacimleri
                                                         # (aicfo-demo-public_*); sertifikalar da gider, yeniden alınır
```

`dc down -v` yalnızca `aicfo-demo-public_*` adlı hacimleri siler; hacim adları sabittir, başka bir yığına dokunamaz. Yine de
komutu çalıştırmadan önce `docker volume ls` ile adları kontrol edin.

### 8.6 Bu yığın neyi sağlar

TLS ve HSTS, yalnızca 80/443 yayımı, Postgres/Redis'in iç ağda olması, varsayılan parolasız (eksikse başlamayan) sırlar,
`REGISTRATION_MODE=closed` (kimse gerçek hesap açamaz), `OUTBOX_TRANSPORT=noop` (hiçbir e-posta/WhatsApp/Slack çıkışı yok),
konuk LLM bütçe tavanları (`LLM_BUDGET_GUEST_*`), güvenilir vekil (`TRUSTED_PROXY_COUNT=1`), her yanıtta
`X-Robots-Tag: noindex, nofollow`, istek gövdesi sınırları (API 12 MB, frontend 2 MB), cron'ların worker'da çalışması
(konuk TTL temizliği ve golden yenileme), kaynak tavanları ve günlük döndürme.

### 8.7 Henüz KAPSANMAYANLAR (dürüst liste)

1. **Canlı konuk sayısının toplam üst sınırı yok.** IP başına sınır (dakikada 5, günde 30) var ama hepsi toplamında bir tavan yok;
   dağıtık bir saldırı ya da viral bir gönderi Postgres'i ve diski şişirebilir (konuk 24 saat yaşar). Disk için izleme/alarm yok.
2. **Kötüye kullanım anahtarı yalnızca IP.** Oturum, cihaz ya da hesap bazlı bir sınır yok; CGNAT/ofis ağı arkasındaki gerçek
   ziyaretçiler birbirini kilitleyebilir, IP değiştiren biri sınırı aşar.
3. **Konuk, kendi org'unun OWNER'ıdır.** Briefing alıcıları belirleyebilir, entegrasyon bağlayabilir, kendi org'unda üye/davet
   oluşturabilir. `OUTBOX_TRANSPORT=noop` posta/WhatsApp/Slack/webhook çıkışını kayıt-dışı bırakır (config.py: giden mesajları
   yalnızca outbox gönderici taşır); bu şimdilik **tek önlemdir**. ERP/entegrasyon bağlantıları ve OAuth akışları ise uygulama içinde
   konuk için ayrıca engellenmiş değildir; konuğun dışarıya bağlantı denemesi mümkündür (worker `edge` ağında dışarı çıkabilir).
4. **CAPTCHA / bot koruması yok.** Konuk girişi tek bir POST'tur; otomasyon IP sınırına kadar serbesttir.
5. **`demo_golden_stale` için alarm yok.** Golden yenilemesi sessizce düşerse konuklar bayat bakiye etiketli veriyle devam eder; yalnızca
   preflight uyarısı ve worker günlüğü vardır.
6. **Caddy'de IP başına hız sınırı yok.** Resmi `caddy` imajında `rate_limit` yoktur (eklenti/özel derleme gerekir; eklenmedi).
   Genel istek seli koruması yalnızca uygulamanın kendi limitleridir. Cloudflare gibi bir kenar vekil koyarsanız `TRUSTED_PROXY_CIDRS`
   ve istemci IP başlığı yeniden ayarlanmalıdır (şu an doğrudan Caddy'ye bağlanan adres güvenilir tek IP'dir).
7. **Yedek/izleme/uptime alarmı yok**; sunucu güncellemeleri ve disk dolumu elle izlenir.
8. **Gizlilik metni ve kullanım koşulları** boşsa preflight uyarır; herkese açık bir demoda KVKK aydınlatma metni bağlantısı
   (`PRIVACY_NOTICE_URL`, `TERMS_URL`) hukuken sahibinin kararıdır.
9. **Çalıştırılmadı:** imaj derlemesi, `caddy validate`, golden doldurma ve konuk girişi bir sunucuda denenmedi (8.3'e bakın).
   Özellikle `REGISTRATION_MODE=closed` iken konuk akışının (`/demo/guest` kayıt modunu okumaz) sorunsuz olduğunu ilk kurulumda doğrulayın.

**Yayın öncesi inceleme bulguları (herkese açık paylaşımdan önce sahibin görmesi gerekenler):**

- (a) Toplam konuk sayısına tavan yok ve yükleme hacmi (`uploads_data`) için kota yok; veri kaynağı dosyaları konuk temizliğinde hiç silinmez, disk zamanla dolar.
- (b) Konuk temizliği, org'a bağlı başka tablolarda satır bırakır: bağlayıcı bağlantıları (konuğun yazdığı jetonlar dahil), LLM çağrı günlükleri,
  bildirimler, uyarı tercihleri, outbox satırları, davetler. Bu giderilene kadar gizlilik metni **"24 saat sonra her şey silinir" vaadini
  VERMEMELİDİR**; konuklara gerçek bir jeton/parola yazmamaları söylenmelidir.
- (c) Canlı güncellemeler (SSE) süreç başına 50 bağlantıyla sınırlıdır ve tek bir konuk hepsini tüketebilir (diğer ziyaretçiler canlı güncelleme alamaz).
- (d) Konuk OWNER, sunucunun herkese açık URL'leri çekmesini ya da kendi jetonlarıyla entegrasyonları çağırmasını sağlayabilir (giden istek koruması
  özel ve metadata adreslerini engeller, ama genel adresler serbesttir).
- (e) Org silme bekleme süresi (7 gün), konuk ömründen (24 saat) **uzun kalmalıdır**: klonlanan işler golden dosyalarını paylaşır; süre kısaltılırsa
  konuk silinirken golden'ın dosyaları da gidebilir. Bu iki ayarı birlikte değiştirin.
- (f) Kenarda IP başına hız sınırı ve CAPTCHA yok (yukarıda 4 ve 6).

### 8.8 Sahibin vermesi gereken kararlar

1. **Alan adı**: `DEMO_DOMAIN` ve `DEMO_API_DOMAIN` (iki ad) ve DNS erişimi.
2. **Barındırma**: sağlayıcı ve sunucu boyutu (8.1), ayrıca arkasına Cloudflare gibi bir kenar vekil konup konmayacağı (hız sınırı için
   en kolay yol, ama IP güvenilir vekil ayarını değiştirir).
3. **Toplam canlı konuk üst sınırı**: kaç eşzamanlı/günlük konuk, aşıldığında ne gösterilsin ("demo şu an dolu").
4. **Konuklar davet edebilsin mi**: şimdilik hayır (posta kapalı). Açılacaksa alıcı kısıtı ya da konuk rolünün OWNER yerine daha dar bir rol
   olması gerekir (uygulama kodu değişikliği).
5. **LLM kullanılacak mı** ve günlük/aylık token bütçeleri (varsayılan örnekler `.env.demo-public.example` içinde; anahtarsız demo maliyetsizdir).
6. **Gizlilik/KVKK metni** bağlantıları ve konuk verisinin 24 saat saklanmasının kabulü.
7. **CAPTCHA** (ör. Turnstile) eklensin mi; uygulama kodu ister.
8. **Alarm**: golden bayatlığı, disk, uptime için hangi kanal.
