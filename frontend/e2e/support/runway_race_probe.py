"""Repeats step 3f's API calls and reports whether the Monday briefing already counts the upload
the moment the analysis reads "completed" (the race behind an intermittent `insufficient_history`).

    TRUSTED_PROXY_CIDRS=127.0.0.0/8 E2E_API_PORT=8010 python support/start_backend.py      # in another shell
    python support/runway_race_probe.py 8010 30
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
import sys
import time
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone

PORT = sys.argv[1] if len(sys.argv) > 1 else "8010"
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
DB = Path(__file__).resolve().parents[1] / ".run" / "aicfo_dev.db"
API = f"http://127.0.0.1:{PORT}/api/v1"
FAKE_IP = "10.0.0.1"
NOW = datetime.fromisoformat("2026-11-25T10:00:00+00:00")


def call(method, path, token=None, data=None, raw=None, headers=None):
    h = dict(headers or {})
    h["X-Forwarded-For"] = FAKE_IP  # per-iteration address, so the per-IP limits of a shared laptop do not pace the loop
    if token:
        h["Authorization"] = f"Bearer {token}"
    body = raw
    if data is not None:
        body = json.dumps(data).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=body, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def tr(d):
    return f"{d.day:02d}.{d.month:02d}.{d.year}"


def day_of_month(back, day):
    m = NOW.month - back
    y = NOW.year
    while m < 1:
        m += 12
        y -= 1
    return date(y, m, day)


def statement():
    last = (NOW - timedelta(days=2)).date()
    first = date(NOW.year, NOW.month, 1)
    last = max(last, first)
    row = lambda d, t, a, b: f'{tr(d)};{t};"{a}";"{b}";TRY'
    lines = ["Tarih;Açıklama;Tutar;Bakiye;Para Birimi"]
    for i, back in enumerate((3, 2, 1)):
        base = 120 - 30 * i
        lines += [
            row(day_of_month(back, 2), "Satış tahsilatı - Mavi Tekstil", "20.000,00", f"{base}.000,00"),
            row(day_of_month(back, 3), "Ofis kirası", "-10.000,00", f"{base - 10}.000,00"),
            row(day_of_month(back, 4), "Personel maaş ödemesi", "-40.000,00", f"{base - 50}.000,00"),
        ]
    lines += [row(last, "Pazarlama gideri", "-1.000,00", "9.000,00"), ""]
    return "\n".join(lines).encode("utf-8")


def multipart(name, content):
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            f"Content-Type: text/csv\r\n\r\n").encode() + content + f"\r\n--{b}--\r\n".encode()
    return body, {"Content-Type": f"multipart/form-data; boundary={b}"}


def once(i):
    global FAKE_IP
    FAKE_IP = f"10.1.{i // 250}.{i % 250 + 1}"
    email = f"probe{i}.{uuid.uuid4().hex[:8]}@example.com"
    pw = "Pilot-2026-pass"
    call("POST", "/auth/register", data={"email": email, "password": pw, "full_name": "P"})
    t = call("POST", "/auth/login", data={"email": email, "password": pw})["data"]["access_token"]
    call("POST", "/org/create", t, {"name": "Kısa Nakit A.Ş."})
    t = call("POST", "/auth/login", data={"email": email, "password": pw})["data"]["access_token"]
    body, h = multipart("kisa-nakit-ekstresi.csv", statement())
    job = call("POST", "/upload", t, raw=body, headers=h)["data"]["job_id"]
    # Poll the database file read-only, not the API: /analysis/* is limited to 20 requests a minute, and a
    # slow poll would miss the short window this probe is about.
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    def row():
        return db.execute("select status, result_metadata from analysis_jobs where id=?", (job,)).fetchone()
    while True:
        r = row()
        if r and r[0] == "completed":
            break
        time.sleep(0.005)
    first = {"ledger": (json.loads(r[1]) if r[1] else {}).get("ledger")}
    b0 = call("GET", "/briefing/monday", t)["data"]
    # what the step does after: wait for the product's own signal (`ledger_pending` false), then ask again
    for _ in range(40):
        if not call("GET", f"/analysis/{job}", t)["data"]["ledger_pending"]:
            break
        time.sleep(1.5)
    db.close()
    b1 = call("GET", "/briefing/monday", t)["data"]
    return first.get("ledger") is not None, b0["runway_status"], b1["runway_status"]


bad_early = bad_late = 0
for i in range(N):
    ledger_at_completed, early, late = once(i)
    bad_early += early != "computed"
    bad_late += late != "computed"
    print(i, "ledger_set_when_completed=", ledger_at_completed, "briefing_at_completed=", early, "briefing_after_ledger=", late, flush=True)
print(f"RESULT n={N} not_computed_at_completed={bad_early} not_computed_after_ledger={bad_late}")
