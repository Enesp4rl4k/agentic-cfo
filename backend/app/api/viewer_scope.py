"""Salt okunur üyenin (`viewer`) okuyabileceği tek liste — izin listesi (allowlist), tek yerde.

An owner invites their accountant as a read-only `viewer`, and the invitation promises exactly what that person
sees: the cash position, this week's work, what is payable and receivable (with names and amounts) and the weekly
briefing. Without this module a viewer could read ~110 other GET routes (billing, compliance, ledger rows, the
sync and ERP settings, held rows, jobs ...), which is far more than promised.

Mechanism. `get_current_user` (and `stream_ticket_user`, the one authenticated route that does not use it) calls
`refuse_viewer_read` once the caller's role in the acting organisation is known. For a `viewer` making a GET/HEAD
request it admits only the route *templates* in `VIEWER_READ_ROUTES` (`/api/v1/ledger/cash-radar`, never a prefix
or a string guess) and answers 403 to every other. So a NEW read route is closed to viewers by default: widening
the list is a visible diff in this file, and `tests/test_viewer_read_only.py` pins it against a literal list.

What it does not do: other roles are untouched (`analyst` and the writer roles pass straight through), and it
does not look at state-changing methods, which `require_writer` / `require_contributor` / ... already guard.
Public routes never reach it (they take no user).
"""
from __future__ import annotations

from fastapi import HTTPException, Request, status

VIEWER_ROLE = "viewer"
_READ_METHODS = frozenset({"GET", "HEAD"})
P = "/api/v1"

# Each entry is a route template as registered, and the reason it is here. Keep it short: every line is a
# disclosure to a person who is not the company.
VIEWER_READ_ROUTES: dict[str, str] = {
    # The three pages a viewer is shown: /nakit-radari, /bu-hafta, /bulten.
    f"{P}/ledger/cash-radar": "cash position and the week-by-week route (radar, payables and receivables with counterparties and amounts, ageing)",
    f"{P}/ledger/cash-radar.csv": "the same radar as a file (the download button on /nakit-radari)",
    f"{P}/briefing/monday": "the weekly briefing",
    f"{P}/briefing/monday/deliveries": "whether the briefing e-mail is held, sending or sent (the /bulten status card)",
    f"{P}/ledger/receivable-chases": "which overdue receivables the owner marked as chased (read only: can_mark is false for a viewer)",
    # What the app shell asks for any signed-in person.
    f"{P}/auth/me": "the caller's own account",
    f"{P}/org/me": "the company's name, currency, locale and focus mode, which every page formats with",
    f"{P}/org/memberships": "the companies the caller may act in (the switcher and the briefing card read it)",
    f"{P}/smmm/workload": "the caller's own companies, each with the NUMBER of rows waiting and the dates of the latest bank movement and upload; no names, accounts or amounts",
    f"{P}/privacy/notices": "which privacy notice versions the caller still has to accept; the app does not open without it",
    f"{P}/privacy/my-data": "the caller's own personal data (their right of access)",
    f"{P}/pilot/me": "whether the caller is a platform operator: a flag about the caller only",
}


def route_template(request: Request) -> str | None:
    """The full template of the route that matched, e.g. `/api/v1/analysis/{job_id}`; None if unknown.

    A router included with a prefix may hand the matched route only its own part (`/analysis/{job_id}`), so the
    prefix is read off the request path: the longest tail of the path that the route's own pattern matches
    in full is the route's part, what precedes it is the prefix. Unknown means refused, never admitted.
    """
    route = request.scope.get("route")
    own, pattern = getattr(route, "path", None), getattr(route, "path_regex", None)
    path = str(request.scope.get("path", ""))
    if not own or pattern is None:
        return None
    for i, char in enumerate(path):
        if char == "/" and pattern.fullmatch(path[i:]):
            return path[:i] + str(own)
    return None


def refuse_viewer_read(request: Request, role: str | None) -> None:
    """Raise 403 when `role` is `viewer` and this GET route is not in `VIEWER_READ_ROUTES`."""
    if role != VIEWER_ROLE or request.method not in _READ_METHODS:
        return
    template = route_template(request)
    if template is not None and template in VIEWER_READ_ROUTES:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Salt okunur üyelik yalnızca nakit durumunu, bu haftanın işini, ödenecek ve tahsil edilecekleri ve haftalık bülteni gösterir.",
    )
