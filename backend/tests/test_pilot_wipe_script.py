"""`scripts/pilot/pilot.ps1 sil`: "bu bilgisayardaki bütün pilot verisini sil" deletes ONLY the pilot's own data folder.

Runs the real script under Windows PowerShell (skipped elsewhere). Every target is created inside this repository's
checkout (or, for the refusals, outside it): nothing else on the machine is touched. The guard is the test's subject:
a folder that is not the pilot's must be refused and left exactly as it was.
"""
from __future__ import annotations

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
MARKER, MARKER_TEXT = ".tiphys-pilot-veri", "tiphys-yerel-pilot-veri-klasoru-v1"

pytestmark = pytest.mark.skipif(sys.platform != "win32" or not POWERSHELL, reason="Windows PowerShell 5.1 only")


def run(target: Path, typed: str = "") -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH",)}
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "sil", "-VeriKlasoru", str(target)],
        input=typed + "\n", capture_output=True, text=True, encoding="utf-8", timeout=120, env=env, check=False,
    )


def make_pilot_folder(name: str | None = None) -> Path:
    folder = REPO / (name or f"pilot-test-{uuid.uuid4().hex[:8]}")
    (folder / "veri" / "uploads").mkdir(parents=True)
    (folder / MARKER).write_text(MARKER_TEXT, encoding="ascii")
    (folder / "veri" / "aicfo_dev.db").write_bytes(b"x" * 2048)
    (folder / "veri" / "uploads" / "ekstre.xlsx").write_bytes(b"y" * 100)
    (folder / "gizli.env").write_text("BACKEND_SECRET_KEY=a\n", encoding="ascii")
    return folder


@pytest.fixture
def folder():
    f = make_pilot_folder()
    yield f
    shutil.rmtree(f, ignore_errors=True)


def test_it_lists_exactly_what_it_will_delete_and_waits_for_the_typed_word(folder):
    out = run(folder, typed="").stdout          # just Enter
    assert str(folder) in out and "SİLİNECEK KLASÖR" in out
    assert "aicfo_dev.db" in out and "uploads" in out and "gizli.env" in out and "GERİ ALINAMAZ" in out
    assert "Vazgeçtiniz" in out and folder.exists()


@pytest.mark.parametrize("typed", ["sil", "Sil", "evet", "SIL ", "yes", "SILL"])
def test_anything_but_the_exact_word_deletes_nothing(folder, typed):
    result = run(folder, typed=typed)
    assert folder.exists() and (folder / "veri" / "aicfo_dev.db").exists(), result.stdout


def test_the_exact_word_deletes_the_folder_and_it_verifies_it_is_gone(folder):
    sibling = REPO / f"pilot-test-baska-{uuid.uuid4().hex[:6]}"
    sibling.mkdir()
    try:
        out = run(folder, typed="SIL").stdout
        assert not folder.exists() and "DOĞRULANDI" in out
        assert sibling.exists()                   # a neighbouring folder is never touched
    finally:
        shutil.rmtree(sibling, ignore_errors=True)


def test_a_folder_outside_the_checkout_is_refused_and_left_alone(tmp_path):
    outside = tmp_path / "pilot-veri"
    (outside / "veri").mkdir(parents=True)
    (outside / MARKER).write_text(MARKER_TEXT, encoding="ascii")
    (outside / "veri" / "kisisel.docx").write_bytes(b"benim dosyam")
    result = run(outside, typed="SIL")
    assert result.returncode != 0 and "doğrudan altında değil" in result.stdout
    assert (outside / "veri" / "kisisel.docx").read_bytes() == b"benim dosyam"


def test_a_folder_without_the_marker_is_refused(folder):
    (folder / MARKER).unlink()
    result = run(folder, typed="SIL")
    assert result.returncode != 0 and "işaret dosyası" in result.stdout and (folder / "veri" / "aicfo_dev.db").exists()


def test_a_marker_with_other_content_is_refused(folder):
    (folder / MARKER).write_text("baska", encoding="ascii")
    assert run(folder, typed="SIL").returncode != 0 and folder.exists()


def test_a_folder_not_named_pilot_is_refused():
    other = REPO / f"belgelerim-{uuid.uuid4().hex[:6]}"
    (other / "veri").mkdir(parents=True)
    (other / MARKER).write_text(MARKER_TEXT, encoding="ascii")
    try:
        result = run(other, typed="SIL")
        assert result.returncode != 0 and "'pilot-' ile başlamıyor" in result.stdout and other.exists()
    finally:
        shutil.rmtree(other, ignore_errors=True)


@pytest.mark.parametrize("target", [REPO, REPO.parent, Path(REPO.anchor), REPO / "backend", REPO / "frontend"])
def test_the_checkout_its_parents_the_drive_root_and_its_source_folders_are_refused(target):
    before = sorted(p.name for p in target.iterdir())
    # Nothing is typed: the refusal comes BEFORE the prompt, and a broken guard still could not delete the checkout.
    result = run(target, typed="")
    assert result.returncode != 0 and "Silme reddedildi" in result.stdout
    assert sorted(p.name for p in target.iterdir()) == before


def test_a_junction_inside_the_folder_is_refused_and_its_target_survives(folder, tmp_path):
    victim = tmp_path / "dokunma"
    victim.mkdir()
    (victim / "onemli.txt").write_text("silme")
    link = folder / "veri" / "baglanti"
    made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(victim)], capture_output=True, text=True, check=False)
    if made.returncode != 0:
        pytest.skip("cannot create a junction here")
    result = run(folder, typed="SIL")
    assert result.returncode != 0 and "başka yere giden bir bağlantı" in result.stdout
    assert (victim / "onemli.txt").read_text() == "silme" and folder.exists()


def test_a_missing_folder_says_there_is_nothing_to_delete():
    ghost = REPO / "pilot-test-yok"
    out = run(ghost, typed="SIL")
    assert out.returncode == 0 and "Silinecek pilot verisi yok" in out.stdout
