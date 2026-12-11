"""Raw Kubernetes manifests never run `:latest` or an untagged image.

`latest` resolves to whatever was pushed last, so a deploy is not repeatable and a rollback has nothing to go back
to. The base carries the invalid-on-purpose tag REPLACE_WITH_RELEASE_TAG; the release tag is set at deploy time
(kustomize `images:` or `kustomize edit set image`, see k8s/kustomization.yaml). Plain YAML parse: no kubectl needed.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
MANIFESTS = sorted(p for d in ("k8s", "k8s-overlays") for p in (ROOT / d).rglob("*.yaml"))


def _pod_specs(doc: dict):
    if not isinstance(doc, dict):
        return
    spec = doc.get("spec") or {}
    for tpl in (spec.get("template"), (spec.get("jobTemplate") or {}).get("spec", {}).get("template")):
        if tpl:
            yield tpl.get("spec") or {}
    if "containers" in spec:
        yield spec


def _images(path: Path) -> list[str]:
    out: list[str] = []
    for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
        for pod in _pod_specs(doc):
            for c in [*(pod.get("containers") or []), *(pod.get("initContainers") or [])]:
                out.append(c["image"])
    return out


def _tag(image: str) -> str | None:
    if "@sha256:" in image:
        return "digest"
    last = image.rsplit("/", 1)[-1]
    return last.split(":", 1)[1] if ":" in last else None


def test_the_manifests_were_found():
    assert sum(len(_images(p)) for p in MANIFESTS) >= 7


@pytest.mark.parametrize("path", MANIFESTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_no_manifest_image_is_latest_or_untagged(path: Path):
    for image in _images(path):
        tag = _tag(image)
        assert tag is not None, f"{image} has no tag"
        assert tag != "latest", f"{image} uses :latest"


def test_our_own_images_carry_the_deploy_time_placeholder():
    ours = [i for p in MANIFESTS for i in _images(p) if i.startswith("agentic-cfo-")]
    assert len(ours) == 5 and all(i.endswith(":REPLACE_WITH_RELEASE_TAG") for i in ours)


def test_the_overlay_sets_the_release_through_images():
    kust = yaml.safe_load((ROOT / "k8s-overlays" / "managed-postgres" / "kustomization.yaml").read_text("utf-8"))
    assert {i["name"] for i in kust["images"]} == {"agentic-cfo-backend", "agentic-cfo-frontend"}
    assert all(i["newTag"] != "latest" for i in kust["images"])
