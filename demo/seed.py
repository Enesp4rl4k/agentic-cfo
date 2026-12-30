#!/usr/bin/env python3
"""
AI CFO Suite — Demo Seed Script
================================
Uploads the sample Logo Tiger CSV (fictional company) and triggers analysis.

The API refuses anonymous uploads (401), so the script signs in as --email first; the password is read from
DEMO_SAHIP_PAROLA and never printed. Create that user and its company with backend/scripts/seed_demo_org.py
(README.md "Quick Start", step 3).

Usage:
    export DEMO_SAHIP_PAROLA=...
    python demo/seed.py --email sahip@ornek-ticaret.com                   # http://localhost:8000
    python demo/seed.py --email ... --api http://localhost:8000/api/v1
    python demo/seed.py --email ... --skip-analysis                       # do not wait for the result

Requirements:
    pip install httpx rich
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

try:
    import httpx
    from rich.console import Console
    from rich.progress import Progress, SpinnerColumn, TextColumn
    from rich.panel import Panel
    from rich.table import Table
except ImportError:
    print("Install dependencies: pip install httpx rich")
    sys.exit(1)

# A Windows console or pipe in a legacy code page (cp1254, cp1252) cannot encode the check marks and the lira sign
# printed below, and the script died with UnicodeEncodeError before uploading anything.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

console = Console()
DEMO_DATA_DIR = Path(__file__).parent / "data"
API_BASE = "http://localhost:8000/api/v1"
PAROLA_ORTAM_ADI = "DEMO_SAHIP_PAROLA"   # same variable as backend/scripts/seed_demo_org.py


def wait_for_backend(base_url: str, timeout: int = 60) -> bool:
    """Poll /health until backend is ready."""
    health_url = base_url.rstrip("/").removesuffix("/api/v1") + "/health"
    console.print(f"[dim]Waiting for backend at {health_url}...[/dim]")
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(health_url, timeout=3)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(2)
    return False


def sign_in(client: httpx.Client, email: str) -> str | None:
    """Return an access token for the user, or None with the reason printed."""
    password = os.environ.get(PAROLA_ORTAM_ADI)
    if not password:
        console.print(f"[red]✗ Set {PAROLA_ORTAM_ADI} to the password of {email}[/red]")
        return None
    resp = client.post("/auth/login", json={"email": email, "password": password}, timeout=30)
    if resp.status_code != 200:
        console.print(f"[red]✗ Sign-in failed:[/red] {resp.status_code} {resp.text[:200]}")
        return None
    return (resp.json().get("data") or {}).get("access_token")


def upload_file(client: httpx.Client, filepath: Path) -> str | None:
    """Upload a CSV file, return job_id."""
    console.print(f"[cyan]↑[/cyan] Uploading [bold]{filepath.name}[/bold]...")
    with open(filepath, "rb") as f:
        resp = client.post(
            "/upload",
            files={"file": (filepath.name, f, "text/csv")},
            timeout=30,
        )
    if resp.status_code not in (200, 201):
        console.print(f"[red]✗ Upload failed:[/red] {resp.status_code} {resp.text[:200]}")
        return None

    data = resp.json().get("data") or resp.json()
    job_id = data.get("job_id")
    console.print(f"[green]✓[/green] Uploaded → job_id: [bold cyan]{job_id}[/bold cyan]")
    return job_id


def start_analysis(client: httpx.Client, job_id: str) -> bool:
    """Trigger analysis for a job. 409 = the job is already running or under review, so polling it is still right."""
    resp = client.post(f"/analyze/{job_id}", timeout=60)
    return resp.status_code in (200, 201, 202, 409)


def poll_job(client: httpx.Client, job_id: str, timeout: int = 120) -> dict | None:
    """Poll job status until completed or failed."""
    deadline = time.time() + timeout
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Analyzing financial data...", total=None)
        while time.time() < deadline:
            resp = client.get(f"/analysis/{job_id}", timeout=10)
            if resp.status_code != 200:
                time.sleep(2)
                continue
            data = resp.json().get("data") or resp.json()
            status = data.get("status", "")
            progress.update(task, description=f"Agent running: [bold]{status}[/bold]")

            if status == "completed":
                progress.update(task, description="[green]✓ Analysis complete![/green]")
                return data
            elif status == "failed":
                progress.update(task, description=f"[red]✗ Failed: {data.get('error')}[/red]")
                return None
            elif status == "awaiting_review":
                progress.update(task, description="[yellow]⚠ Awaiting human review — auto-approving for demo...[/yellow]")
                # Auto-approve for demo
                client.post(f"/analysis/{job_id}/approve", timeout=10)

            time.sleep(3)
    return None


def fetch_dashboard(client: httpx.Client, job_id: str) -> dict | None:
    """Fetch dashboard summary."""
    resp = client.get(f"/dashboard/{job_id}", timeout=15)
    if resp.status_code == 200:
        return (resp.json().get("data") or resp.json())
    return None


def print_summary(dashboard: dict, job_id: str) -> None:
    """Print a rich summary of the analysis results."""
    pnl = dashboard.get("pnl", {})
    cf  = dashboard.get("cashflow", {})
    fc  = dashboard.get("forecast", {})
    tx_count = dashboard.get("transaction_count", 0)

    console.print()
    console.print(Panel.fit(
        "[bold green]✓ Demo Analysis Complete![/bold green]\n"
        f"[dim]job_id: {job_id}[/dim]",
        border_style="green",
    ))

    # Financial summary table
    table = Table(title="TechNova Yazılım A.Ş. — 2024 Financial Summary", show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right", style="cyan")

    def fmt(v: float) -> str:
        if abs(v) >= 1_000_000:
            return f"₺{v/1_000_000:.2f}M"
        if abs(v) >= 1_000:
            return f"₺{v/1_000:.1f}K"
        return f"₺{v:.0f}"

    table.add_row("Revenue",        fmt(pnl.get("revenue", 0)))
    table.add_row("Gross Profit",   fmt(pnl.get("gross_profit", 0)))
    table.add_row("Gross Margin",   f"{pnl.get('gross_margin', 0)*100:.1f}%")
    table.add_row("EBITDA",         fmt(pnl.get("ebitda", 0)))
    table.add_row("Net Income",     fmt(pnl.get("net_income", 0)))
    table.add_row("Net Margin",     f"{pnl.get('net_margin', 0)*100:.1f}%")
    table.add_row("Net Cash Flow",  fmt(cf.get("net_change", 0)))

    base = (fc.get("scenarios") or {}).get("base", {})
    if base.get("runway_months"):
        table.add_row("Cash Runway", f"{base['runway_months']} months")

    table.add_row("Transactions Analyzed", str(tx_count))
    console.print(table)

    # Alerts
    alerts = (cf.get("alerts") or []) + (fc.get("alerts") or [])
    if alerts:
        console.print("\n[bold yellow]⚠ Alerts[/bold yellow]")
        for a in alerts[:5]:
            icon = "🔴" if a.get("level") == "critical" else "🟡"
            console.print(f"  {icon} {a.get('message', '')[:100]}")

    console.print(f"\n[bold]→ Open dashboard:[/bold] [link=http://localhost:3000/pnl?job={job_id}]http://localhost:3000/pnl?job={job_id}[/link]")
    console.print("[bold]→ API docs:[/bold] not served by the demo stack (DEMO_MODE hides /docs)")


def main() -> None:
    parser = argparse.ArgumentParser(description="AI CFO Suite demo seeder")
    parser.add_argument("--api",             default=API_BASE,    help="Backend API base URL")
    parser.add_argument("--skip-analysis",   action="store_true", help="Upload only, do not wait for the analysis")
    parser.add_argument("--file",            default="logo_tiger_2024.csv", help="CSV file in demo/data/")
    parser.add_argument("--email",           required=True, help=f"Sign in as this user (password from {PAROLA_ORTAM_ADI})")
    args = parser.parse_args()

    console.print(Panel.fit(
        "[bold cyan]AI CFO Suite — Demo Setup[/bold cyan]\n"
        "[dim]TechNova Yazılım A.Ş. — 12 months of financial data[/dim]",
        border_style="cyan",
    ))

    # Wait for backend
    if not wait_for_backend(args.api):
        console.print("[red]✗ Backend not reachable. Start it first (README.demo.md)[/red]")
        sys.exit(1)

    console.print("[green]✓ Backend is ready[/green]")

    filepath = DEMO_DATA_DIR / args.file
    if not filepath.exists():
        console.print(f"[red]✗ File not found: {filepath}[/red]")
        sys.exit(1)

    with httpx.Client(base_url=args.api) as client:
        token = sign_in(client, args.email)
        if not token:
            sys.exit(1)
        client.headers["Authorization"] = f"Bearer {token}"

        # Upload
        job_id = upload_file(client, filepath)
        if not job_id:
            sys.exit(1)

        if args.skip_analysis:
            console.print(f"\n[yellow]Skipping analysis (--skip-analysis)[/yellow]")
            console.print(f"job_id: [bold]{job_id}[/bold]")
            return

        # Start analysis
        console.print("[cyan]⚡[/cyan] Starting AI agent pipeline...")
        ok = start_analysis(client, job_id)
        if not ok:
            console.print("[yellow]⚠ Could not start analysis — job_id saved[/yellow]")
            console.print(f"[dim]You can still view the uploaded data at /pnl?job={job_id}[/dim]")
            return

        # Poll until done
        result = poll_job(client, job_id)
        if not result:
            console.print("[yellow]⚠ Analysis did not complete (failed or timed out)[/yellow]")
            console.print(f"[dim]Dashboard URL: http://localhost:3000/pnl?job={job_id}[/dim]")
            return

        # Fetch and print summary
        dashboard = fetch_dashboard(client, job_id)
        if dashboard:
            print_summary(dashboard, job_id)
        else:
            console.print(f"[green]✓ Done![/green] job_id: [bold]{job_id}[/bold]")
            console.print(f"[dim]Dashboard: http://localhost:3000/pnl?job={job_id}[/dim]")


if __name__ == "__main__":
    main()
