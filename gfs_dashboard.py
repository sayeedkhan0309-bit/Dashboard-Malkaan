#!/usr/bin/env python3
"""MalkaanTocksList: capture live Chartink screener results with diagnostics.

Captures Chartink's process response regardless of response content-type, and
falls back to the rendered result table. Writes Excel, JSON, and diagnostics.
"""
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from playwright.async_api import async_playwright

SCREENS = [
    ("GFS_55555555555556598", "https://chartink.com/screener/gfs-55555555555556598"),
    ("System_1_31206", "https://chartink.com/screener/system-1-31206"),
    ("ValueBuy_72", "https://chartink.com/screener/valuebuy-72"),
    ("AdvanceGFSCashStocks_2", "https://chartink.com/screener/advancegfscashstocks-2"),
]
MAX_ROWS_PER_SCREENER = 100
FIXED_COLUMNS = ["Sr", "Symbol", "Stock/Index Name", "BSE Code", "% Change", "Close", "Volume"]
OUT_XLSX = Path("gfs_dashboard_latest.xlsx")
OUT_JSON = Path("gfs_dashboard_latest.json")
OUT_LOG = Path("chartink_diagnostics.txt")


def pick(rec, *keys):
    for key in keys:
        if key in rec and rec[key] not in (None, ""):
            return rec[key]
    return ""


def fixed_view(records):
    return [{
        "Sr": i,
        "Symbol": pick(r, "nsecode", "symbol", "code", "NSECode"),
        "Stock/Index Name": pick(r, "name", "stock_name", "company_name"),
        "BSE Code": pick(r, "bsecode", "bse_code", "BSECode"),
        "% Change": pick(r, "per_chg", "percent_change", "pchange", "% Change"),
        "Close": pick(r, "close", "Close", "price"),
        "Volume": pick(r, "volume", "Volume"),
    } for i, r in enumerate(records, 1)]


async def extract_dom_table(page):
    """Fallback for cases where Chartink renders rows but response capture differs."""
    tables = page.locator("table")
    for ti in range(await tables.count()):
        table = tables.nth(ti)
        headers = await table.locator("thead tr th").all_text_contents()
        rows = await table.locator("tbody tr").all()
        if not rows:
            continue
        clean_headers = [h.strip() for h in headers]
        if not clean_headers:
            continue
        found = []
        for row in rows:
            cells = [c.strip() for c in await row.locator("th,td").all_text_contents()]
            if not cells or (len(cells) == 1 and not cells[0]):
                continue
            if len(cells) == len(clean_headers):
                found.append(dict(zip(clean_headers, cells)))
        if found:
            return found[:MAX_ROWS_PER_SCREENER]
    return []


async def run_screen(page, title, url, diagnostics):
    captured = []
    response_meta = []
    page_errors = []

    def on_page_error(error):
        page_errors.append(str(error))

    def on_request_failed(request):
        if "chartink.com" in request.url:
            diagnostics.append(f"REQUEST_FAILED [{title}] {request.method} {request.url} :: {request.failure}")

    def on_response(response):
        async def inspect_response():
            try:
                req = response.request
                if "chartink.com" not in response.url:
                    return
                if req.resource_type not in ("xhr", "fetch") and "process" not in response.url.lower():
                    return
                ctype = response.headers.get("content-type", "")
                meta = f"{response.status} {req.method} {response.url} content-type={ctype}"
                response_meta.append(meta)
                body_text = await response.text()
                try:
                    payload = json.loads(body_text)
                except Exception:
                    return
                if isinstance(payload, dict) and isinstance(payload.get("data"), list):
                    captured.append(payload)
                    diagnostics.append(
                        f"JSON_CAPTURED [{title}] status={response.status} rows={len(payload['data'])} url={response.url}"
                    )
            except Exception as exc:
                diagnostics.append(f"RESPONSE_INSPECT_ERROR [{title}] {type(exc).__name__}: {exc}")
        asyncio.create_task(inspect_response())

    page.on("response", on_response)
    page.on("pageerror", on_page_error)
    page.on("requestfailed", on_request_failed)

    try:
        try:
            nav = await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            diagnostics.append(f"NAVIGATION [{title}] status={nav.status if nav else 'no response'} url={page.url}")
        except Exception as exc:
            diagnostics.append(f"NAVIGATION_ERROR [{title}] {type(exc).__name__}: {exc}")

        # Allow the screener's own client-side request to complete.
        await page.wait_for_timeout(18000)

        # Some page versions require the user-facing scan action to initiate refresh.
        if not captured:
            for locator in (
                page.get_by_role("button", name=re.compile(r"run\s*scan", re.I)),
                page.get_by_text(re.compile(r"^run\s*scan$", re.I)),
            ):
                try:
                    if await locator.count() and await locator.first.is_visible():
                        await locator.first.click(timeout=3000)
                        diagnostics.append(f"CLICKED_RUN_SCAN [{title}]")
                        await page.wait_for_timeout(18000)
                        break
                except Exception:
                    pass

        await page.wait_for_timeout(3000)

        if captured:
            payload = captured[-1]
            records = [x for x in payload["data"] if isinstance(x, dict)][:MAX_ROWS_PER_SCREENER]
            method = "network-json"
        else:
            records = await extract_dom_table(page)
            method = "rendered-html-table" if records else None

        if not records:
            body = (await page.locator("body").inner_text())[:2500]
            diagnostics.append(f"NO_DATA_DIAGNOSTIC [{title}]")
            diagnostics.extend(f"  RESPONSE: {x}" for x in response_meta[-20:])
            diagnostics.extend(f"  PAGE_ERROR: {x}" for x in page_errors[-10:])
            diagnostics.append(f"  BODY_TEXT: {body!r}")
            status = "NO_LIVE_RESPONSE_CAPTURED"
        else:
            status = "OK"

        fields, seen = [], set()
        for record in records:
            for key in record:
                if key not in seen:
                    seen.add(key)
                    fields.append(key)

        return {
            "title": title, "url": url, "status": status,
            "capture_method": method, "records": records, "raw_fields": fields,
            "response_metadata": response_meta,
        }
    finally:
        page.remove_listener("response", on_response)
        page.remove_listener("pageerror", on_page_error)
        page.remove_listener("requestfailed", on_request_failed)


async def main():
    extracted_at = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds")
    diagnostics = [
        f"MalkaanTocksList diagnostics — {extracted_at}",
        "The log records response status/content type and page errors; it does not store cookies or tokens."
    ]

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 1000},
            user_agent=("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"),
        )
        page = await context.new_page()
        page.set_default_timeout(10000)

        results = []
        for title, url in SCREENS:
            print(f"Running: {title} ...", flush=True)
            result = await run_screen(page, title, url, diagnostics)
            result["extracted_at"] = extracted_at
            results.append(result)
            print(
                f"  {result['status']} | rows={len(result['records'])} "
                f"| fields={len(result['raw_fields'])} | method={result['capture_method']}",
                flush=True,
            )
        await browser.close()

    with pd.ExcelWriter(OUT_XLSX, engine="openpyxl") as writer:
        pd.DataFrame({
            "Field": ["Extracted at", "Timezone", "Screeners", "Maximum rows per screener", "Mode"],
            "Value": [extracted_at, "Asia/Kolkata", len(results), MAX_ROWS_PER_SCREENER,
                      "Live browser network capture with rendered-table fallback"],
        }).to_excel(writer, sheet_name="Dashboard", index=False)

        for result in results:
            safe = re.sub(r"[:\\/?*\\[\\]]", "_", result["title"])[:31]
            pd.DataFrame(fixed_view(result["records"]), columns=FIXED_COLUMNS).to_excel(
                writer, sheet_name=safe, index=False
            )
            raw_name = (safe[:25] + "_raw")[:31]
            pd.DataFrame(result["records"]).to_excel(writer, sheet_name=raw_name, index=False)

    output = {
        "extracted_at": extracted_at, "timezone": "Asia/Kolkata",
        "max_rows_per_screener": MAX_ROWS_PER_SCREENER,
        "screeners": results, "fixed_columns": FIXED_COLUMNS,
    }
    OUT_JSON.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_LOG.write_text("\\n".join(diagnostics) + "\\n", encoding="utf-8")

    print("\\n=== MALKAANTOCKSLIST DASHBOARD ===")
    print(f"Extracted: {extracted_at}")
    for result in results:
        print(f"\\n## {result['title']} — {result['status']}")
        frame = pd.DataFrame(fixed_view(result["records"]), columns=FIXED_COLUMNS)
        print("(No live rows captured)" if frame.empty else frame.to_string(index=False))
    print(f"\\nSaved: {OUT_XLSX.resolve()}")
    print(f"Saved: {OUT_JSON.resolve()}")
    print(f"Saved: {OUT_LOG.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
