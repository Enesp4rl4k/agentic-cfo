"""The files an upload job keeps on disk, and the ONE way to delete them.

`ekle._finansal_ekle` stores the recorded file (`document.<ext>`) and, for a statement it rewrote, the file as it came
beside it (`kaynak.<ext>`, see readers.kaynak_metni). The original bank statement must not outlive the job or its
retention date, so every place that removes a job's file removes through here: the names are fixed, never a wildcard
over names a user chose.
"""
from __future__ import annotations

from pathlib import Path

from app.services.ingest.readers import KAYNAK_ADI, KAYNAK_UZANTILARI

KAYNAK_DIZINI_ADI = "document."


def job_files(recorded: str) -> list[Path]:
    """The recorded file and, when it is an upload's `document.<ext>`, its sibling originals (fixed names)."""
    yol = Path(recorded)
    kaynaklar = [yol.with_name(f"{KAYNAK_ADI}.{u}") for u in KAYNAK_UZANTILARI] if yol.name.startswith(KAYNAK_DIZINI_ADI) else []
    return [yol, *kaynaklar]


def remove_job_files(recorded: str, root: Path | None = None) -> int:
    """Delete a job's stored files; with `root`, only regular files that resolve under it. Returns how many went.
    An OSError propagates to the caller, which decides how to report it."""
    silindi = 0
    for yol in job_files(recorded):
        if root is not None:
            try:
                yol = (yol if yol.is_absolute() else Path.cwd() / yol).resolve()
                yol.relative_to(root)
            except (ValueError, OSError):
                continue
            if yol == root:
                continue
        if yol.is_file():
            yol.unlink()
            silindi += 1
    return silindi
