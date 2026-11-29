# Dashboard revision — 16 Nov 2026

Display-only changes. No model, pipeline, data or result file was altered.

## Fixed
1. **Attention levels** now describe what the pipeline does (`run_asof.py`): 0–1 signals = lower, 2 = elevated, 3+ = high.
   Previously the page said Elevated = "one or more" and Lower = "none", which was wrong for the 12 stocks with exactly one signal.
2. **Extreme-move chance** is defined next to the numbers and shown relative to the other 49 stocks
   ("higher than 82% of Nifty 50 stocks"); the page explains why longer horizons are always higher.
3. **"Below 1-year high"** now reads as a drop (−14.3%) and uses `math.exp` instead of a hard-coded constant.
4. **One volatility unit.** Overview and Explore both show horizon-scaled "expected swing"; annualized values are in an expander.
5. **Linked company selector** on Overview, Explore and News (shared `st.session_state["sel_ticker"]`).
6. **Overview cards** replaced: need attention, rising volatility, market volatility vs 1-year median, top volatility sender.
   The three-bar chart was replaced by "attention by sector"; the sector table by a diverging bar chart.
7. **Network map colours were inverted** (`coolwarm_r`): the biggest net transmitters were drawn blue although the legend said red.
8. **Theme**: `.streamlit/config.toml` carries the dark theme; the CSS now only styles the custom cards. Charts use a matching dark palette.
9. **Research tab** shows configuration and timestamps as tables; each document has its own expander.
10. Removed the auto-refresh page reload (it reset selections); data reloads every 5 minutes or with the Refresh button.

## Added
- "See all 50 companies": sortable table, sector filter, CSV download.
- `_stretch()` helper so full-width tables and charts work on both older and newer Streamlit releases.
- Regression test for the attention-level wording and the network colour legend.

## Second pass (20 Nov 2026)
- **Exact event definition** on the page: a daily move, up or down, larger than 3 x the stock's own trailing 252-session standard deviation
  (as in `src/prediction/extreme_event_models.py`). The chance is the probability of *at least one* such day in the horizon;
  the page now says it is not the probability of losing money and says nothing about direction.
- **Ranking wording:** each stock is compared with the other 49 ("higher than 82% of the other Nifty 50 stocks").
- **"Data as of" strip** on Overview: prices, forecasts, connectedness, F&O ban list and news each show their own latest date.
- **Calendar staleness warning:** if the price date is more than 4 days before today, or an input is older than the prices, Overview says so.
  (The old banner only compared the price date with the forecast run date, so it stayed silent on old forecasts.)

## Before you submit
The forecast files are dated 2026-11-05. Refresh them on a machine with internet access (`python src/automation/daily_job.py --force`: prices, ban list, news, connectedness and forecasts in order;
`python run_all.py --steps asof` alone refreshes only the forecasts, not connectedness or news), then re-check any numbers quoted in the report.

## Not done
Compare-two-stocks view and per-stock sparklines. Still to do on your machine: open the app in a real browser and check every tab.

## Shock transmission: table view (supervisor request)
Presentation only. No VAR, GFEVD, Diebold-Yilmaz, model, pipeline or result file was changed.
- **Market connections > stock level** now opens on a **Table** view (selector: Table / Network Graph). Network Graph shows the existing graph unchanged.
- **Stock-to-stock matrix:** 50 x 50, rows = From (sending), columns = To (receiving), cells = % of the receiver's 10-day forecast-error variance
  explained by shocks from the sender. Built from `results/connectedness_stock_pairwise_latest.csv`, which stores row i / column j = share of
  i's variance due to j, so it is **transposed** for display. The file's diagonal (own-variance share, e.g. 28.5) is blanked in the display only.
- **Net transmission ranking:** Rank, Stock, Sector, Transmitted (pp), Received (pp), Net (pp), highest net first.
- **Sector level is unchanged** and still shows its network graph. The level selector was relabelled "Sector level / Stock level" and now defaults to Stock level.
- `transmission_totals()` did not exist in the project, so `data_access.py` gained `transmission_totals()` and `transmission_matrix()`.
  They use the same formula as `network_fig()` and `rolling_connectedness.py` (diagonal removed, TO = column sums, FROM = row sums, NET = TO - FROM)
  and match the saved `connectedness_stock_net.csv` to 1e-13. No existing function was edited.
- Tests added to `tests/run_tests.py`; `tests/streamlit_stub_run.py` can now force a radio choice via the `MM_RADIO` environment variable.

## Follow-up: transmitters only, no +/- sign
- The **stock matrix and the stock network graph now show only net transmitters** (stocks whose transmitted shocks exceed the shocks they
  receive, judged on the full 50-stock matrix): 23 of 50 in the 5 Nov 2026 data. Cell values and node sizes are unchanged; the graph's
  "strongest 10% of pairs" threshold is now taken among the shown stocks. The ranking table still lists all 50 stocks.
  Implemented as an opt-in `only_transmitters` flag on `transmission_matrix()` and `network_fig()`; default behaviour and the sector graph are pixel-identical to before.
- The "±" sign was removed from expected-swing values and column names (for example 10.0% instead of ±10.0%).
- The **net transmission ranking table** now also lists only the net transmitters (23 rows, ranks 1-23), matching the matrix.
  Transmitted, Received and Net are still measured against all 50 stocks.
- **Revised again:** the ranking table was removed. The Table view is now a single-stock view of the stock-to-stock matrix:
  pick a stock and the matrix shows one row, what that stock sends (From) to each of the other 49 stocks (To), strongest first,
  with one shading scale shared across all stocks. Values come from the same pairwise matrix (`da.transmission_from()`); nothing is recalculated.
  The Network Graph view (net transmitters only at stock level) and the sector level are unchanged.
