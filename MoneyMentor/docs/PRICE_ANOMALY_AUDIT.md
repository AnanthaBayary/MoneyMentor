# Historical price discontinuity audit

This audit distinguishes corporate-action structural breaks from vendor price-basis inconsistencies. Original TRENT vendor data is preserved in `data/raw/source_archive/TRENT_NS_vendor_mixed_basis_before_fix_2026-11-05.csv`.

| Stock/date | Original observed return | Finding | Current treatment |
|---|---:|---|---|
| TMPV, 2025-10-14 | -40.2% | Corporate-action structural break: NSE records a demerger effective/ex-date of 14-Oct-2025. | Keep the event-day return masked for ordinary risk labels/connectedness. It is not a normal one-day loss. |
| TRENT, 2025-12-31 to 2026-01-01 | -33.05% | Mixed vendor adjustment basis across the year boundary. The independent adjusted history shows 31-Dec-2025 close ₹2,852.68 and 01-Jan-2026 close ₹2,864.95 (+0.43%). The supplied project history had ₹4,272.69 and ₹2,860.71. The 1.5 factor matches TRENT's official 1:2 bonus adjustment factor. | **Corrected:** all TRENT OHLC prices before 01-Jan-2026 divided by 1.5; volume multiplied by 1.5 to align the adjusted share basis. The 01-Jan-2026 row is unchanged. Original source file is backed up. TRENT is no longer masked. |
| ADANIENT, 2015-06-03 | -38.7% | Corporate-action structural break: a demerger of ports, power and transmission businesses was effective around this date. Local Open/High near Rs 294 conflicts with Low/Close near Rs 55-56. | Keep return masked and exclude 03-Jun-2015 High/Low from Model B `rng21` and connectedness range calculations. Preserve original raw row. |

## TRENT correction details

The source file uses Yahoo-derived auto-adjusted OHLCV. Its TRENT series changes adjustment basis between 31-Dec-2025 and 01-Jan-2026: the close changes from ₹4,272.6865 to ₹2,860.7061 (-33.0467%). EquityPandit's independently published adjusted history reports ₹2,852.68 to ₹2,864.95 (+0.43%) on the same dates. Its surrounding dates also show the same 1.5 price-basis difference before the boundary, not a one-row typo. The independent source's volumes are on the unadjusted share-count basis before the boundary and the Yahoo-derived series has the corresponding 1.5 volume-basis difference after the boundary.

NSE Clearing circular NCL/CMPT/74492 specifies TRENT's 1:2 bonus issue, adjustment factor 1.5 and ex-date 04-Jun-2026. The project normalizes the pre-01-Jan-2026 segment to the same post-bonus basis already used from 01-Jan-2026 onward:

- `Open`, `High`, `Low`, `Close`: multiply rows dated before 01-Jan-2026 by `2/3`.
- `Volume`: multiply rows dated before 01-Jan-2026 by `1.5` to retain a consistent adjusted-share volume basis.
- 01-Jan-2026 onward: unchanged.

This transforms the 31-Dec-2025 close from ₹4,272.6865 to ₹2,848.4577 and the close-to-close return to approximately +0.43%. The transformation is applied to all pre-boundary TRENT observations, not just the event-day row, so the historical series has one consistent basis. The original file is retained as a backup, the operation is idempotent, and the price updater applies the same normalization to any future full TRENT re-download if the mixed-basis signature recurs.

The adjustment factor is supported by the official NSE Clearing corporate-action circular and the boundary comparison is corroborated by an independent adjusted historical series. The daily NSE bhavcopy itself was not downloaded in this build, so the report does not claim an official daily-bhavcopy match. If the university supervisor requires primary daily-file evidence, append the NSE CM-UDiFF bhavcopy for 31-Dec-2025 and 01-Jan-2026. The code correction is nevertheless reproducible and documented.

## Other events

TMPV and ADANIENT should not be described as ordinary market crashes. A demerger changes what one listed share represents; a price-only series does not include the value of securities distributed to shareholders. To calculate total shareholder return across those dates, the value of resulting securities must be included.

## External evidence

- NSE Clearing circular, TRENT 1:2 bonus, factor 1.5, ex-date 04-Jun-2026: https://www.archive.nseclearing.in/content/circulars/CMPT74492.pdf
- NSE circular on TRENT bonus adjustment: https://nsearchives.nseindia.com/content/circulars/FAOP74527.pdf
- Independent adjusted historical series, including 29-Dec-2025 through 02-Jan-2026: https://www.equitypandit.com/historical-data/trent
- NSE TRENT quote/corporate-action page: https://www.nseindia.com/get-quote/equity/TRENT/Trent-Limited
- NSE TMPV quote/corporate-action page: https://www.nseindia.com/get-quotes/equity?symbol=TMPV
- NSE circular on Tata Motors demerger adjustment (03-Oct-2025): https://nsearchives.nseindia.com/content/circulars/FAOP70615.pdf
- MSEI corporate-action record for ADANIENT Scheme of Arrangement: https://www.msei.in/corporates/corporate-securities-information/corporate-update/default?symbol=ADANIENT&type=4&vmode=vm
- Business Standard/PTI report on the ADANIENT demerger price adjustment (03-Jun-2015): https://www.business-standard.com/article/pti-stories/adani-enterprises-shares-fall-on-demerger-115060300960_1.html

## Status

TRENT's mixed price/volume basis has been normalized in the project data and the event-day return is no longer masked. The original downloaded TRENT file is preserved. The daily NSE bhavcopy was not downloaded; this is disclosed rather than represented as completed. TMPV and ADANIENT remain masked for their documented demerger structural breaks.
