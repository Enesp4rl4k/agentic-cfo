# Herkese açık demo: Oracle Cloud "Always Free" ARM sunucuda ilk kurulum

Bu belge, `docker-compose.demo-public.yml` yığınını **Oracle Cloud Always Free Ampere A1 (aarch64, Ubuntu 24.04)** sunucusuna,
önünde **Cloudflare** ile kuracak kişi içindir (SSH ile komut çalıştıran operatör). Yığının kendisi ve genel açıklamalar
`docs/ops/demo-modu.md` bölüm 8'dedir; burası yalnızca "sıfırdan, sırayla" yoludur.

> **DÜRÜST UYARI: bu yığın hiçbir gerçek sunucuda hiç çalıştırılmadı.** Bu belgedeki HER adım yazıldığı sırada çalıştırılmamıştır
> (depo tarafında Docker, ARM ve ağ erişimi yoktu). Her adımın başındaki **[ÇALIŞTIRILMADI]** etiketi bunu hatırlatır. İlk
> çalıştıran siz olacaksınız: bir adım beklenen çıktıyı vermezse devam etmeyin, çıktıyı kaydedip nedenini bulun. ARM uyumluluk
> denetimi (hangi paketler derlenir) `docs/ops/demo-modu.md` bölüm 8.9'dadır; o da paket meta verisinden yapılmış bir okumadır,
> gerçek bir arm64 derlemesi değildir.

Kısaltma: aşağıda `dc` her yerde şu kısayoldur (kabuk oturumuna her girişte bir kez tanımlayın, bkz. adım 9):

```bash
dc() { docker compose -f docker-compose.demo-public.yml --env-file .env.demo-public "$@"; }
```

## 0. Başlamadan önce karar verilecekler

1. **İki alan adı, AYNI seviyede olmalı.** Örn. `demo.alanadi.com` (frontend) ve `demo-api.alanadi.com` (API). `api.demo.alanadi.com`
   gibi **iki seviyeli** bir ad KULLANMAYIN: Cloudflare'in ücretsiz Universal SSL sertifikası yalnızca `alanadi.com` ve
   `*.alanadi.com` kapsar; `*.demo.alanadi.com` kapsanmaz (ücretli sertifika gerekir) ve tarayıcıda sertifika hatası görürsünüz.
2. **Cloudflare hesabı ve alan adının Cloudflare'de olması** (nameserver'lar Cloudflare'e çevrilmiş).
3. **Oracle'ın boşta kalan sunucu politikası.** Always Free sunucular, uzun süre (Oracle belgelerinde 7 gün) düşük CPU/ağ/bellek
   kullanımında kalırsa **Oracle tarafından durdurulabilir/geri alınabilir**. Demo gün boyu boşta kalabilir; "Pay As You Go"
   hesaba yükseltmek (Always Free kaynaklar ücretsiz kalır) bu riski kaldırır. Güncel koşulları Oracle belgesinden kontrol edin.
4. **A1 kapasitesi:** bazı bölgelerde "Out of capacity for shape VM.Standard.A1.Flex" hatası sık görülür; tekrar deneyin ya da
   başka bir erişilebilirlik alanı seçin. Önerilen boyut: **4 OCPU / 24 GB RAM, 100-200 GB önyükleme diski** (ücretsiz sınır içinde).

## 1. Sunucuyu oluşturma (Oracle konsolu)  [ÇALIŞTIRILMADI]

1. Compute > Instances > Create instance. Image: **Canonical Ubuntu 24.04** (aarch64 / ARM). Shape: **VM.Standard.A1.Flex**, 4 OCPU, 24 GB.
2. SSH anahtarınızı yükleyin (parola ile giriş yok). Önyükleme diski en az 100 GB.
3. Oluşunca **genel IP**'yi not edin. Ephemeral IP, sunucu silinmedikçe kalır; yine de Networking > Reserved public IPs ile **sabit IP**
   alıp sunucuya bağlamanız önerilir.
4. **IPv6 kullanmayın:** VCN'e IPv6 atamayın ve DNS'e **AAAA kaydı eklemeyin**. Docker, IPv6 bağlantılarında
   kaynak adresi gizleyen bir ara süreç (docker-proxy) kullanabilir; istemci IP'si (hız sınırı) bozulur.

## 2. Güvenlik duvarı, KATMAN 1: VCN güvenlik listesi (Oracle konsolu)  [ÇALIŞTIRILMADI]

Oracle varsayılan olarak yalnızca 22'yi açar. Networking > Virtual Cloud Networks > (VCN'iniz) > Subnets > (alt ağ) >
**Security Lists** > Default Security List > **Add Ingress Rules**:

| Source CIDR | IP Protocol | Destination Port | Not |
|---|---|---|---|
| `0.0.0.0/0` | TCP | `80` | HTTP (Let's Encrypt doğrulaması ve https'e yönlendirme) |
| `0.0.0.0/0` | TCP | `443` | HTTPS |
| `0.0.0.0/0` | UDP | `443` | HTTP/3 (Cloudflare orijine HTTP/3 ile bağlanmaz; doğrudan modda işe yarar; isterseniz atlayın) |

22'yi mümkünse yalnızca kendi IP'nize kısıtlayın. Başka hiçbir port açmayın (5432 ve 6379 zaten yayımlanmaz).
(İleri adım, isteğe bağlı: Cloudflare turuncu buluta geçtikten SONRA 80/443 kaynağını yalnızca Cloudflare aralıklarıyla sınırlamak;
`docs/ops/demo-modu.md` 8.10'a bakın. Sertifika ilk alınırken `0.0.0.0/0` gerekir.)

## 3. Güvenlik duvarı, KATMAN 2: sunucunun kendi iptables'ı (SSH ile)  [ÇALIŞTIRILMADI]

**Neden:** Oracle'ın Ubuntu imajları, `/etc/iptables/rules.v4` içinde 22 dışındaki gelen trafiği `REJECT` eden kurallarla gelir.
VCN'i açmak tek başına yetmeyebilir. **Docker'dan ÖNCE yapın** (Docker kurulduktan sonra `netfilter-persistent reload`
Docker'ın kendi kurallarını silip konteyner ağını bozar; aşağıda `reload` bilerek kullanılmıyor).

Not: Docker'ın yayımladığı portlar normalde `INPUT` zincirinden değil `FORWARD`/DNAT yolundan geçer; bu yüzden bu kurallar
bazı kurulumlarda gereksiz çıkabilir. Oracle imajlarında standart ve zararsız olduğu için yine de ekleyin, sonra dışarıdan
doğrulayın (adım 14).

```bash
sudo iptables -L INPUT -n --line-numbers          # REJECT satırının numarasına bakın (genelde 5 ya da 6)
# 1) Çalışan kurallara ekle (REJECT satırının ÖNÜNE):
POS=$(sudo iptables -L INPUT --line-numbers -n | awk '/REJECT/ {print $1; exit}')
echo "REJECT satırı: $POS"                         # boşsa DURUN: bu imajda kural düzeni farklı
sudo iptables -I INPUT "$POS" -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -j ACCEPT
sudo iptables -I INPUT "$POS" -p udp --dport 443 -m conntrack --ctstate NEW -j ACCEPT
# 2) Kalıcı yap (yeniden başlatmada kaybolmasın): dosyayı yedekleyip aynı iki kuralı REJECT satırından önce ekleyin
sudo cp /etc/iptables/rules.v4 /etc/iptables/rules.v4.bak
sudo sed -i '0,/^-A INPUT -j REJECT/s//-A INPUT -p tcp -m multiport --dports 80,443 -m conntrack --ctstate NEW -j ACCEPT\n-A INPUT -p udp -m udp --dport 443 -m conntrack --ctstate NEW -j ACCEPT\n&/' /etc/iptables/rules.v4
sudo grep -n -B1 -A1 'dports 80,443' /etc/iptables/rules.v4    # iki yeni satır REJECT'ten ÖNCE olmalı
sudo iptables -L INPUT -n --line-numbers                       # 80/443 ACCEPT satırları REJECT'ten önce
```

`rules.v4` içinde REJECT satırı `-A INPUT -j REJECT --reject-with icmp-host-prohibited` biçimindedir; yukarıdaki `sed` onu
bulamazsa dosya değişmez, `grep` satırı göstermez: o zaman dosyayı elle düzenleyin (`sudo nano /etc/iptables/rules.v4`).
`ufw` bu imajda kapalıdır; açmayın (Docker ile iç içe geçince kural karışır).

## 4. Temel paketler, swap, saat  [ÇALIŞTIRILMADI]

```bash
sudo apt-get update && sudo apt-get -y upgrade
sudo apt-get install -y git curl ca-certificates openssl python3 unzip
sudo timedatectl set-timezone Europe/Istanbul     # günlükler ve cron saatleri için; uygulama kendi saatini ayrıca yönetir

# Swap (4 GB): derleme sırasında bellek sıkışırsa OOM-killer yerine yavaşlar
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
echo 'vm.swappiness=10' | sudo tee /etc/sysctl.d/99-swappiness.conf && sudo sysctl --system > /dev/null
free -h                                            # Swap: 4.0Gi görünmeli
```

## 5. Docker Engine + Compose eklentisi (arm64, Ubuntu 24.04)  [ÇALIŞTIRILMADI]

Docker'ın resmî apt deposundan (Ubuntu'nun kendi `docker.io` paketini değil):

```bash
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
exit        # oturumu kapatıp yeniden SSH ile girin (docker grubu için)
```

Yeniden girince doğrulayın:

```bash
dpkg --print-architecture            # arm64
docker version --format '{{.Server.Os}}/{{.Server.Arch}}'     # linux/arm64
docker compose version               # Docker Compose version v2.x
sudo systemctl is-enabled docker     # enabled (yeniden başlatmada kalkar; compose'taki restart: unless-stopped konteynerleri geri getirir)
docker run --rm hello-world          # arm64 imajı çekilip çalışmalı
```

Kullanılan taban imajların arm64 sürümü olmalıdır (`pgvector/pgvector:pg16`, `redis:7-alpine`, `caddy:2.8-alpine`,
`python:3.12-slim`, `node:20-alpine`); bu belge yazılırken manifestleri **kontrol edilemedi**. Şunu çalıştırıp çıktıda `arm64` arayın:
`for i in pgvector/pgvector:pg16 redis:7-alpine caddy:2.8-alpine python:3.12-slim node:20-alpine; do echo "$i: $(docker manifest inspect $i | grep -c arm64)"; done`
(0 görünen imaj arm64 vermiyor demektir: durun, `demo-modu.md` 8.9'a bakın.)

## 6. Depoyu indirme  [ÇALIŞTIRILMADI]

```bash
cd ~ && git clone https://github.com/Enesp4rl4k/agentic-cfo.git && cd agentic-cfo
git log -1 --format='%h %s'          # beklediğiniz sürüm mü?
```

Depo özelse: sunucuda `ssh-keygen -t ed25519 -f ~/.ssh/demo_deploy -N ''`, `cat ~/.ssh/demo_deploy.pub` çıktısını GitHub'da
depoda Settings > Deploy keys'e **salt-okunur** olarak ekleyin ve `GIT_SSH_COMMAND='ssh -i ~/.ssh/demo_deploy' git clone git@github.com:Enesp4rl4k/agentic-cfo.git`
ile klonlayın. Kişisel erişim jetonunu sunucuya koymayın.

## 7. Sırlar ve `.env.demo-public`  [ÇALIŞTIRILMADI]

```bash
cp .env.demo-public.example .env.demo-public && chmod 600 .env.demo-public
# Dört sırrı AYRI rastgele değerlerle doldurur; değerler ekrana yazılmaz:
for k in POSTGRES_PASSWORD BACKEND_SECRET_KEY NEXTAUTH_SECRET ERASURE_PSEUDONYM_SECRET; do
  sed -i "s|^$k=.*|$k=$(openssl rand -hex 32)|" .env.demo-public
done
nano .env.demo-public     # DEMO_DOMAIN, DEMO_API_DOMAIN, ACME_EMAIL, CLOUDFLARE_PROXY=on; SMTP_* EKLEMEYİN
grep -c '=$' .env.demo-public   # bilgi: hâlâ boş kalan satır sayısı (zorunlular boşsa up başlamaz)
```

- `CLOUDFLARE_PROXY=on` yazın. `on` doğrudan (gri bulut) trafikte de güvenlidir; Cloudflare dışından gelen bağlantıda başlık yok sayılır.
- **`.env.demo-public` dosyasının bir kopyasını sunucu dışında saklayın** (parola yöneticisi). Özellikle `ERASURE_PSEUDONYM_SECRET`
  bir kez ayarlanır, sonra ASLA değiştirilmez. `POSTGRES_PASSWORD`'ı ilk `up`'tan SONRA değiştirmek veritabanı parolasını değiştirmez
  (hacim kalır); ilk `up`'tan önce kesinleştirin.
- `OPENAI_API_KEY` eklemeyin (anahtarsız demo maliyetsizdir). `IMAGE_TAG`'i adım 9'da ayarlayacaksınız.
- Gizlilik/koşullar bağlantıları hazırsa `PRIVACY_NOTICE_URL` ve `TERMS_URL` satırlarını açın. Taslak metin:
  `docs/legal/demo-aydinlatma-taslak.md` (hukukçu onayı olmadan YAYINLANMAZ).

## 8. DNS ve Cloudflare: işlem sırası  [ÇALIŞTIRILMADI]

Sıra önemlidir (yanlış sırada redirect döngüsü ya da sertifika hatası çıkar):

1. Cloudflare > DNS > Records: **iki A kaydı**, ikisi de sunucunun genel IP'sine: `demo` ve `demo-api` (kendi adlarınız). **Proxy durumu: DNS only (GRİ bulut).** AAAA kaydı yok.
2. Cloudflare > SSL/TLS > Overview: şifreleme modu **Full (strict)**. (Flexible/Full seçili kalırsa Caddy'nin https yönlendirmesiyle döngü olur.)
3. SSL/TLS > Edge Certificates: "Always Use HTTPS" açık olabilir; "Automatic HTTPS Rewrites" fark etmez.
4. DNS yayıldı mı: `dig +short demo.alanadi.com` sunucunun IP'sini vermeli (kendi bilgisayarınızdan).
5. Sunucuda adım 9-10'u yapın; Caddy Let's Encrypt sertifikalarını **gri bulutla doğrudan** alır (HTTP-01; en basit ve güvenilir yol).
6. İki sertifika da alınınca (adım 10 doğrulaması), DNS kayıtlarını **turuncu buluta (Proxied)** çevirin.
7. `docs/ops/demo-modu.md` 8.10'daki önbellek, rate limiting ve diğer ayarları yapın.

Yenileme (60 günde bir otomatik): Caddy HTTP-01'i bu kez Cloudflare vekili üzerinden dener; bu genellikle çalışır (Cloudflare,
`/.well-known/acme-challenge/` isteklerini yönlendirme/önbellek kurallarından muaf tutar) ama **bu kurulumda denenmedi**. Yenileme
başarısız olursa `scripts/demo-watch.sh` `cert_*` kontrolü sertifikanın bitmesine 14 gün kala uyarır; çözüm: DNS'i bir süre griye
çevirip `dc restart caddy`.

## 9. Yığını başlatma  [ÇALIŞTIRILMADI]

```bash
cd ~/agentic-cfo
grep -q 'dc()' ~/.bashrc || echo 'dc() { docker compose -f ~/agentic-cfo/docker-compose.demo-public.yml --env-file ~/agentic-cfo/.env.demo-public "$@"; }' >> ~/.bashrc
dc() { docker compose -f docker-compose.demo-public.yml --env-file .env.demo-public "$@"; }   # bu oturum için

sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=$(git rev-parse --short HEAD)|" .env.demo-public        # geri alma için imaj etiketi
dc config -q && echo "compose yapısı tamam"                   # zorunlu değişken eksikse burada hata verir
dc run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile      # beklenen: "Valid configuration"
```

`caddy validate` hata verirse (özellikle `client-ip.caddy` içe aktarması ya da `trusted_proxies` satırı) DURUN: Caddyfile
bu depoda hiçbir zaman gerçek bir Caddy ile doğrulanmadı. Hata metnini kaydedin, `deploy/caddy/client-ip-on.caddy` ve
`deploy/Caddyfile.demo` dosyalarını ona göre düzeltin.

```bash
dc up -d --build 2>&1 | tee ~/ilk-build.log
```

**Süre ve bellek uyarıları (ARM, ilk derleme):**

- Backend imajı: bilimsel yığın (numpy, scipy, scikit-learn, pandas, statsmodels), pymupdf, weasyprint vb. Tekerlekler (wheel)
  arm64 için varsa indirilir (birkaç dakika); **arm64 tekerleği olmayan paket kaynaktan derlenir** (30 dakikadan saatlere kadar
  ve GB'larca bellek). Hangi paketlerin risk taşıdığı: `docs/ops/demo-modu.md` 8.9. Beklenen toplam: **15-40 dakika** ilk seferde.
- Frontend imajı: `next build` 2-4 GB bellek kullanabilir; swap (adım 4) bunun için.
- Derleme sürerken SSH oturumu kopabilir: `tmux` ya da `nohup` içinde çalıştırın. Yarıda kesmeyin; kesilirse aynı komutu tekrarlayın (katmanlar önbellekte kalır).
- Bu sırada Postgres/Redis/migrate hızlıca kalkar; `backend` sağlıklı olana kadar worker/caddy beklenir (`depends_on`).

```bash
dc ps                                # migrate: Exited (0); diğerleri (healthy)
dc logs --tail=50 migrate backend    # alembic hatası var mı
dc logs --tail=30 caddy              # "certificate obtained successfully" iki ad için
```

Caddy sertifika alamıyorsa (günlükte `acme` hataları): DNS hâlâ turuncu mu? VCN/iptables 80 açık mı? DNS yayıldı mı?
Let's Encrypt hız sınırları var; denemeleri sıklaştırmayın (`caddy_data` hacmi sertifikaları saklar, `dc down -v` onları siler).

## 10. Golden verisini doldurma  [ÇALIŞTIRILMADI]

```bash
dc exec backend python scripts/demo_prefill.py           # ~2-3 dk (ARM'de daha uzun olabilir)
dc exec backend python scripts/demo_prefill.py --check ; echo "çıkış kodu: $?"   # 0 olmalı
```

Bu olmadan `/demo/guest` 503 verir. Hata olursa `dc logs --tail=100 backend`.

## 11. Doğrulama kontrol listesi (`demo-modu.md` 8.3 + yeni kalemler)  [ÇALIŞTIRILMADI]

Her satırı işaretleyin; beklenenden farklıysa bir sonrakine geçmeyin. `API` = `DEMO_API_DOMAIN`, `APP` = `DEMO_DOMAIN`.
Önce **gri bulutta** (adım 8.5), sonra **turuncu buluta** geçtikten sonra yeniden (adım 8.6) yapın; farklar belirtilmiştir.

- [ ] **Sağlık (API):** `curl -fsS https://API/health` -> `{"status":"ok"}` (200).
- [ ] **Sağlık (frontend):** `curl -fsSI https://APP/ | head -1` -> `HTTP/2 200` (ya da yönlendirme sonrası 200); geçerli sertifika (curl `-f` hata vermez).
- [ ] **HTTP -> HTTPS:** `curl -sI http://APP/ | head -2` -> `308` ve `location: https://APP/`.
- [ ] **Konuk girişi (API):** `curl -s -o /dev/null -w "%{http_code}\n" -X POST https://API/api/v1/demo/guest` -> `201` (golden hazır değilse 503).
- [ ] **Konuk girişi (tarayıcı):** `https://APP/` açın, konuk girişi yapın: panel dolu gelir; demo bandı ve "Örnek veri" etiketi görünür.
  Görünmüyorsa frontend eski derlenmiştir: `dc build --no-cache frontend && dc up -d frontend`.
- [ ] **noindex:** `curl -sI https://APP/ | grep -i x-robots-tag` -> `noindex, nofollow` (API adında da); `curl -s https://APP/robots.txt` -> `Disallow: /`.
- [ ] **HSTS:** `curl -sI https://APP/ | grep -i strict-transport` -> `max-age=31536000`.
- [ ] **DB/Redis dışarıdan kapalı:** KENDİ bilgisayarınızdan `nc -zv <sunucu-ip> 5432` ve `6379` -> reddedilir/zaman aşımı. Sunucuda `ss -ltnp` yalnızca 22, 80, 443 dinler.
- [ ] **Preflight:** `dc exec backend python -m app.core.preflight --db` -> FATAL yok, son satır `PREFLIGHT ok`. Beklenen (normal) uyarılar için `demo-modu.md` 8.3.
- [ ] **Frontend -> API adı:** `dc exec frontend wget -qO- https://API/api/v1/system/health` yanıt verir (hairpin NAT/DNS). Yanıt yoksa konuk girişi tarayıcıda "giriş başarısız" olur.
- [ ] **Cron'lar:** `dc logs worker | grep -i "demo_guest_ttl_purge\|demo_golden_refresh"` zamanlayıcı kayıtlarını gösterir (:25 ve :40).
- [ ] **IP sınırı:** `for i in 1 2 3 4 5 6; do curl -s -o /dev/null -w "%{http_code} " -X POST https://API/api/v1/demo/guest; done; echo` -> `201 201 201 201 201 429`.
- [ ] **İstemci IP'si doğru mu (Cloudflare modu, turuncu bulutta):** (a) aynı komutu **farklı bir ağdan** (telefon, mobil veri) çalıştırın: ilk istek `201` olmalı
  (kovalar kişi başı; hepsi aynı kovaya düşüyorsa 429 görürsünüz: `CLOUDFLARE_PROXY=on` mu, `dc restart caddy` yapıldı mı?).
  (b) `dc logs --tail=5 caddy | grep -o '"remote_ip":"[^"]*"\|"client_ip":"[^"]*"'`: `remote_ip` Cloudflare adresi, `client_ip` sizin genel IP'niz olmalı.
- [ ] **Orijine doğrudan bağlanan sahte başlık yoksayılır:** `curl -s -o /dev/null -w "%{http_code}\n" --resolve API:443:<sunucu-ip> -H 'CF-Connecting-IP: 1.2.3.4' -X POST https://API/api/v1/demo/guest`
  (Cloudflare'i atlayarak; gri bulutta ya da `--resolve` ile). Altı kez tekrarlayınca 429 gelir, `1.2.3.4` ile kovayı **değiştiremezsiniz**. Caddy günlüğünde `client_ip` sizin IP'nizdir.
- [ ] **Posta kapalı:** `dc exec backend printenv OUTBOX_TRANSPORT` -> `noop`; `dc exec backend printenv | grep -c SMTP` -> `0`.
- [ ] **SSE/WebSocket (turuncu bulutta):** konuk girişiyle bir analiz başlatın / sohbet açın; canlı güncelleme ilerlemeli, 100 sn'lik sessizlikte bağlantı kopmamalı. (Bkz. `demo-modu.md` 8.10.)
- [ ] **Önbellek:** `curl -sI https://API/api/v1/system/health | grep -i 'cf-cache-status'` -> `DYNAMIC` ya da `BYPASS` (asla `HIT`).
- [ ] **Bellek:** `docker stats --no-stream` toplamı RAM'in altında; `free -h` swap'ın şişmediğini gösterir.

## 12. İzleme: `scripts/demo-watch.sh` cron'u  [ÇALIŞTIRILMADI]

```bash
cd ~/agentic-cfo
chmod +x scripts/demo-watch.sh
scripts/demo-watch.sh --dry-run | tail -3            # betiğin kendisi çalışıyor mu (Docker gerektirmez); SUMMARY crit=0 warn=0
scripts/demo-watch.sh                                # GERÇEK kontrol; her kontrol için bir satır, son satır SUMMARY
echo "çıkış kodu: $?"                                # 0 = kritik yok, 2 = kritik var
# İsteğe bağlı uyarı kanalı (genel webhook; Slack/Discord/Mattermost/ntfy-uyumlu JSON). Ayrı dosya, yalnızca bu betik okur:
printf 'ALERT_WEBHOOK_URL=%s\n' 'https://...webhook-adresiniz...' > .env.demo-watch && chmod 600 .env.demo-watch
( crontab -l 2>/dev/null; cat <<'CRON'
*/5 * * * * flock -n /tmp/demo-watch.lock $HOME/agentic-cfo/scripts/demo-watch.sh --fast >/dev/null 2>&1
50 * * * *  flock -n /tmp/demo-watch.lock $HOME/agentic-cfo/scripts/demo-watch.sh >/dev/null 2>&1
CRON
) | crontab -
crontab -l
tail -5 ~/demo-watch.log                              # boyut sınırlı günlük (1 MiB aşınca son 1000 satıra kısalır)
```

İzlenenler: disk (`/` ve Docker dizini, %80 uyarı / %90 kritik), her konteynerin sağlığı, `https://API/health` ve frontend 200,
orijin sertifikasının bitişi (14 gün uyarı), golden tazeliği (saatlik tam kontrol), Cloudflare aralık listesi farkı.
**İzlemenin kendisi bu sunucu çökerse susar:** dışarıdan bir uptime hizmeti (ücretsiz katmanlı herhangi biri) ekleyin; bu repoda yok.

## 13. Güncelleme ve geri alma  [ÇALIŞTIRILMADI]

Güncelleme (her seferinde imaj etiketi yeni SHA olur; eski imaj yerelde kalır, geri alma buna dayanır):

```bash
cd ~/agentic-cfo
dc exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/yedek-$(date +%F-%H%M).sql   # göç öncesi yedek (golden yeniden üretilebilir; konuklar geçici)
git pull --ff-only
sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=$(git rev-parse --short HEAD)|" .env.demo-public
dc up -d --build                    # migrate her seferinde çalışır
dc ps && scripts/demo-watch.sh
```

Geri alma:

```bash
git log --oneline -5                # önceki SHA'yı seçin
git checkout <önceki-sha>           # sunucuda salt-okunur çalışıyoruz; sonra: git switch master (ya da main) ile dönülür
sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=<önceki-sha>|" .env.demo-public
dc up -d --no-build                 # önceki SHA'nın imajı yerelde varsa saniyeler; yoksa --no-build'i kaldırıp derletin
```

**Dikkat:** veritabanı göçleri (alembic) yalnızca ileri gider; geri alma kodu eski sürüme çevirir ama şemayı geri almaz. Göç içeren
bir güncellemeden geri dönüş şema uyumsuzluğu yaratabilir (preflight `SCHEMA ahead` verir). Gerekirse yedekten dönün
(`dc down`, `docker volume rm aicfo-demo-public_postgres_data`, `dc up -d postgres`, `dc exec -T postgres psql ... < yedek.sql`) ya da
demo verisi geçici olduğundan hacmi silip golden'ı yeniden üretin. Bu yol denenmedi.

## 14. Sunucu dışından son kontrol  [ÇALIŞTIRILMADI]

Kendi bilgisayarınızdan (sunucudan değil): `curl -sI https://APP/`, `nc -zv <sunucu-ip> 80 443` (açık),
`nc -zv <sunucu-ip> 5432 6379` (kapalı). İptables adımı gereksizse bile 80/443 açık görünür; kapalı görünüyorsa adım 2-3'ü tekrar kontrol edin.

## 15. Konukları silme  [ÇALIŞTIRILMADI]

Konuklar 24 saat sonra saatlik cron (:25) ile zaten silinir (`DEMO_GUEST_TTL_HOURS`). **Hemen hepsini silmek** için aynı kodu TTL=0 ile çalıştırın
(şirket silmenin kendisidir: org satırları, yüklenen dosyalar, önbellek; golden'a ve gerçek şirketlere dokunmaz):

```bash
dc exec -T backend python - <<'PY'
import asyncio
from app.database import engine, get_session_factory
from app.scheduler import _purge_expired_guests

async def main() -> None:
    async with get_session_factory(engine())() as db:
        print("silinen konuk sayısı:", await _purge_expired_guests(db, ttl_hours=0))

asyncio.run(main())
PY
```

Tüm demo verisini (golden dahil) silmek: `dc down -v` (yalnızca `aicfo-demo-public_*` hacimleri; sertifikalar da gider, yeniden alınır),
sonra adım 9-10.

## 16. Demoyu hızla çevrimdışı alma  [ÇALIŞTIRILMADI]

Hızlıdan yavaşa; hepsi geri alınabilir:

1. **Cloudflare (saniyeler):** Security > WAF > Custom rules > yeni kural: `(http.host in {"APP" "API"})` -> **Block**. Silinince site döner. (DNS kayıtlarını silmek ya da "Pause Cloudflare" yapmak orijin IP'yi açığa çıkarır: yapmayın.)
2. **Sunucuda (10 sn):** `cd ~/agentic-cfo && dc stop caddy` (yalnızca Caddy dışarıya açıktır; veri ve diğer servisler durmaz). Geri: `dc start caddy`.
3. **Her şeyi durdurma (veri kalır):** `dc down`. Geri: `dc up -d`.
4. **Oracle konsolu:** Instance > Stop (son çare; yeniden başlatınca konteynerler `restart: unless-stopped` ile kalkar).

Acil durumda LLM maliyeti ya da kötüye kullanım şüphesi için 1. yol yeterlidir; sonra `dc logs --since 1h caddy backend` ile inceleyin.
