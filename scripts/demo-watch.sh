#!/bin/sh
# demo-watch.sh -- herkese acik demo yigini icin sunucu-ici izleme (VM'in cron'u calistirir). Yeni bagimlilik YOK:
# POSIX sh + df, awk, curl, openssl, docker compose (zaten sunucuda).
#
# Her kontrol icin TEK satir yazar:   <UTC zaman> <OK|WARN|CRIT|SKIP> <kontrol> <kisa aciklama>
# Cikis kodu: 0 = kritik yok (WARN olabilir), 2 = en az bir CRIT, 64 = hatali arguman.
# Satirlar boyut sinirli bir gunluge de eklenir (logrotate GEREKMEZ): WATCH_LOG (varsayilan $HOME/demo-watch.log),
# WATCH_LOG_MAX_BYTES (varsayilan 1048576) asilinca dosya son 1000 satira kisaltilir.
#
# Kontroller:
#   disk_root, disk_docker   '/' ve Docker veri dizini: >=80% WARN, >=90% CRIT   (DISK_WARN_PCT / DISK_CRIT_PCT)
#   svc_<ad>                 `docker compose ps`: caddy postgres redis backend worker worker-maintenance frontend
#                            running + healthy olmali; migrate "exited (0)" olmali
#   http_api, http_frontend  https://<DEMO_API_DOMAIN>/health ve https://<DEMO_DOMAIN>/ -> 200 (genel ad uzerinden;
#                            Cloudflare onde ise onun uzerinden gecer)
#   cert_api, cert_frontend  ORIJIN sertifikasinin (127.0.0.1:443, Caddy) bitisine kalan gun: <14 WARN, <3 CRIT
#   golden                   preflight'in golden uyarisi (backend konteynerinde `python -m app.core.preflight --db`):
#                            demo_golden_missing = CRIT (konuk girisi 503 verir), demo_golden_stale = WARN
#   cf_ranges                yalniz CLOUDFLARE_PROXY=on: deploy/caddy/client-ip-on.caddy listesi, Cloudflare'in
#                            yayimladigi listeyle ayni mi (fark = WARN)
#
# Secenekler:
#   --fast      golden ve cf_ranges atlanir (SKIP): sik cron icin hafif calisma (preflight bir Python sureci baslatir)
#   --dry-run   Docker/ag/disk OKUNMAZ; girdiler DRY_* ortam degiskenlerinden gelir (testler icin); webhook GONDERILMEZ
#   -h|--help
#
# Uyari webhook'u: ALERT_WEBHOOK_URL tanimliysa (ortam degiskeni ya da $REPO/.env.demo-watch dosyasi, chmod 600) sorun
# ortaya ciktiginda / degistiginde / 6 saatte bir ve duzeldiginde KISA bir JSON gonderilir: {"text":"...","content":"..."}
# (text: Slack/Mattermost/Teams-uyumlu, content: Discord; saglayiciya bagli degil). Mesaj yalniz sabit sablonlardan
# (kontrol adi, yuzde, gun sayisi, ana makine adi) uretilir; ortam degiskeni, sir, URL ya da konteyner ciktisi ICERMEZ.
#
# Crontab (sunucuda, `crontab -e`; yol ve kullaniciyi kendinize gore degistirin):
#   */5 * * * *  flock -n /tmp/demo-watch.lock /home/ubuntu/agentic-cfo/scripts/demo-watch.sh --fast >/dev/null 2>&1
#   50 * * * *   flock -n /tmp/demo-watch.lock /home/ubuntu/agentic-cfo/scripts/demo-watch.sh >/dev/null 2>&1
# (golden yenileme cron'u :40'ta calisir; :50 tam kontrol onu gorur.)
#
# Bu betik bir sunucuda CALISTIRILMADI; --dry-run yolu testle (backend/tests/test_demo_watch.py) denendi, Docker/curl/openssl
# yollari yalnizca sozdizimi ve mantik olarak gozden gecirildi. `date -d` (GNU) ve `df -P` kullanir: Ubuntu'da var.

set -u
PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:${PATH:-}"
export PATH

usage() {
    echo "kullanim: demo-watch.sh [--fast] [--dry-run] [-h|--help]   (ayrinti: betigin ustundeki aciklama)"
}

FAST=0
DRY=0
for arg in "$@"; do
    case "$arg" in
        --fast) FAST=1 ;;
        --dry-run) DRY=1 ;;
        -h|--help) usage; exit 0 ;;
        *) echo "bilinmeyen secenek: $arg" >&2; usage >&2; exit 64 ;;
    esac
done

SELF_DIR=$(cd "$(dirname "$0")" && pwd)
REPO_DIR=${DEMO_REPO_DIR:-$(cd "$SELF_DIR/.." && pwd)}
COMPOSE_FILE="$REPO_DIR/docker-compose.demo-public.yml"
ENV_FILE="$REPO_DIR/.env.demo-public"
WATCH_ENV_FILE="${WATCH_ENV_FILE:-$REPO_DIR/.env.demo-watch}"
CF_SNIPPET="$REPO_DIR/deploy/caddy/client-ip-on.caddy"

DISK_WARN_PCT=${DISK_WARN_PCT:-80}
DISK_CRIT_PCT=${DISK_CRIT_PCT:-90}
CERT_WARN_DAYS=${CERT_WARN_DAYS:-14}
CERT_CRIT_DAYS=${CERT_CRIT_DAYS:-3}
REALERT_SECONDS=${REALERT_SECONDS:-21600}
WATCH_LOG_MAX_BYTES=${WATCH_LOG_MAX_BYTES:-1048576}
if [ "$DRY" = 1 ]; then
    WATCH_LOG=${WATCH_LOG:-/dev/null}
    STATE_DIR=${WATCH_STATE_DIR:-${TMPDIR:-/tmp}/demo-watch-dry-state}
else
    WATCH_LOG=${WATCH_LOG:-${HOME:-/tmp}/demo-watch.log}
    STATE_DIR=${WATCH_STATE_DIR:-${HOME:-/tmp}/.demo-watch-state}
fi

# Yalniz SIR OLMAYAN anahtarlari dosyadan okur (dosyayi `source` ETMEZ: icindeki sirlar bu surece hic girmez).
read_env_key() { # $1 dosya, $2 anahtar
    [ -r "$1" ] || return 0
    sed -n "s/^$2=//p" "$1" | tail -n 1 | tr -d '\r' | sed 's/^"//; s/"$//; s/^'"'"'//; s/'"'"'$//'
}

DEMO_DOMAIN=${DEMO_DOMAIN:-$(read_env_key "$ENV_FILE" DEMO_DOMAIN)}
DEMO_API_DOMAIN=${DEMO_API_DOMAIN:-$(read_env_key "$ENV_FILE" DEMO_API_DOMAIN)}
CLOUDFLARE_PROXY=${CLOUDFLARE_PROXY:-$(read_env_key "$ENV_FILE" CLOUDFLARE_PROXY)}
CLOUDFLARE_PROXY=${CLOUDFLARE_PROXY:-off}
ALERT_WEBHOOK_URL=${ALERT_WEBHOOK_URL:-$(read_env_key "$WATCH_ENV_FILE" ALERT_WEBHOOK_URL)}
ALERT_WEBHOOK_URL=${ALERT_WEBHOOK_URL:-}

CRIT=0
WARN=0
PROBLEM_KEYS=""   # "LEVEL kontrol" satirlari (uyari tekrarini bastirmak icin imza; sayilar dahil DEGIL)
PROBLEM_TEXT=""   # webhook govdesi

now_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }

cap_log() {
    [ "$WATCH_LOG" = /dev/null ] && return 0
    [ -f "$WATCH_LOG" ] || return 0
    size=$(wc -c < "$WATCH_LOG" 2>/dev/null | tr -d ' ')
    case "$size" in ''|*[!0-9]*) return 0 ;; esac
    if [ "$size" -gt "$WATCH_LOG_MAX_BYTES" ]; then
        tail -n 1000 "$WATCH_LOG" > "$WATCH_LOG.tmp" 2>/dev/null && mv "$WATCH_LOG.tmp" "$WATCH_LOG"
    fi
}

out() { # tek satir: ekrana ve gunluge
    printf '%s\n' "$1"
    printf '%s\n' "$1" >> "$WATCH_LOG" 2>/dev/null || true
}

emit() { # $1 seviye, $2 kontrol, $3 aciklama
    out "$(now_utc) $1 $2 $3"
    case "$1" in
        CRIT)
            CRIT=$((CRIT + 1))
            PROBLEM_KEYS="$PROBLEM_KEYS
CRIT $2"
            PROBLEM_TEXT="$PROBLEM_TEXT
CRIT $2: $3" ;;
        WARN)
            WARN=$((WARN + 1))
            PROBLEM_KEYS="$PROBLEM_KEYS
WARN $2"
            PROBLEM_TEXT="$PROBLEM_TEXT
WARN $2: $3" ;;
    esac
}

dc() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

# ── disk ──────────────────────────────────────────────────────────────────────
check_disk() { # $1 kontrol adi, $2 yol, $3 dry-run degeri
    if [ "$DRY" = 1 ]; then
        pct=$3
    else
        pct=$(df -P "$2" 2>/dev/null | awk 'NR==2 { gsub("%", "", $5); print $5 }')
    fi
    case "$pct" in
        ''|*[!0-9]*) emit WARN "$1" "kullanim okunamadi ($2)"; return 0 ;;
    esac
    if [ "$pct" -ge "$DISK_CRIT_PCT" ]; then
        emit CRIT "$1" "${pct}% dolu (esik ${DISK_CRIT_PCT}%)"
    elif [ "$pct" -ge "$DISK_WARN_PCT" ]; then
        emit WARN "$1" "${pct}% dolu (esik ${DISK_WARN_PCT}%)"
    else
        emit OK "$1" "${pct}% dolu"
    fi
}

check_disks() {
    check_disk disk_root / "${DRY_DISK_ROOT:-40}"
    if [ "$DRY" = 1 ]; then
        docker_root=/var/lib/docker
    else
        docker_root=$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)
        docker_root=${docker_root:-/var/lib/docker}
    fi
    check_disk disk_docker "$docker_root" "${DRY_DISK_DOCKER:-40}"
}

# ── compose servisleri ────────────────────────────────────────────────────────
# Cikti bicimi: servis|durum|saglik|cikis_kodu   (Compose v2 `--format` Go sablonu)
get_ps() {
    if [ "$DRY" = 1 ]; then
        printf '%s\n' "${DRY_PS:-caddy|running|healthy|0
postgres|running|healthy|0
redis|running|healthy|0
backend|running|healthy|0
worker|running|healthy|0
worker-maintenance|running|healthy|0
frontend|running|healthy|0
migrate|exited||0}"
    else
        dc ps -a --format '{{.Service}}|{{.State}}|{{.Health}}|{{.ExitCode}}' 2>/dev/null
    fi
}

check_services() {
    if ! ps_out=$(get_ps) || [ -z "$ps_out" ]; then
        emit CRIT svc_compose "docker compose ps yanit vermedi (Docker calismiyor ya da yigin hic kurulmamis)"
        return 0
    fi
    for svc in caddy postgres redis backend worker worker-maintenance frontend; do
        line=$(printf '%s\n' "$ps_out" | grep "^$svc|" | head -n 1)
        if [ -z "$line" ]; then
            emit CRIT "svc_$svc" "konteyner yok"
            continue
        fi
        state=$(printf '%s' "$line" | cut -d'|' -f2)
        health=$(printf '%s' "$line" | cut -d'|' -f3)
        if [ "$state" != running ]; then
            emit CRIT "svc_$svc" "durum: $state"
        elif [ "$health" = unhealthy ]; then
            emit CRIT "svc_$svc" "saglik: unhealthy"
        elif [ "$health" = starting ]; then
            emit WARN "svc_$svc" "saglik: starting (henuz healthy degil)"
        elif [ -n "$health" ] && [ "$health" != healthy ]; then
            emit WARN "svc_$svc" "saglik: $health"
        else
            emit OK "svc_$svc" "running ${health:-saglik kontrolu yok}"
        fi
    done
    line=$(printf '%s\n' "$ps_out" | grep '^migrate|' | head -n 1)
    if [ -z "$line" ]; then
        emit WARN svc_migrate "migrate konteyneri listede yok"
    elif [ "$(printf '%s' "$line" | cut -d'|' -f2)" = exited ] && [ "$(printf '%s' "$line" | cut -d'|' -f4)" = 0 ]; then
        emit OK svc_migrate "exited (0)"
    else
        emit CRIT svc_migrate "beklenen: exited (0); bulunan: $line"
    fi
}

# ── HTTP ──────────────────────────────────────────────────────────────────────
http_code() { # $1 url
    curl -sS -L -m 15 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null || printf '000'
}

check_http() { # $1 kontrol, $2 url, $3 dry degeri
    if [ "$DRY" = 1 ]; then
        code=$3
    else
        code=$(http_code "$2")
        if [ "$code" != 200 ]; then
            sleep 3
            code=$(http_code "$2")   # tek sefer yeniden dene: gecici dalgalanma alarm olmasin
        fi
    fi
    if [ "$code" = 200 ]; then
        emit OK "$1" "200"
    else
        emit CRIT "$1" "HTTP $code (beklenen 200)"
    fi
}

# ── sertifika (orijinin kendi sertifikasi; Cloudflare onde olsa da Caddy'nin aldigi) ────
cert_days() { # $1 ana bilgisayar adi -> bitise kalan gun (okunamazsa bos)
    end=$(printf '' | openssl s_client -connect 127.0.0.1:443 -servername "$1" 2>/dev/null \
        | openssl x509 -noout -enddate 2>/dev/null | sed 's/^notAfter=//')
    [ -n "$end" ] || return 0
    end_s=$(date -d "$end" +%s 2>/dev/null) || return 0
    now_s=$(date +%s)
    echo $(( (end_s - now_s) / 86400 ))
}

check_cert() { # $1 kontrol, $2 ana bilgisayar adi, $3 dry degeri
    if [ "$DRY" = 1 ]; then
        days=$3
    else
        days=$(cert_days "$2")
    fi
    case "$days" in
        ''|*[!0-9-]*) emit CRIT "$1" "sertifika okunamadi ($2 @ 127.0.0.1:443)"; return 0 ;;
    esac
    if [ "$days" -lt "$CERT_CRIT_DAYS" ]; then
        emit CRIT "$1" "sertifikanin bitmesine $days gun (esik $CERT_CRIT_DAYS)"
    elif [ "$days" -lt "$CERT_WARN_DAYS" ]; then
        emit WARN "$1" "sertifikanin bitmesine $days gun (esik $CERT_WARN_DAYS)"
    else
        emit OK "$1" "sertifikanin bitmesine $days gun"
    fi
}

# ── golden tazeligi ───────────────────────────────────────────────────────────
check_golden() {
    if [ "$FAST" = 1 ]; then
        out "$(now_utc) SKIP golden --fast"
        return 0
    fi
    if [ "$DRY" = 1 ]; then
        pre="${DRY_GOLDEN:-DEMO golden org ready (statements: all, 3 days old)}"
    else
        pre=$(dc exec -T backend python -m app.core.preflight --db 2>&1 || true)
    fi
    if printf '%s\n' "$pre" | grep -q 'demo_golden_missing'; then
        emit CRIT golden "golden org hazir degil: /demo/guest 503 verir (scripts/demo_prefill.py)"
    elif printf '%s\n' "$pre" | grep -q 'demo_golden_stale'; then
        emit WARN golden "golden ekstreleri bayat (worker gunlugune bakin / demo_prefill.py --force)"
    elif printf '%s\n' "$pre" | grep -q 'DEMO golden org ready'; then
        emit OK golden "hazir ve taze"
    else
        emit WARN golden "preflight yanitindan golden durumu okunamadi (backend calisiyor mu?)"
    fi
}

# ── Cloudflare aralik listesi (yalniz CLOUDFLARE_PROXY=on) ───────────────────
check_cf_ranges() {
    if [ "$CLOUDFLARE_PROXY" != on ]; then
        return 0
    fi
    if [ "$FAST" = 1 ]; then
        out "$(now_utc) SKIP cf_ranges --fast"
        return 0
    fi
    if [ "$DRY" = 1 ]; then
        remote=${DRY_CF_REMOTE:-same}
        if [ "$remote" = same ]; then
            same=1
        else
            same=0
        fi
    else
        remote=$( { curl -fsS -m 15 https://www.cloudflare.com/ips-v4; echo; curl -fsS -m 15 https://www.cloudflare.com/ips-v6; } 2>/dev/null \
            | tr -d '\r' | grep -v '^$' | sort)
        local_list=$(grep '^trusted_proxies static' "$CF_SNIPPET" 2>/dev/null | cut -d' ' -f3- | tr ' ' '\n' | grep -v '^$' | sort)
        if [ -z "$remote" ]; then
            emit WARN cf_ranges "Cloudflare listesi indirilemedi (karsilastirma yapilamadi)"
            return 0
        fi
        if [ "$remote" = "$local_list" ]; then
            same=1
        else
            same=0
        fi
    fi
    if [ "$same" = 1 ]; then
        emit OK cf_ranges "deploy/caddy/client-ip-on.caddy Cloudflare'in guncel listesiyle ayni"
    else
        emit WARN cf_ranges "client-ip-on.caddy Cloudflare'in guncel listesinden FARKLI: docs/ops/demo-modu.md 'Cloudflare aralik listesini yenileme'"
    fi
}

# ── webhook ───────────────────────────────────────────────────────────────────
json_escape() { # stdin -> JSON dizesi govdesi (yeni satir -> \n)
    sed 's/\\/\\\\/g; s/"/\\"/g' | awk 'BEGIN { ORS = "" } { if (NR > 1) print "\\n"; print }'
}

post_webhook() { # $1 mesaj
    if [ "$DRY" = 1 ]; then
        out "$(now_utc) WEBHOOK (dry-run) gonderilecekti: $(printf '%s' "$1" | tr '\n' ' ')"
        return 0
    fi
    esc=$(printf '%s' "$1" | json_escape)
    # curl'un hata ciktisi (URL icerebilir) bilerek atilir.
    if curl -fsS -m 10 -H 'Content-Type: application/json' \
        -d "{\"text\":\"$esc\",\"content\":\"$esc\"}" "$ALERT_WEBHOOK_URL" >/dev/null 2>&1; then
        out "$(now_utc) OK webhook uyari gonderildi"
    else
        out "$(now_utc) WARN webhook uyari GONDERILEMEDI (ALERT_WEBHOOK_URL erisilemiyor?)"
    fi
}

notify() {
    [ -n "$ALERT_WEBHOOK_URL" ] || return 0
    mkdir -p "$STATE_DIR" 2>/dev/null || return 0
    state="$STATE_DIR/last_alert"
    host=$(hostname 2>/dev/null || echo demo)
    now_s=$(date +%s)
    if [ "$CRIT" -gt 0 ] || [ "$WARN" -gt 0 ]; then
        sig=$(printf '%s' "$PROBLEM_KEYS" | cksum | cut -d' ' -f1)
        prev_sig=""
        prev_t=0
        if [ -r "$state" ]; then
            read -r prev_sig prev_t < "$state" || true
        fi
        case "$prev_t" in ''|*[!0-9]*) prev_t=0 ;; esac
        if [ "$sig" != "$prev_sig" ] || [ $((now_s - prev_t)) -ge "$REALERT_SECONDS" ]; then
            post_webhook "demo-watch $host: crit=$CRIT warn=$WARN$PROBLEM_TEXT"
            printf '%s %s\n' "$sig" "$now_s" > "$state"
        fi
    elif [ -e "$state" ]; then
        post_webhook "demo-watch $host: sorunlar giderildi (tum kontroller OK)"
        rm -f "$state"
    fi
}

# ── calistir ──────────────────────────────────────────────────────────────────
cap_log

if [ "$DRY" != 1 ] && { [ -z "$DEMO_DOMAIN" ] || [ -z "$DEMO_API_DOMAIN" ]; }; then
    emit CRIT config "DEMO_DOMAIN / DEMO_API_DOMAIN bulunamadi ($ENV_FILE okunamadi ya da bos)"
    out "$(now_utc) SUMMARY crit=$CRIT warn=$WARN"
    exit 2
fi
DEMO_DOMAIN=${DEMO_DOMAIN:-demo.example.test}
DEMO_API_DOMAIN=${DEMO_API_DOMAIN:-api.demo.example.test}

check_disks
check_services
check_http http_api "https://$DEMO_API_DOMAIN/health" "${DRY_HTTP_API:-200}"
check_http http_frontend "https://$DEMO_DOMAIN/" "${DRY_HTTP_FRONTEND:-200}"
check_cert cert_api "$DEMO_API_DOMAIN" "${DRY_CERT_DAYS_API:-60}"
check_cert cert_frontend "$DEMO_DOMAIN" "${DRY_CERT_DAYS_FRONTEND:-60}"
check_golden
check_cf_ranges

out "$(now_utc) SUMMARY crit=$CRIT warn=$WARN"
notify

if [ "$CRIT" -gt 0 ]; then
    exit 2
fi
exit 0
