# MalkaanTocksList — Four Chartink Filters

This package captures current results for four public Chartink saved screeners.

## Included filters
1. GFS: https://chartink.com/screener/gfs-55555555555556598
2. System 1: https://chartink.com/screener/system-1-31206
3. Value Buy: https://chartink.com/screener/valuebuy-72
4. Advance GFS Cash Stocks: https://chartink.com/screener/advancegfscashstocks-2

## Outputs
- `gfs_dashboard_latest.xlsx` — dashboard plus one fixed-view and one raw-data sheet per screener.
- `gfs_dashboard_latest.json` — captured records and metadata.
- `chartink_diagnostics.txt` — response status/content type, failed requests, page errors and a short page-text sample when no data is found.

The runner captures JSON responses from Chartink's browser requests regardless of content-type and has a rendered HTML table fallback. It keeps up to 100 records per filter.

## GitHub setup
Upload the extracted ZIP contents into the repository root, preserving `.github/workflows/refresh.yml`.
Then open **Actions → Refresh MalkaanTocksList → Run workflow**.
Download the `malkaan-stock-dashboard-latest` artifact from the completed run.

## Important
This is a diagnostic improvement, not a guarantee that Chartink will allow automated access from GitHub-hosted runners. If Chartink blocks the runner or changes its page/API behaviour, inspect `chartink_diagnostics.txt` before changing screener URLs or filters. No credentials, cookies, or CSRF tokens are written to the diagnostic file.
