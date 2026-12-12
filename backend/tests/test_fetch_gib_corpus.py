"""The corpus fetch script's retry / checksum / skip logic, with a fake opener.

No network: `opener` stands in for urllib.request.urlopen and `sleep` is a spy.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import random
import urllib.error
import zipfile
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "fetch_gib_corpus.py"
_spec = importlib.util.spec_from_file_location("fetch_gib_corpus_under_test", _SCRIPT)
fg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fg)


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for n, c in files.items():
            zf.writestr(n, c)
    return buf.getvalue()


PAYLOAD = _zip({"pkg/a.xsd": "<x/>", "pkg/b.xml": "<y/>"})
SHA = hashlib.sha256(PAYLOAD).hexdigest()


class _Resp:
    def __init__(self, data: bytes):
        self._d = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._d


class FakeOpener:
    """Plays a script of outcomes: bytes -> success, exception -> raised."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self, url, timeout=None):
        assert timeout and timeout > 0
        self.calls += 1
        out = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(out, BaseException):
            raise out
        return _Resp(out)


def _timeout():
    return urllib.error.URLError(OSError(110, "Connection timed out"))


def _call(tmp_path, opener, sha=SHA, **kw):
    sleeps: list[float] = []
    kw.setdefault("sleep", sleeps.append)
    result = fg.fetch("pkg", "http://x/p.zip", "etiket", sha, dest=tmp_path,
                      opener=opener, rng=random.Random(1), **kw)
    return result, sleeps


def test_retries_then_succeeds_with_growing_backoff(tmp_path):
    op = FakeOpener(_timeout(), TimeoutError("t"), PAYLOAD)
    result, sleeps = _call(tmp_path, op)
    assert result == fg.OK and op.calls == 3
    assert len(sleeps) == 2 and sleeps[1] > sleeps[0]
    assert (tmp_path / "pkg" / "pkg" / "a.xsd").is_file()


def test_http_5xx_is_retried(tmp_path):
    err = urllib.error.HTTPError("http://x", 503, "busy", {}, None)
    op = FakeOpener(err, PAYLOAD)
    assert _call(tmp_path, op)[0] == fg.OK and op.calls == 2


def test_all_attempts_time_out_is_a_network_failure(tmp_path):
    op = FakeOpener(_timeout())
    with pytest.raises(fg.NetworkFailure):
        _call(tmp_path, op)
    assert op.calls == fg.MAX_ATTEMPTS
    assert not (tmp_path / "pkg").exists()


def test_time_budget_stops_retrying(tmp_path):
    op = FakeOpener(_timeout())
    with pytest.raises(fg.NetworkFailure):
        _call(tmp_path, op, clock=lambda: 1000.0, deadline=1000.0)
    assert op.calls == 1


def test_checksum_mismatch_is_a_hard_failure_and_extracts_nothing(tmp_path):
    other = _zip({"pkg/z.xml": "<z/>"})
    op = FakeOpener(other)
    with pytest.raises(fg.HardFailure, match="SHA-256"):
        _call(tmp_path, op)
    assert op.calls == 1 and not (tmp_path / "pkg").exists()


def test_http_404_is_hard_and_not_retried(tmp_path):
    op = FakeOpener(urllib.error.HTTPError("http://x", 404, "nf", {}, None))
    with pytest.raises(fg.HardFailure):
        _call(tmp_path, op)
    assert op.calls == 1


def test_malformed_archive_is_hard(tmp_path):
    op = FakeOpener(b"<html>not a zip</html>")
    with pytest.raises(fg.HardFailure, match="zip"):
        _call(tmp_path, op, sha=None)
    assert op.calls == 1


def test_present_valid_package_makes_no_network_call(tmp_path):
    _call(tmp_path, FakeOpener(PAYLOAD))
    op = FakeOpener(AssertionError("ağa çıkılmamalı"))
    result, _ = _call(tmp_path, op)
    assert result == fg.SKIPPED and op.calls == 0


def test_present_package_from_another_archive_than_the_pin_is_refetched(tmp_path):
    _call(tmp_path, FakeOpener(PAYLOAD))
    (tmp_path / "pkg" / fg.MARKER).write_text("0" * 64)
    op = FakeOpener(PAYLOAD)
    assert _call(tmp_path, op)[0] == fg.OK and op.calls == 1


def test_preseeded_package_without_marker_is_accepted(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.xsd").write_text("<x/>")
    op = FakeOpener(AssertionError("ağa çıkılmamalı"))
    assert _call(tmp_path, op)[0] == fg.SKIPPED and op.calls == 0


def test_run_exits_1_when_a_package_is_missing_and_says_which(tmp_path, capsys):
    pk = {"pkg": ("http://x/p.zip", "etiket", SHA)}
    code = fg.run(packages=pk, dest=tmp_path, opener=FakeOpener(_timeout()),
                  sleep=lambda s: None, rng=random.Random(1))
    err = capsys.readouterr()
    assert code == 1 and "Paket alınamadı: pkg" in err.err and "pkg" in err.out


def test_run_exits_0_when_all_present(tmp_path):
    pk = {"pkg": ("http://x/p.zip", "etiket", SHA)}
    assert fg.run(packages=pk, dest=tmp_path, opener=FakeOpener(PAYLOAD),
                  sleep=lambda s: None) == 0


def test_pins_are_well_formed_sha256():
    for _name, (_url, _label, sha) in fg.PACKAGES.items():
        assert sha is None or (len(sha) == 64 and int(sha, 16) >= 0)
