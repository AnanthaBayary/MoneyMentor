MoneyMentor Investor Edition – integrated UI update
======================================================

This package integrates the premium, beginner-focused Streamlit dashboard
into the existing MoneyMentor project.

What changed
------------
- Replaced app/dashboard.py with an investor-first interface.
- Navigation is simplified to Overview, Explore a stock, Market connections,
  News & events, and Research & methods.
- The Overview highlights monitored companies, attention levels, stock search,
  three forecast horizons, a monitoring shortlist and sector transmission.
- Detailed model explanations and company-specific indicators are expandable
  or placed in the Research & methods section.
- Existing data_access.py, model outputs, pipeline and source data are retained.
- The previous dashboard backup file was removed in the 20-Nov-2026 clean-up (the original upload still has it).

Run
---
From the project root:

    streamlit run app/dashboard.py

Refresh forecasts using the existing pipeline:

    python src/pipeline/run_asof.py

Then refresh the dashboard in the browser.

Verification
------------
Run:

    python tests/dashboard_display_check.py
    python tests/dashboard_smoke_check.py

These are automated stand-in checks, not a substitute for opening the app
in a real browser. Verify stock search, charts, responsive layout, news,
data dates and missing-data messages on the actual Windows machine.

Important
---------
The interface does not alter model calculations or market data. Risk labels
are monitoring indicators, not buy/sell recommendations. Forecasts are
estimates, not guaranteed outcomes. Vulnerability indicators remain
descriptive where source coverage is incomplete.

Revision 16-Nov-2026
--------------------
See docs/UI_REVISION_2026-11-16.md. Theme now comes from .streamlit/config.toml (start the app from the project root).
