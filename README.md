# MalkaanTocksList — Four Chartink Filters

This repository package runs the four public Chartink saved screeners and captures their current results dynamically.

## Included saved filters

1. GFS filter: https://chartink.com/screener/gfs-55555555555556598
2. System 1: https://chartink.com/screener/system-1-31206
3. Value Buy: https://chartink.com/screener/valuebuy-72
4. Advance GFS Cash Stocks: https://chartink.com/screener/advancegfscashstocks-2

The Python runner keeps up to 100 rows per screener and writes:
- `gfs_dashboard_latest.xlsx` — dashboard summary plus a sheet for each filter and raw returned fields.
- `gfs_dashboard_latest.json` — full machine-readable captured results.

## Create your new GitHub repository

1. Create a new repository on GitHub (for example, `Malkaan-Stock-Screener`).
2. Extract this ZIP on your phone/computer.
3. Upload the **contents** of the extracted folder into the repository root. Keep the `.github/workflows/refresh.yml` folder structure exactly as shown; the workflow file must be at that path.
4. Open the repository's **Actions** tab.
5. Select **Refresh MalkaanTocksList**, tap **Run workflow**, and confirm.
6. When the run completes, open it and download the `malkaan-stock-dashboard-latest` artifact.

## Important notes

- The workflow also runs on weekdays on a schedule during the approximate NSE trading session. GitHub may delay scheduled runs.
- The script uses browser automation to request current Chartink screener results; it does not hard-code stock rows.
- These are public screener URLs. If Chartink changes its page/network behaviour or blocks automated requests, the run may need adjustment.
- An empty result from a filter is not treated as proof that the filter is broken; check the run log for each filter's status and row count.
