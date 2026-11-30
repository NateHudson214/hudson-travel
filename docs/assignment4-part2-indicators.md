# Assignment 4.2 Step 2: pure SMA and crossover engine

Implemented November 18, 2026. This milestone implements backend calculations
only. No trading/accounting, API/stream integration, UI, new dependency, database
migration or startup behavior is added. [Step 1 plan](assignment4-part2-plan.md)
remains the roadmap; its design-only wording describes that earlier milestone.

## Primary standard-library reference review

Reviewed the current Python 3.14 documentation on November 18, 2026:

- [statistics.mean](https://docs.python.org/3.14/library/statistics.html#statistics.mean)
  defines arithmetic mean and supports homogeneous Decimal/Fraction data. Tests
  use Decimal inputs, not `fmean`, which converts to floating point.
- [fractions.Fraction](https://docs.python.org/3.14/library/fractions.html#fractions.Fraction)
  supports exact rational arithmetic and exact construction from Decimal values.
  A float constructor would preserve the float's binary value instead.
- [decimal contexts](https://docs.python.org/3.14/library/decimal.html#context-objects)
  control arithmetic precision, rounding and traps. A fresh context isolates
  presentation conversion from the caller's settings.

The fetched pages identified documentation version 3.14.10; local tests used
Python **3.14.7**. No Python/dependency installation or upgrade was performed.
These references establish numerical primitive semantics, not a vendor-defined
SMA trading strategy or a guarantee about Yahoo observations.

## Interface and exact arithmetic

`backend/app/market/indicators.py` exposes:

- `SMAConfig(fast=5, slow=20)`: frozen, strictly positive integer lengths,
  fast < slow; booleans and coerced strings/floats are rejected.
- `calculate_smas(records, config)`: reconstructs one journal prefix, then uses
  independent exact window sums for each completed candle endpoint.
- `SMAEngine(config)`: in-memory incremental projection. `apply(record)` and
  `extend(records)` consume ordered existing `ObservationRecord` values;
  `points` returns a tuple of frozen `IndicatorPoint` values and `cursor` the
  last scanned sequence. The config cannot be reassigned through its property.
- `decimal_sma(fraction_or_none)`, plus point properties `fast_decimal` and
  `slow_decimal`: rounded numerical output for a future presentation layer.

Every point retains the full frozen accepted record, including candle identity,
revision, journal sequence, candle opening/end times, receipt timestamp, nullable
source update time and completion evidence. `fast`/`slow` are exact Fraction
values or None during warm-up. `comparison` is -1/0/+1 or None; `crossover` is
bullish/bearish or None. These are recalculable annotations, not emitted trading
events. A point's endpoint receipt is **not** a computed decision-availability
time for its whole revised window; a future strategy must use its scanned
journal boundary and the Step 1 timing contract.

Fraction conversion starts with stored Decimal values, never floats. Exact
rolling/window sums and sign comparisons retain all input precision.
Decimal output uses **34 significant digits, ROUND_HALF_EVEN** in a fresh context;
there is no cent rounding or signal comparison against these rounded outputs.
No binary numeric conversion, tolerance or global Decimal context participates
in crossover decisions. Extreme values may exceed the Decimal presentation
context's exponent range; exact Fraction results remain the authority. There
is no new arbitrary-precision chart rendering claim.

## Warm-up, crossings and completion

An n-length SMA needs n observed completed closes. With defaults, fast first
exists at completed observation 5 and slow at 20; observation 20 cannot emit a
crossing. The first nonzero fast-minus-slow sign establishes direction. A change
from the last nonzero sign produces one crossover at the new endpoint. Equality
emits none and retains direction, so above/equal/above does not repeat a crossing,
and a flat initial history followed by above alone does not create one.

Only accepted complete heads enter windows. Provider-reported and
successor-inferred completion both qualify with their original labels. No
wall-clock inference is introduced. Provisional records still advance the cursor
and remain in the engine's heads, but produce no endpoint and contribute no close
until an accepted completed revision arrives. Missing candles remain absent;
windows count observed eligible closes and can span gaps/sessions. Candle/end
labels retain their original timestamps; no prices or source-update metadata are
fabricated. In particular, inferred completion with unknown source time keeps
`source_time=None`.

## Incremental reconciliation and restart

Both entry points consume **persisted sequence order**, not arbitrary sequence
permutations. Gaps are allowed in a scoped journal. Sequences at/below the scanned
cursor are treated as redelivery and ignored; this is not a tamper/conflict checker
for already persisted journal rows. Candle-time out-of-order arrival is supported
through a later journal sequence. One engine accepts only one source/symbol/interval.

The store remains responsible for accepting/rejecting provider observations; the
engine does not ingest raw provider data or repeat reconciliation. It validates
record metadata, scope and sequential accepted candle revisions. Audit rows must
have their earlier accepted head. Replay from the beginning is required; a list
of only revision-3 heads is not a valid journal prefix. Invalid records do not
advance the state. `extend` validates per record, not as an atomic transaction;
a valid prefix consumed before an error remains applied.

Duplicate/stale/incomplete-regression audit outcomes advance the cursor without
changing the projection. Strictly later completed endpoints update exact rolling
sums. Accepted corrections or late completed insertions rebuild all endpoints
and the last-nonzero direction. Earlier returned immutable snapshots stay intact;
recomputed annotations may move or disappear. No orders/fills exist or are rewritten.

Restart is reconstruction from the retained journal prefix into a fresh engine,
then continuation. Tests cover every restart boundary, including equality and
historical changes. There is no new on-disk checkpoint format or durable engine
state; future account persistence remains Step 3. Rebuilds are deliberately simple
and can cost O(history * window); rolling append updates have constant window
arithmetic, but returning full point tuples costs O(history). No large-history
performance or retention claim is made.

## Independent reference and test evidence

The tests implement their own head reconstruction, window extraction and
last-nonzero-sign scanning, without calling the production calculation/crossover
helpers. `statistics.mean` over Decimal windows supplies a trusted independent
SMA reference at 100 significant digits. A separately windowed `statistics.mean`
over Fraction inputs supplies exact values/signs. Production values must equal
the exact reference; 34-digit decimal outputs must differ from the 100-digit
reference by at most one unit in their last output place. There is **no tolerance**
for crossover identity/sign, warm-up masks or exact Fraction comparison.

Hand calculation for closes **3, 2, 1, 2, 3, 2, 1**, fast 2 / slow 3:

| Completed endpoint (1-based) | SMA 2 | SMA 3 | Crossing |
| --- | --- | --- | --- |
| 1 | — | — | — |
| 2 | 5/2 | — | — |
| 3 | 3/2 | 2 | Initial negative direction only |
| 4 | 3/2 | 5/3 | — |
| 5 | 5/2 | 2 | Bullish |
| 6 | 5/2 | 7/3 | — |
| 7 | 3/2 | 2 | Bearish |

Forty-six focused cases cover hand values/crossings, exact equality plateaus,
zero/constant/rising/falling/zigzag/seeded random data, every append prefix,
near-equal prices with identical rounded output but an exact crossing, hostile
caller Decimal settings, extreme magnitudes, default 5/20 warm-up, gaps,
provisional completion, inference provenance, duplicate deliveries/audit outcomes,
revisions, late insertion, invalid inputs/scope, and every restart boundary.
The real existing MarketStore supplies reconciliation outcomes in an integration
test using **temporary storage only**. Initial focused testing found an invalid
fixture claiming completion before candle end; its source timestamps were fixed,
and the final focused and full runs pass.

Measured results:

- **46 focused indicator cases passed**.
- **668 backend cases passed**, including the previous 622 regression cases.
- **120 frontend cases passed**; non-fixing Oxlint/ESLint and production build passed.
- Two pre-existing FastAPI/Starlette test-client deprecation warnings remain.

See [saved check summary](../evidence/assignment4-part2-step2/checks.json),
[full backend output](../evidence/assignment4-part2-step2/backend-tests.txt),
[frontend output](../evidence/assignment4-part2-step2/frontend-tests.txt),
[production build](../evidence/assignment4-part2-step2/production-build.txt) and
[calculated/reference example](../evidence/assignment4-part2-step2/reference-example.json).
Existing installed dependencies were reused. Frontend build output and pytest
temporary storage were directed outside the repository; this was not a fresh
installation, browser verification or GitHub Actions run.

Focused command from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -m pytest -p no:cacheprovider backend/tests/test_market_indicators.py
```

No UI/feed/trading integration was added, so no browser session or provider fetch
was needed. Next: pure simulated accounting and isolated account persistence,
with known ledgers and temporary-database tests. Resolve ingestion batch boundaries
before enabling any observation-driven execution, as required by the Step 1 plan.
