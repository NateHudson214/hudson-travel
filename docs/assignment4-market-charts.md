# Assignment 4.1 Step 6: synchronized candlestick and volume charts

This guide records its implementation milestone. See the [Step 7 integrated
requirements/evidence review](assignment4-final-review.md) for the current outcome
and limits; earlier statements about future steps are historical.

## Library review and dependency scope (November 12, 2026)

Selected `lightweight-charts` **5.3.0**, verified against the npm registry and the
current TradingView documentation. Its required dependency is `fancy-canvas`
**2.1.0**. These are the only new lockfile package records; existing locked
packages are unchanged. No backend dependency, feed contract or persistence
change is part of this step. Existing frontend installations may still differ
from earlier reviewed lockfile versions; this task does not upgrade those tools.

Primary references reviewed:

- [Getting started, series and attribution](https://tradingview.github.io/lightweight-charts/docs)
- [Panes](https://tradingview.github.io/lightweight-charts/docs/panes)
- [Series setData/update semantics](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/ISeriesApi)
- [Chart resizing, crosshair and removal](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IChartApi)
- [Pane stretch factors](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IPaneApi)
- [Time-scale viewport controls](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/ITimeScaleApi)
- [TradingView NOTICE](https://github.com/tradingview/lightweight-charts/blob/master/NOTICE)

The chart retains TradingView's attribution logo and displays the notice/link:
TradingView Lightweight Charts™ — Copyright (с) 2025 TradingView, Inc.
https://www.tradingview.com/. The chart package uses Apache-2.0; fancy-canvas
declares MIT. Package license metadata and supplied license files remain in the
installed packages. No external TradingView quote service is called; the library
renders the application's own verified observations locally.

## Data and presentation

`MarketCharts.vue` consumes the existing Market view's accepted candle-head
collection and replay phase. It creates one chart with a candlestick series in
pane 0 and a histogram in pane 1, sharing the same UTC time axis and crosshair
time. Native panes avoid two independent time scales and synchronization loops.
Price/volume scales remain independent, with an initial 3:1 pane-height ratio.
Users may pan, zoom, resize the pane divider and select Fit all candles.

`frontend/src/api/marketChart.js` is presentation-only. It does not change the
WebSocket client, source observations, IDs, revisions, cursor or SQLite records.
The projection sorts by candle opening timestamp, selects the newest revision
for repeated timestamps, and ignores non-accepted audit records defensively.
Both series receive exactly the same ordered timestamps. Volume is the latest
reported candle snapshot, never a sum of overlapping observations. Zero volume
is plotted as zero when supplied. No missing candles are fabricated or filled.
The time scale can compress gaps in the observed series; bar adjacency is not
proof of continuous trading or exchange-session coverage.

Full `setData` replacements handle late insertion and historical correction
without violating the latest-bar restrictions of ordinary `update`. Updates are
coalesced to one animation frame, and unchanged snapshots do not repaint. During
initial replay, the chart fits accumulated history; replay completion fits the
final data once. Later changes preserve a user-selected absolute time window.
If the user was following the right edge, it follows new data while retaining
the current logical span. Fit all candles explicitly restores the full view.
This favors correctness over incremental optimization for the current local
dataset; large histories require profiling before a performance claim.

Faded candle bodies/volume bars and amber outlines indicate provisional candles.
Solid candles can be complete by inference; they are not guaranteed immutable.
The inspector reports the selected candle's original price strings, volume,
revision and explicit completion basis. A correction refreshes selected metadata.
When not inspecting a point, it shows the latest candle. UTC chart times are
explicitly labeled; the existing stored table continues to use browser-local
date formatting. Browser numeric conversion is used only for drawing; exact
stored decimal strings remain in the inspector/table. No arbitrary-precision
rendering claim is made.

The existing source, symbol, connection, provider availability and age cards stay
above the chart. Provider outage does not erase charted history or imply socket
disconnection. Cached/replay/caught-up labels remain the Step 5 client's labels;
the chart does not redefine freshness. Source-update time/age remain Unknown
when the feed has no per-candle update timestamp.

## Resize, accessibility and cleanup

The chart container has responsive height and full available width. A scoped
ResizeObserver resizes the chart for nonzero dimensions and ignores hidden/zero
containers. Unmount cancels pending animation frames, disconnects the observer,
unsubscribes the crosshair handler and calls `chart.remove()` exactly once. Late
resize/crosshair callbacks do no work after disposal. Leaving Market also retains
the existing WebSocket/timer cleanup.

If chart construction or rendering fails, a visible error directs the user to
the stored table; a partial chart is removed rather than displayed as complete.
The existing accessible table and text inspector remain alternatives to the
canvas. Broad screen-reader, keyboard-chart and cross-browser accessibility
coverage has not been established. Small scoped hover rules prevent the chart's
Fit control and existing Market buttons inheriting an unreadable global hover
background; travel/skills styles are unchanged.

## Verification

Thirteen new Node tests exercise aligned projection, late arrivals, deduplication,
revised volume replacement, provisional/inferred styling, exact-string preservation,
invalid values, batched replay, unchanged snapshots, replay completion, viewport
preservation/following, crosshair correction metadata, resize, cancellation,
single removal, empty history and render-failure fallback. They use controlled
chart/observer/frame APIs; browser rendering is checked separately.

Run from `frontend/`:

```sh
node --test src/api/marketChart.test.js
npm test
./node_modules/.bin/oxlint .
./node_modules/.bin/eslint . --no-cache
npm run build
```

The browser check used a clearly labeled synthetic journal in a temporary SQLite
database and a simulated Yahoo timeout. No external provider traffic occurred.
Initial history contained 29 candles. A test-only action appended the missing
historical candle, revised an inferred-complete candle's volume to 2500 and
revised the latest provisional candle to close 104.2/volume 3000/revision 2.
The UI showed 30 candles, one corrected point per timestamp, and matching volume
bars. The crosshair inspector showed the latest revision and provisional status.
Pan, wheel zoom, Fit and native pane rendering worked with no captured browser
errors. At a 390-pixel viewport, the chart resized to 316 pixels with no document
horizontal overflow. Viewport overrides were reset afterward.

The first test navigation encountered an older Step 5 cache at the same isolated
test origin; protocol validation stopped mismatched history. Explicit Rebuild
restored the new fixture. This is consistent with the documented requirement to
rebuild a browser cache after replacing its database, not a live-feed failure.

Navigating to Travel removed all market chart containers. The test backend
reported zero subscribers and no polling owner; returning to Market created one
chart container with 11 library-managed canvases, not accumulating old charts.
Both temporary test servers and the browser tab were stopped. The limited fixture
does not implement travel APIs; their behavior is covered by the existing
regression suites rather than this mock browser run.

![Controlled synthetic chart verification, not live Yahoo data](../evidence/assignment4-step6/controlled-market-charts.jpg)

Live Yahoo access remains unverified. This step proves controlled rendering and
reconciliation presentation, not actual market timeliness or trading accuracy.
Next: bounded live-feed verification, unavailable-feed demonstration and final
Assignment 4.1 documentation/evidence review before declaring completion.
