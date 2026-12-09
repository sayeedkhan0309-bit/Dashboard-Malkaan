#!/usr/bin/env python3
"""
MalkaanTocksList - live Chartink dashboard for four saved screeners.

Outputs:
    gfs_dashboard_latest.xlsx
    gfs_dashboard_latest.json

The script opens each public Chartink screener in Chromium and captures its
current screener/process JSON response. It keeps up to 100 rows per screener
and preserves every field returned by Chartink in the raw Excel/JSON data.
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

FIXED_COLUMNS = [
    "Sr",
    "Symbol",
    "Stock/Index Name",
    "BSE Code",
    "% Change",
    "Close",
    "Volume",
]

OUT_XLSX = Path("gfs_dashboard_latest.xlsx")
OUT_JSON = Path("gfs_dashboard_latest.json")


def normalize_record(record):
    """Keep all original Chartink fields unchanged."""
    return record if isinstance(record, dict) else {}


def pick(rec, *keys):
    for key in keys:
        if key in rec and rec[key] not in (None, ""):
            return rec[key]
    return ""


def fixed_view(records):
    rows = []
    for i, record in enumerate(records, 1):
        rows.append({
            "Sr": i,
            "Symbol": pick(record, "nsecode", "symbol", "code", "NSECode"),
            "Stock/Index Name": pick(record, "name", "stock_name", "company_name"),
            "BSE Code": pick(record, "bsecode", "bse_code", "BSECode"),
            "% Change": pick(record, "per_chg", "percent_change", "pchange", "% Change"),
            "Close": pick(record, "close", "Close", "price"),
            "Volume": pick(record, "volume", "Volume"),
        })
    return rows


async def run_screen(page, title, url):
    captured = []

    async def on_response(response):
        try:
            if response.request.method.upper() != "POST":
                return
            if "screener/process" not in response.url.lower():
                return
            content_type = (response.headers.get("content-type") or "").lower()
            if "json" not in content_type:
                return
            body = await response.json()
            if isinstance(body, dict) and isinstance(body.get("data"), list):
                captured.append(body)
        except Exception:
            # Ignore unrelated or non-JSON responses.
            pass

    page.on("response", on_response)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)

        # Allow Chartink's client-side scan to execute and return live data.
        await page.wait_for_timeout(12000)
        for _ in range(6):
            if captured:
                break
            await page.wait_for_timeout(5000)

        if not captured:
            return {
                "title": title,
                "url": url,
                "status": "NO_LIVE_RESPONSE_CAPTURED",
                "records": [],
                "raw_fields": [],
            }

        # Use the latest captured response and enforce the 100-row limit.
        payload = captured[-1]
        records = [
            normalize_record(item)
            for item in payload.get("data", [])
            if isinstance(item, dict)
        ][:MAX_ROWS_PER_SCREENER]

        fields = []
        seen = set()
        for record in records:
            for key in record:
                if key not in seen:
                    seen.add(key)
                    fields.append(key)

        return {
            "title": title,
            "url": url,
            "status": "OK" if records else "OK_NO_ROWS",
            "records": records,
            "raw_fields": fields,
        }
    finally:
        # Prevent this screener's listener from capturing the next screener's data.
        page.remove_listener("response", on_response)


async def main():
    extracted_at = datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds")

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={"width": 1440, "height": 1000},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0 Safari/537.36"
            ),
        )
        page = await context.new_page()

        results = []
        for title, url in SCREENS:
            print(f"Running: {title} ...", flush=True)
            result = await run_screen(page, title, url)
            result["extracted_at"] = extracted_at
            results.append(result)
            print(
                f"  {result['status']} | rows={len(result['records'])} "
                f"| fields={len(result['raw_fields'])}",
                flush=True,
            )

        await browser.close()

    # Excel: one dashboard view and one complete raw-data sheet per screener.
    with pd.ExcelWriter(OUT_XLSX, engine="openpyxl") as writer:
        metadata = pd.DataFrame({
            "Field": ["Extracted at", "Timezone", "Screeners", "Maximum rows per screener", "Mode"],
            "Value": [
                extracted_at,
                "Asia/Kolkata",
                len(results),
                MAX_ROWS_PER_SCREENER,
                "Live browser/network capture",
            ],
        })
        metadata.to_excel(writer, sheet_name="Dashboard", index=False)

        for result in results:
            safe_name = re.sub(r"[:\\/?*\[\]]", "_", result["title"])[:31]
            pd.DataFrame(
                fixed_view(result["records"]),
                columns=FIXED_COLUMNS,
            ).to_excel(writer, sheet_name=safe_name, index=False)

            raw_name = (safe_name[:25] + "_raw")[:31]
            pd.DataFrame(result["records"]).to_excel(
                writer, sheet_name=raw_name, index=False
            )

    output = {
        "extracted_at": extracted_at,
        "timezone": "Asia/Kolkata",
        "max_rows_per_screener": MAX_ROWS_PER_SCREENER,
        "screeners": results,
        "fixed_columns": FIXED_COLUMNS,
    }
    OUT_JSON.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n=== MALKAANTOCKSLIST DASHBOARD ===")
    print(f"Extracted: {extracted_at}")
    for result in results:
        print(f"\n## {result['title']} — {result['status']}")
        frame = pd.DataFrame(
            fixed_view(result["records"]),
            columns=FIXED_COLUMNS,
        )
        print("(No live rows captured)" if frame.empty else frame.to_string(index=False))

    print(f"\nSaved: {OUT_XLSX.resolve()}")
    print(f"Saved: {OUT_JSON.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())
