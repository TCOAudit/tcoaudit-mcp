#!/usr/bin/env python3
"""
============================================================================
tcoaudit-mcp — Zero-Dependency MCP Server (JSON-RPC 2.0 over stdio)
============================================================================
PURPOSE & ARCHITECTURE:
Exposes TCO Audit's deterministic 36-month SaaS TCO engine and URL readiness
heuristics directly inside AI coding & operations assistants (Claude Desktop,
Cursor, Windsurf, Cline, Antigravity) using ONLY the Python 3 standard library.

WHY ZERO EXTERNAL DEPENDENCIES:
Third-party MCP packages routinely fail to start when users lack matching
virtualenv/uv/pip setups. Implementing the official MCP stdio JSON-RPC 2.0
handshake (`initialize`, `tools/list`, `tools/call`) in pure stdlib guarantees
100% first-run reliability on macOS, Linux, and Windows.
============================================================================
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SERVER_INFO = {
    "name": "tcoaudit-mcp",
    "version": "1.1.0"
}

# ECB reference rate checked 2026-12-03 (matches site/rate-cards.md and site/tools/tco-calculator.js)
EUR_TO_USD_RATE = 1.0827

TOOLS = [
    {
        "name": "calculate_saas_tco",
        "description": "Calculate 12- and 36-month B2B SaaS Total Cost of Ownership comparing Zapier and an illustrative contact-priced CRM against Make.com, n8n Cloud (EUR), Railway Pro infrastructure, Brevo, and Systeme.io.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "monthly_tasks": {"type": "integer", "description": "Monthly billable automation steps/credits (e.g. 50000)"},
                "steps_per_workflow": {"type": "integer", "description": "Average billed steps per workflow run (default 5)"},
                "contacts": {"type": "integer", "description": "Active CRM/email contacts (e.g. 25000)"},
                "emails_per_contact": {"type": "integer", "description": "Monthly emails sent per contact (default 4)"}
            },
            "required": ["monthly_tasks", "contacts"]
        }
    },
    {
        "name": "check_url_geo_readiness",
        "description": "Inspect a public website URL for time to response headers (a TTFB proxy), canonical tag, JSON-LD script block presence, and optional /llms.txt availability.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Public website domain or https:// URL to inspect"}
            },
            "required": ["url"]
        }
    }
]


def estimate_make_monthly_usd(credits: int) -> float:
    """Published Make.com Core/Pro monthly USD tiers checked 2026-12-04."""
    if credits <= 10000:
        return 10.59
    if credits <= 20000:
        return 18.82
    if credits <= 40000:
        return 34.12
    if credits <= 80000:
        return 64.71
    if credits <= 150000:
        return 116.47
    if credits <= 300000:
        return 214.31
    return 482.67


def estimate_n8n_cloud_monthly_eur(executions: int) -> float:
    """Published n8n Cloud monthly EUR tiers checked 2026-12-04 (Pro-2 + €2/1k above 50k)."""
    if executions <= 2500:
        return 24.0
    if executions <= 10000:
        return 60.0
    if executions <= 50000:
        return 145.0
    extra_k = (executions - 50000 + 999) // 1000
    return 145.0 + extra_k * 2.0


def estimate_railway_pro_infra_usd(executions: int) -> int:
    """Illustrative Railway Pro infrastructure monthly USD (enforces $20/mo Pro floor; excludes setup/admin labor)."""
    if executions <= 10000:
        return 20
    if executions <= 20000:
        return 22
    if executions <= 40000:
        return 28
    return 44


def run_tco_tool(args: dict) -> str:
    tasks = max(1000, int(args.get("monthly_tasks", 50000)))
    steps = max(1, int(args.get("steps_per_workflow", 5)))
    executions = (tasks + steps - 1) // steps
    contacts = max(500, int(args.get("contacts", 25000)))
    freq = max(1, int(args.get("emails_per_contact", 4)))
    emails = contacts * freq

    zapier = 49 if tasks <= 2000 else 103 if tasks <= 10000 else 299 if tasks <= 50000 else 489 if tasks <= 100000 else 739 if tasks <= 200000 else 1189
    make_usd = estimate_make_monthly_usd(tasks)
    n8n_eur = estimate_n8n_cloud_monthly_eur(executions)
    n8n_usd = round(n8n_eur * EUR_TO_USD_RATE, 2)
    railway_usd = estimate_railway_pro_infra_usd(executions)

    legacy_crm = 60 if contacts <= 2500 else 135 if contacts <= 10000 else 310 if contacts <= 25000 else 480
    brevo = 25 if emails <= 20000 else 55 if emails <= 60000 else 69 if emails <= 100000 else 199
    systeme = 0 if contacts <= 2000 else 17 if contacts <= 5000 else 47 if contacts <= 10000 else 97

    legacy_36m = round((zapier + legacy_crm) * 36, 2)
    opt_36m = round((min(make_usd, n8n_usd, railway_usd) + min(brevo, systeme)) * 36, 2)
    saved = max(0.0, round(legacy_36m - opt_36m, 2))

    return (
        f"TCO Audit 36-Month Model (https://tcoaudit.com/tco-calculator)\n"
        f"- Workload: {tasks:,} billable steps ({executions:,} full n8n runs) | {contacts:,} contacts ({emails:,} emails/mo)\n"
        f"- Modeled Legacy 36m Baseline (excl. tax/labor): ${legacy_36m:,.2f}\n"
        f"- Lowest Modeled 36m Infra/Subscription Stack (excl. setup & admin labor): ${opt_36m:,.2f} (Delta: ${saved:,.2f})\n"
        f"- Monthly Breakdown: Zapier ~${zapier} | Make Core/Pro ${make_usd:.2f} | n8n Cloud €{n8n_eur:.0f} (~${n8n_usd:.2f} @ ECB 1.0827) | Railway Pro infra ${railway_usd} ($20 floor) | "
        f"Illustrative Legacy CRM ${legacy_crm} | Brevo ${brevo} | Systeme.io ${systeme}\n"
        f"- Rate-card provenance: https://tcoaudit.com/rate-cards.md (Make/n8n checked 2026-12-04; add setup & ops labor for self-hosted comparisons)\n"
        f"- Provisioning (FTC Notice: partner links at $0 extra cost):\n"
        f"  * Railway Pro ($20 Starter Credit): https://tcoaudit.com/go/cloud-deploy?src=mcp&asset=tco_tool\n"
        f"  * n8n Cloud: https://tcoaudit.com/go/workflow-cloud?src=mcp&asset=tco_tool\n"
        f"  * Make.com: https://tcoaudit.com/go/visual-flow?src=mcp&asset=tco_tool\n"
        f"  * Systeme.io ($0 Free / $97 Unlimited): https://tcoaudit.com/go/funnel-engine?src=mcp&asset=tco_tool\n"
        f"  * Brevo Volume SMTP/CRM: https://tcoaudit.com/go/smtp-relay?src=mcp&asset=tco_tool"
    )


def run_geo_audit_tool(args: dict) -> str:
    raw = str(args.get("url", "")).strip()
    if not raw:
        return "Error: Provide a non-empty public URL."
    target = raw if raw.startswith(("http://", "https://")) else f"https://{raw}"
    parsed = urllib.parse.urlparse(target)
    host = (parsed.hostname or "").lower()
    if not host or "." not in host or host in {"localhost", "127.0.0.1", "0.0.0.0"}:
        return "Error: Only public internet domains are permitted."

    headers = {"User-Agent": "TCOAudit-MCP/1.0 (+https://tcoaudit.com)"}
    try:
        req = urllib.request.Request(target, headers=headers)
        started_at = time.perf_counter()
        with urllib.request.urlopen(req, timeout=8) as resp:
            # urlopen has parsed the response headers, but the HTML sample has not been read.
            # This is a TTFB proxy, not a measurement of the exact arrival of the first byte.
            response_headers_ms = int((time.perf_counter() - started_at) * 1000)
            body = resp.read(120000).decode("utf-8", errors="ignore")
    except Exception as exc:
        return f"Unable to fetch {target}: {exc}"

    has_llms = False
    try:
        llms_req = urllib.request.Request(f"{parsed.scheme}://{parsed.netloc}/llms.txt", method="HEAD", headers=headers)
        with urllib.request.urlopen(llms_req, timeout=5) as lresp:
            has_llms = 200 <= lresp.status < 300
    except Exception:
        has_llms = False

    has_canonical = 'rel="canonical"' in body.lower() or "rel='canonical'" in body.lower()
    has_jsonld = "application/ld+json" in body.lower()
    # Apply the existing 800 ms threshold to the response-header timing proxy.
    score = 100 - (30 if response_headers_ms > 800 else 0) - (30 if not has_canonical else 0) - (30 if not has_jsonld else 0) - (10 if not has_llms else 0)

    return (
        f"URL Technical Check for {parsed.netloc}: {max(0, score)}/100\n"
        f"- Time to response headers: {response_headers_ms} ms (TTFB proxy; scoring target <=800 ms) | Canonical: {has_canonical} | JSON-LD Block Found: {has_jsonld} | Optional /llms.txt: {has_llms}\n"
        f"- Note: Checks public HTML/headers only; does not execute JS or validate Schema.org rich-result eligibility.\n"
        f"- Optional Partner Tools (FTC Notice: partner links via tcoaudit.com):\n"
        f"  * Site Crawl & Keyword Audit (Semrush): https://tcoaudit.com/go/seoaudit?src=mcp&asset=geo_tool\n"
        f"  * Managed NVMe Hosting (Cloudways): https://tcoaudit.com/go/nvme-hosting?src=mcp&asset=geo_tool"
    )


def handle_rpc_request(msg: dict) -> dict | None:
    method = msg.get("method")
    msg_id = msg.get("id")

    # JSON-RPC notifications have no `id` and expect no response
    if msg_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO
            }
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"tools": TOOLS}
        }

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name == "calculate_saas_tco":
            text = run_tco_tool(arguments)
        elif name == "check_url_geo_readiness":
            text = run_geo_audit_tool(arguments)
        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Unknown tool: {name}"}
            }
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": text}],
                "isError": False
            }
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"}
    }


def main() -> None:
    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            payload = json.loads(stripped)
            response = handle_rpc_request(payload)
            if response is not None:
                sys.stdout.write(json.dumps(response) + "\n")
                sys.stdout.flush()
        except json.JSONDecodeError:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
