"""Fetch the Revenue Administration's own published document packages.

Every fixture in `backend/tests/fixtures/tr_corpus/` was written by hand, and
each one was written to match the parser it exercises — the bank statement
fixtures are literally shaped around the regexes, so they can only ever confirm
what the regex already believed. Fixtures like that cannot fail.

GİB publishes the real thing: 45 sample documents covering every invoice type
code it issues, and the e-Defter package carrying the actual XBRL GL schemas a
ledger is validated against before it can be filed. Those are the inputs the
product claims to handle, written by the authority that defines them.

The packages are ~8 MB and GİB versions them, so they are downloaded rather
than vendored — a copy in the tree would drift silently from the standard, and
drifting from the standard is the failure mode this corpus exists to catch.

    python scripts/fetch_gib_corpus.py

Tests that need the corpus skip when it is absent, so a plain checkout still
runs green; CI fetches first and must NOT swallow a failed fetch (a silently
skipped corpus is a conformance gate that quietly stopped running).
Re-running is cheap: existing packages are kept unless --force is given.

Resilience: GİB's servers are slow or unreachable from GitHub's runners now and
then (one PR failed with `Errno 110 Connection timed out`). A network error —
timeout, refused/reset connection, HTTP 5xx/429 — is retried with exponential
backoff and jitter inside a total time budget. Anything else is a hard failure
on the first try: HTTP 404/403, a malformed archive, or a SHA-256 that differs
from the pin below (the archive changed under us; look at it, then update the
pin on purpose). Packages already present are not fetched again, so a rerun
(or a local pre-seed, see docs/ops/gib-corpus.md) costs no network.
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import io
import random
import socket
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path

# The Windows console defaults to cp1254 here; the messages are Turkish.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "backend" / "tests" / "fixtures" / "gib_corpus"

# Both URLs are linked from GİB's own mevzuat pages.
# Fields: (url, label, pinned sha256 of the official archive or None).
# The two archives whose file name carries a version are pinned: a different
# hash under the same versioned name means GİB re-issued it silently, which must
# be looked at, not absorbed. e-Defter_Paketi.zip has no version in its name, so
# it is not pinned; its observed hash is printed on every download instead.
PACKAGES: dict[str, tuple[str, str, str | None]] = {
    "ubl_tr": (
        "https://ebelge.gib.gov.tr/dosyalar/kilavuzlar/UBL-TR1.2.1_Paketi.zip",
        "e-Fatura / e-Arşiv UBL-TR 1.2.1 — 45 örnek belge",
        # 2026-12-24: GİB arşivi yeniden yayımladı (sunucu tarihi 2026-12-23); tek fark iki yeni
        # örnek belge xml/TMC_eArsiv.xml ve xml/TMC_eFatura.xml, kalan 67 dosya bayt bayt aynı;
        # bu ikisi çıkarılınca özet eski sabite (cb583941…) eşit.
        "8d770f47d21601df6275277793518a98eff8e3423623eae44120d7dd304858a4",
    ),
    "e_defter": (
        "https://www.edefter.gov.tr/dosyalar/paketler/e-Defter_Paketi.zip",
        "e-Defter paketi — XBRL GL şemaları ve GİB'in kendi yevmiye/kebir/berat örnekleri",
        None,
    ),
    "e_arsiv": (
        "https://ebelge.gib.gov.tr/dosyalar/kilavuzlar/earsiv_paket_v1.1_8.zip",
        "e-Arşiv paketi — rapor şemaları (EArsiv.xsd, eArsivVeri.xsd), schematron, WSDL",
        "97a6f70564a21bd68bd024c83b3d85a530e4e45cb3dbd9c986942b1b01b48b6d",
    ),
}

REQUEST_TIMEOUT = 60  # seconds, per socket operation
MAX_ATTEMPTS = 5
BACKOFF_BASE = 3.0  # 3, 6, 12, 24 s (+ jitter) between attempts
BACKOFF_CAP = 30.0
TOTAL_BUDGET = 300.0  # seconds for the whole run, sleeps included

MARKER = ".sha256"  # written next to an extracted package: hash of its archive

# Results of one package.
OK, SKIPPED, NETWORK, HARD = "indirildi", "mevcut", "ağ hatası", "kalıcı hata"


class HardFailure(Exception):
    """Not a network blip: retrying cannot help (404, bad checksum, bad zip)."""


class NetworkFailure(Exception):
    """Every attempt hit a transient network error."""


_TRANSIENT = (
    TimeoutError,  # socket.timeout is an alias of it since 3.10
    socket.timeout,
    ConnectionError,  # refused / reset / aborted
    http.client.IncompleteRead,
    http.client.RemoteDisconnected,
)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code in (408, 425, 429) or exc.code >= 500
    if isinstance(exc, urllib.error.URLError):
        # `reason` is the OSError / socket error / gaierror underneath.
        return isinstance(exc.reason, (OSError, socket.timeout))
    return isinstance(exc, _TRANSIENT)


def _present(target: Path) -> bool:
    if not target.is_dir():
        return False
    return any(target.rglob("*.xsd")) or any(target.rglob("*.xml"))


def _download(
    name: str, url: str, *, opener: Callable, sleep: Callable[[float], None],
    clock: Callable[[], float], deadline: float, rng: random.Random,
) -> bytes:
    last: BaseException | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"  {name}: deneme {attempt}/{MAX_ATTEMPTS}", flush=True)
        try:
            with opener(url, timeout=REQUEST_TIMEOUT) as resp:
                return resp.read()
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            if not _is_transient(exc):
                raise HardFailure(f"{exc}") from exc
            last = exc
            print(f"  {name}: deneme {attempt} başarısız — {exc}", file=sys.stderr, flush=True)
        if attempt == MAX_ATTEMPTS:
            break
        wait = min(BACKOFF_CAP, BACKOFF_BASE * 2 ** (attempt - 1)) + rng.uniform(0, 1.5)
        if clock() + wait > deadline:
            print(f"  {name}: toplam süre bütçesi doldu, vazgeçiliyor", file=sys.stderr, flush=True)
            break
        print(f"  {name}: {wait:.1f} sn sonra yeniden denenecek", flush=True)
        sleep(wait)
    raise NetworkFailure(f"{last}")


def fetch(
    name: str, url: str, label: str, sha256: str | None = None, *, force: bool = False,
    dest: Path | None = None, opener: Callable = urllib.request.urlopen,
    sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic,
    deadline: float | None = None, rng: random.Random | None = None,
) -> str:
    """Fetch one package; return OK / SKIPPED, or raise NetworkFailure / HardFailure."""
    target = (dest or DEST) / name
    marker = target / MARKER
    if _present(target) and not force:
        # A package extracted from a different archive than the pin is stale.
        if not (sha256 and marker.is_file() and marker.read_text().strip() != sha256):
            print(f"  {name}: mevcut, atlandı ({label})")
            return SKIPPED
        print(f"  {name}: mevcut paket sabitlenen sürümden farklı, yeniden indiriliyor")
    print(f"  {name}: indiriliyor — {label}")
    payload = _download(
        name, url, opener=opener, sleep=sleep, clock=clock,
        deadline=deadline if deadline is not None else clock() + TOTAL_BUDGET,
        rng=rng or random.Random(),
    )
    digest = hashlib.sha256(payload).hexdigest()
    if sha256 and digest != sha256:
        raise HardFailure(
            f"SHA-256 uyuşmuyor: beklenen {sha256}, gelen {digest}. GİB arşivi değiştirmiş "
            "olabilir; incele, sonra sabitlenen değeri bilerek güncelle."
        )
    try:
        zf = zipfile.ZipFile(io.BytesIO(payload))
        bad = zf.testzip()
        if bad is not None:
            raise HardFailure(f"arşiv bozuk: {bad}")
        target.mkdir(parents=True, exist_ok=True)
        zf.extractall(target)
    except zipfile.BadZipFile as exc:
        raise HardFailure(f"geçerli bir zip değil: {exc}") from exc
    marker.write_text(digest + "\n", encoding="ascii")
    count = sum(1 for p in target.rglob("*") if p.is_file())
    where = target.relative_to(ROOT) if target.is_relative_to(ROOT) else target
    print(f"  {name}: {len(payload) // 1024} KB, {count} dosya, sha256 {digest[:16]}… -> {where}")
    return OK


def run(
    *, force: bool = False, packages: dict | None = None, dest: Path | None = None,
    opener: Callable = urllib.request.urlopen, sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic, rng: random.Random | None = None,
) -> int:
    pkgs = packages if packages is not None else PACKAGES
    deadline = clock() + TOTAL_BUDGET
    results: dict[str, str] = {}
    print("GİB resmî belge paketleri alınıyor:")
    for name, (url, label, sha) in pkgs.items():
        try:
            results[name] = fetch(
                name, url, label, sha, force=force, dest=dest, opener=opener,
                sleep=sleep, clock=clock, deadline=deadline, rng=rng,
            )
        except NetworkFailure as exc:
            results[name] = NETWORK
            print(f"  {name}: BAŞARISIZ (ağ) — {exc}", file=sys.stderr)
        except HardFailure as exc:
            results[name] = HARD
            print(f"  {name}: BAŞARISIZ (kalıcı, yeniden denenmez) — {exc}", file=sys.stderr)

    print("\nÖzet:")
    for name, status in results.items():
        print(f"  {name:<9} {status}")
    failed = [n for n, s in results.items() if s in (NETWORK, HARD)]
    if failed:
        # Exit 1 on purpose, network errors included: the corpus tests skip
        # without the packages, and a skipped conformance gate must not look green.
        print(f"\nPaket alınamadı: {', '.join(failed)}. Korpus testleri ATLANIR.", file=sys.stderr)
        return 1
    print("\nHazır. Korpusa bağlı testler artık koşar.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="var olan paketi yeniden indir")
    args = ap.parse_args()
    return run(force=args.force)


if __name__ == "__main__":
    raise SystemExit(main())
