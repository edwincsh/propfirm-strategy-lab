# Event calendars

These two files are lists of official publication dates, kept with the header lines from the original export.

| File | What | Source |
|---|---|---|
| `cpi_alfred.txt` | Release dates of the Consumer Price Index | ALFRED (Federal Reserve Bank of St. Louis), https://alfred.stlouisfed.org |
| `nfp_alfred.txt` | Release dates of the Employment Situation (jobs report) | same |

The files themselves say: "This data may be copyrighted. Please refer to the Terms of Use: https://fred.stlouisfed.org/legal#fred-terms-faq". The underlying releases are BLS publications. Re-export them from ALFRED if you want to refresh or verify them.

FOMC meeting dates used by the search live in `propfirm_lab/fastpass/fomc.py`. They were typed from the Federal Reserve's published meeting calendars, not from ALFRED.
