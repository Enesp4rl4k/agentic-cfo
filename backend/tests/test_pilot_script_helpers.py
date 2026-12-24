"""`scripts/pilot/pilot.ps1` helpers, run for real under Windows PowerShell 5.1 (skipped elsewhere).

Everything happens inside a folder of this checkout whose name has a space AND a Turkish letter
(`pilot-test-ş deneme`), because that is what an owner's `C:\\Users\\Ali Veli\\...` looks like to the script:

* `Join-Args` makes a path with spaces and Turkish letters arrive as ONE argument (Start-Process -ArgumentList does not quote);
* a process started with `Start-Kayitli` is on record (pid + start time) the moment it is launched, before anything is
  healthy, so a closed window cannot leave an unrecorded server; `durdur` then stops exactly that one and not a bystander;
* `Clear-Ortam` removes a user's keys/URLs from the environment the children inherit and keeps what Windows needs.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "pilot" / "pilot.ps1"
POWERSHELL = shutil.which("powershell")

pytestmark = pytest.mark.skipif(sys.platform != "win32" or not POWERSHELL, reason="Windows PowerShell 5.1 only")


@pytest.fixture
def work():
    folder = REPO / f"pilot-test-ş deneme {uuid.uuid4().hex[:6]}"
    folder.mkdir()
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


def run_ps(work: Path, body: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    data = work / "pilot-veri-x"
    prelude = (
        f'$env:TIPHYS_PILOT_YARDIMCI_TEST = "1"\n'
        f'. "{SCRIPT}" -VeriKlasoru "{data}"\n'
        f'New-Item -ItemType Directory -Force -Path "{data}\\kayit" | Out-Null\n'
    )
    ps1 = work / "snippet.ps1"
    ps1.write_text("\ufeff" + prelude + body, encoding="utf-8")
    env = {**os.environ, **(extra_env or {})}
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
        capture_output=True, text=True, encoding="utf-8", timeout=120, env=env, check=False,
    )


def test_a_path_with_a_space_and_a_turkish_letter_arrives_as_one_argument(work):
    echo = work / "echo.ps1"
    echo.write_text('Set-Content -LiteralPath $args[0] -Value ("N=" + $args.Count + "|" + $args[1]) -Encoding UTF8\n', encoding="utf-8")
    result = work / "sonuc.txt"
    body = f'''
$p = Start-Process powershell -ArgumentList (Join-Args @("-NoProfile","-ExecutionPolicy","Bypass","-File","{echo}","{result}","{work}\\bir iki ş")) -Wait -PassThru -WindowStyle Hidden
"cikis=" + $p.ExitCode
'''
    out = run_ps(work, body)
    assert "cikis=0" in out.stdout, out.stdout + out.stderr
    assert result.read_text(encoding="utf-8-sig").strip() == f"N=2|{work}\\bir iki ş"


def test_join_args_leaves_plain_arguments_alone_and_quotes_the_rest(work):
    out = run_ps(work, 'Join-Args @("-m","venv","C:\\Program Files\\x y","a\\","a b\\")\n')
    assert out.stdout.strip() == '-m venv "C:\\Program Files\\x y" a\\ "a b\\\\"', out.stdout + out.stderr


def test_a_process_is_on_record_the_moment_it_is_launched_and_durdur_stops_only_it(work):
    bystander = subprocess.Popen(["ping", "-n", "120", "127.0.0.1"], stdout=subprocess.DEVNULL)
    try:
        data = work / "pilot-veri-x"
        body = f'''
$p = Start-Kayitli "arkauc" "ping.exe" @("-n","120","127.0.0.1") "{work}" "{work}\\o.txt" "{work}\\e.txt" "http://127.0.0.1:1"
"pid=" + $p.Id
$k = Get-Content -LiteralPath $PidDosyasi -Raw | ConvertFrom-Json
"kayitli=" + (@($k.arkauc | ? {{ $_.pid -eq $p.Id -and $_.basladi }}).Count)
"canli_once=" + (Test-KayitliIslemCanli @($k.arkauc)[0])
Invoke-Durdur
"canli_sonra=" + [bool](Get-Process -Id $p.Id -ErrorAction SilentlyContinue)
"kayit_dosyasi=" + (Test-Path -LiteralPath $PidDosyasi)
'''
        out = run_ps(work, body).stdout
        lines = dict(line.split("=", 1) for line in out.splitlines() if "=" in line and line.split("=", 1)[0] in
                     {"pid", "kayitli", "canli_once", "canli_sonra", "kayit_dosyasi"})
        assert lines["kayitli"] == "1" and lines["canli_once"] == "True", out
        assert lines["canli_sonra"] == "False" and lines["kayit_dosyasi"] == "False", out
        assert bystander.poll() is None, "an unrecorded process with the same image name must survive"
        assert json.dumps(lines)  # parsed
        assert data.exists()
    finally:
        bystander.kill()


def test_the_children_do_not_inherit_the_users_keys_urls_or_proxy(work):
    secrets = {"OPENAI_API_KEY": "x1", "DATABASE_URL": "postgres://x", "SENTRY_DSN": "https://k@sentry.example/1",
               "SMTP_PASSWORD": "x2", "OTEL_EXPORTER_OTLP_ENDPOINT": "https://otel.example", "HTTPS_PROXY": "http://p:1",
               "TCMB_API_KEY": "x3", "REDIS_URL": "redis://elsewhere", "PYTHONPATH": "C:\\x"}
    body = '''
$silinen = Clear-Ortam
"silinen=" + $silinen.Count
"path=" + [bool]$env:PATH
"systemroot=" + [bool]$env:SystemRoot
foreach ($n in "OPENAI_API_KEY","DATABASE_URL","SENTRY_DSN","SMTP_PASSWORD","OTEL_EXPORTER_OTLP_ENDPOINT","HTTPS_PROXY","TCMB_API_KEY","REDIS_URL","PYTHONPATH") { "var_" + $n + "=" + [bool](Get-Item -Path ("Env:" + $n) -ErrorAction SilentlyContinue) }
$c = & cmd /c set
"cocuk_gorur=" + [bool]($c | ? { $_ -match "OPENAI_API_KEY|DATABASE_URL|SENTRY_DSN" })
'''
    out = run_ps(work, body, extra_env=secrets).stdout
    got = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    assert got["path"] == "True" and got["systemroot"] == "True", out
    assert all(v == "False" for k, v in got.items() if k.startswith("var_")), out
    assert got["cocuk_gorur"] == "False", out
    assert int(got["silinen"]) >= len(secrets)


def test_the_api_accepts_both_names_of_this_computer_for_the_screen(work):
    # The screen's sign-in redirect names `localhost` while the start script opens 127.0.0.1: an API that allows only
    # the latter leaves a signed-in owner with a blank app (CORS).
    out = run_ps(work, "Get-EkranKokenleri 3005\n")
    assert out.stdout.strip() == "http://127.0.0.1:3005,http://localhost:3005", out.stdout + out.stderr
    assert "$env:BACKEND_CORS_ORIGINS = Get-EkranKokenleri $onKapi" in SCRIPT.read_text(encoding="utf-8-sig")
