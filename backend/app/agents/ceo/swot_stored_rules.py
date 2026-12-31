"""SWOT rules over figures the CHRO, risk and compliance agents write in their own results.

Each returns nothing when its figure was not measured, and `judged_from_results` names the domains that had one.
"""
from __future__ import annotations

from typing import Any

_BELOW_MARKET_SHARE = 0.20  # the CHRO agent's own warning level


def below_market_pay(hr: dict[str, Any]) -> dict[str, Any] | None:
    compared, below = hr.get("market_compared_count") or 0, hr.get("below_market_count") or 0
    if not compared or below <= compared * _BELOW_MARKET_SHARE:
        return None
    return {
        "text": f"Piyasa maaşı bilinen {compared} çalışanın {below} tanesinin maaşı piyasanın altında",
        "domain": "chro", "priority": 7,
        "evidence": "Maaş, yüklenen piyasa maaşının %90'ından düşük",
        "action": "Bu çalışanların maaşlarını gözden geçirin",
    }


def risk_and_compliance_threats(risk: dict[str, Any] | None, compliance: dict[str, Any] | None) -> list[dict[str, Any]]:
    """From the raw stored results: `register` and `violations` as the two pipelines write them."""
    found = []
    unmitigated = len(_section(risk, "register").get("unmitigated_critical") or [])
    if unmitigated:
        found.append({
            "text": f"Azaltma önlemi olmayan {unmitigated} yüksek/kritik risk",
            "domain": "risk", "priority": 9,
            "evidence": f"Risk kayıt defterinde {unmitigated} açık riskin azaltma önlemi yok",
            "action": "Her risk için sorumlu ve önlem belirleyin",
        })
    violations = _section(compliance, "violations").get("open_violations") or 0
    if violations:
        found.append({
            "text": f"{violations} açık uyumluluk ihlali",
            "domain": "compliance", "priority": 10,
            "evidence": f"İhlal kaydında {violations} ihlal kapanmamış",
            "action": "Hukuk danışmanıyla değerlendirin",
        })
    return found


def judged_from_results(risk: dict[str, Any] | None, compliance: dict[str, Any] | None) -> dict[str, bool]:
    return {
        "risk": bool(_section(risk, "register").get("total_risks")),
        "compliance": bool(_section(compliance, "violations").get("total_violations")),
    }


def _section(result: dict[str, Any] | None, name: str) -> dict[str, Any]:
    return (result or {}).get(name) or {}
