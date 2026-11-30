"""Controlled indicator references; no network or application databases."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, Inexact, ROUND_UP, localcontext
from fractions import Fraction
import random
from statistics import mean

import pytest

from backend.app.market.contracts import MarketObservation
from backend.app.market.indicators import SMAConfig, SMAEngine, calculate_smas, decimal_sma
from backend.app.market.storage import MarketStore, ObservationRecord


START = datetime(2026, 11, 18, 14, 30, tzinfo=timezone.utc)


def row(index, close, *, sequence=None, revision=1, complete=True, outcome="accepted",
        inferred=False, **changes):
    start = START + timedelta(minutes=index)
    end = start + timedelta(seconds=changes.get("interval_seconds",60))
    sequence = index + 1 if sequence is None else sequence
    observation = MarketObservation(**(dict(
        observation_id=f"observation-{sequence}", source="controlled", symbol="AAPL",
        interval_seconds=60, candle_start=start,
        source_time=None if inferred or not complete else end,
        received_at=end+timedelta(seconds=3),
        open=close, high=close, low=close, close=close, volume=10, complete=complete,
        completion_basis=("successor_observed" if inferred and complete
                          else "provider_reported" if complete else "unknown"),
        completion_evidence_time=end if inferred and complete else None,
    ) | changes))
    return ObservationRecord(sequence, observation, outcome, revision)


def rows(closes):
    return [row(i, str(c)) for i, c in enumerate(closes)]


def reference(records, config):
    """Independent head reconstruction, statistics.mean windows and sign scanning."""
    heads = {}
    seen = set()
    for record in records:
        if record.sequence in seen:
            continue
        seen.add(record.sequence)
        if record.outcome == "accepted":
            heads[record.observation.candle_id] = record
    completed = sorted((r for r in heads.values() if r.observation.complete),
                       key=lambda r: r.observation.candle_start)
    expected = []
    nonzero_signs = []
    for i, record in enumerate(completed):
        windows = []
        for length in (config.fast, config.slow):
            if i+1 < length:
                windows.append((None, None))
                continue
            values = [r.observation.close for r in completed[i+1-length:i+1]]
            # stdlib Decimal mean is independent of production Fraction sums.
            with localcontext() as context:
                context.prec = 100
                numeric = mean(values)
            # Exact, independently windowed oracle for near-equality decisions.
            exact = mean([Fraction(v) for v in values])
            windows.append((numeric, exact))
        direction = None
        crossing = None
        if windows[1][1] is not None:
            delta = windows[0][1] - windows[1][1]
            direction = 1 if delta > 0 else -1 if delta < 0 else 0
            if direction:
                if nonzero_signs and nonzero_signs[-1] != direction:
                    crossing = "bullish" if direction == 1 else "bearish"
                nonzero_signs.append(direction)
        expected.append((record, windows, direction, crossing))
    return expected


def assert_reference(points, records, config):
    expected = reference(records, config)
    assert len(points) == len(expected)
    for point, (record, windows, sign, crossing) in zip(points, expected):
        assert point.record == record
        assert (point.comparison, point.crossover) == (sign, crossing)
        for actual, rendered, (numeric, exact) in zip(
                (point.fast, point.slow), (point.fast_decimal, point.slow_decimal), windows):
            assert actual == exact
            if numeric is None:
                assert rendered is None
            else:
                with localcontext() as context:
                    context.prec = 120
                    # 34-digit output versus 100-digit reference: < 1 ULP.
                    tolerance = Decimal(10) ** (numeric.adjusted()-33) if numeric else Decimal('1e-33')
                    assert abs(rendered-numeric) <= tolerance


@pytest.mark.parametrize("fast,slow", [(0,20),(-1,20),(5,5),(20,5),(True,20),
                                        (5,True),(1.0,20),(5,"20"),(1,0)])
def test_lengths_are_strict_positive_ordered_integers(fast, slow):
    with pytest.raises(ValueError):
        SMAConfig(fast, slow)


def test_defaults_and_immutable_results():
    config = SMAConfig()
    assert (config.fast, config.slow) == (5,20)
    with pytest.raises(FrozenInstanceError):
        config.fast = 2
    point = calculate_smas(rows([1]))[0]
    with pytest.raises(FrozenInstanceError):
        point.crossover = "bullish"
    assert calculate_smas([]) == SMAEngine().points == ()


def test_hand_calculated_windows_and_crossings():
    # SMA(2): -, 2.5, 1.5, 1.5, 2.5, 2.5, 1.5
    # SMA(3): -, -, 2, 5/3, 2, 7/3, 2
    config = SMAConfig(2,3)
    points = calculate_smas(rows([3,2,1,2,3,2,1]), config)
    assert [p.fast for p in points] == [None,Fraction(5,2),Fraction(3,2),Fraction(3,2),
                                        Fraction(5,2),Fraction(5,2),Fraction(3,2)]
    assert [p.slow for p in points] == [None,None,Fraction(2),Fraction(5,3),
                                        Fraction(2),Fraction(7,3),Fraction(2)]
    assert [(i,p.crossover) for i,p in enumerate(points) if p.crossover] == [
        (4,"bullish"),(6,"bearish")]
    assert_reference(points, rows([3,2,1,2,3,2,1]), config)


@pytest.mark.parametrize("closes,signals", [
    ([1,2,2,2,3], []),  # above/equal/above: no repeated crossing
    ([2,1,1,1,2], [(4,"bullish")]),  # below/equality plateau/above
    ([1,1,1,2], []),  # no initial sign: equality then above is not a cross
    ([2,1,2,1,2], [(2,"bullish"),(3,"bearish"),(4,"bullish")]),
])
def test_equality_plateau_and_first_direction(closes, signals):
    config = SMAConfig(1,2)
    points = calculate_smas(rows(closes), config)
    assert [(i,p.crossover) for i,p in enumerate(points) if p.crossover] == signals
    assert_reference(points, rows(closes), config)


@pytest.mark.parametrize("count", [0,1,4,5,19,20,21,35])
def test_default_warmup_and_first_slow_value_never_crosses(count):
    points = calculate_smas(rows(range(count)))
    assert len(points) == count
    assert [p.fast is None for p in points] == [i < 4 for i in range(count)]
    assert [p.slow is None for p in points] == [i < 19 for i in range(count)]
    assert all(p.crossover is None for p in points[:20])


@pytest.mark.parametrize("kind", ["constant","rising","falling","zigzag","random"])
def test_every_prefix_matches_stdlib_reference_and_rolling_engine(kind):
    randomizer = random.Random(20261118)
    values = {"constant":["1.25"]*65, "rising":list(range(65)),
              "falling":list(reversed(range(65))), "zigzag":[1,5,2,8,3]*13,
              "random":[str(Decimal(randomizer.randrange(1,10000))/100) for _ in range(65)]}[kind]
    records = rows(values)
    engine = SMAEngine()
    for i, record in enumerate(records):
        incremental = engine.apply(record)
        batch = calculate_smas(records[:i+1])
        assert incremental == batch
        assert_reference(batch, records[:i+1], engine.config)
    assert engine.cursor == len(records)


def test_tiny_exact_crossing_survives_equal_rounded_output_and_hostile_context():
    records = rows(['1.0000000000000000000000000000000000000002',
                    '1.0000000000000000000000000000000000000001',
                    '1.0000000000000000000000000000000000000002'])
    with localcontext() as context:
        context.prec = 2
        context.rounding = ROUND_UP
        context.traps[Inexact] = True
        points = calculate_smas(records,SMAConfig(1,2))
        incremental = SMAEngine(SMAConfig(1,2)).extend(records)
        assert incremental == points
        assert points[-1].fast_decimal == points[-1].slow_decimal == Decimal(1)
        assert points[-1].crossover == 'bullish'
        assert context.prec == 2 and context.rounding == ROUND_UP and context.traps[Inexact]
    assert_reference(points, records, SMAConfig(1,2))
    assert decimal_sma(Fraction(1,3)) == Decimal('0.3333333333333333333333333333333333')
    assert decimal_sma(None) is None


def test_provisional_completion_inference_and_all_provenance_retained():
    records = [row(0,'3'),row(1,'2'),row(2,'1',complete=False),
               row(2,'1',sequence=4,revision=2,inferred=True),row(3,'2',sequence=5)]
    engine = SMAEngine(SMAConfig(2,3))
    engine.extend(records[:3])
    assert len(engine.points) == 2 and engine.points[-1].slow is None
    point = engine.apply(records[3])[-1]
    assert point.slow == 2
    assert point.record.observation.source_time is None
    assert point.record.observation.completion_basis == 'successor_observed'
    assert point.record.observation.completion_evidence_time == START+timedelta(minutes=3)
    assert point.record.observation.received_at == START+timedelta(minutes=3,seconds=3)
    assert point.record.observation.candle_end == START+timedelta(minutes=3)
    engine.apply(records[-1])
    assert engine.points == calculate_smas(records,engine.config)
    assert_reference(engine.points,records,engine.config)


def test_revisions_and_late_candles_use_real_store_outcomes(tmp_path):
    store = MarketStore(tmp_path/'controlled.sqlite3')
    config = SMAConfig(2,3)
    observations = [row(0,'3').observation,row(2,'1',sequence=2).observation,
                    row(3,'2',sequence=3,complete=False).observation,
                    row(1,'2',sequence=4).observation,  # late insertion
                    row(2,'4',sequence=5,source_time=START+timedelta(minutes=3,seconds=30)).observation,  # correction
                    row(2,'4',sequence=6,source_time=START+timedelta(minutes=3,seconds=30),
                        received_at=START+timedelta(hours=2)).observation,
                    row(2,'3',sequence=7,source_time=START+timedelta(minutes=3)).observation,
                    row(2,'3',sequence=8,complete=False).observation,
                    row(3,'2',sequence=9,inferred=True).observation,
                    row(0,'8',sequence=10).observation]
    records = []
    engine = SMAEngine(config)
    for observation in observations:
        record = store.ingest(observation)
        before = engine.points
        records.append(record)
        engine.apply(record)
        assert engine.points == calculate_smas(records,config)
        assert_reference(engine.points,records,config)
        if record.outcome != 'accepted':
            assert engine.points == before
    assert [r.outcome for r in records][5:8] == ['duplicate','stale','incomplete_regression']
    assert engine.cursor == store.high_watermark() == 10
    assert len(engine.points) == 4
    assert [p.record.observation.candle_start for p in engine.points] == [START+timedelta(minutes=i) for i in range(4)]
    saved = engine.points
    assert engine.extend(store.replay()) == saved
    assert store.high_watermark() == 10


def test_duplicate_delivery_audit_advances_cursor_but_not_projection():
    engine = SMAEngine(SMAConfig(1,2))
    records = rows([2,1,2])
    original = engine.extend(records)
    assert original[-1].crossover == 'bullish'
    assert engine.extend(records+records) == original
    audit = row(2,'2',sequence=9,outcome='duplicate')
    assert engine.apply(audit) == original and engine.cursor == 9
    assert len([p for p in engine.points if p.crossover]) == 1


def test_missing_intervals_not_filled_and_old_provisional_does_not_count():
    records = [row(0,'3'),row(1,'999',complete=False),row(40,'2',sequence=3),
               row(400,'1',sequence=4)]
    config = SMAConfig(2,3)
    points = calculate_smas(records,config)
    assert len(points) == 3 and points[-1].slow == 2
    assert [p.record.observation.candle_start for p in points] == [START+timedelta(minutes=i) for i in (0,40,400)]
    engine = SMAEngine(config)
    engine.extend(records)
    completion = row(1,'4',sequence=5,revision=2,inferred=True)
    engine.apply(completion)
    assert len(engine.points) == 4
    assert engine.points == calculate_smas(records+[completion],config)
    assert_reference(engine.points,records+[completion],config)


def test_historical_revision_can_remove_crossing_without_mutating_old_snapshot():
    config = SMAConfig(1,2)
    records = rows([3,2,3])
    engine = SMAEngine(config)
    original = engine.extend(records)
    assert original[-1].crossover == 'bullish'
    corrected = row(1,'4',sequence=4,revision=2)
    engine.apply(corrected)
    assert engine.points[-1].crossover == 'bearish'
    assert original[-1].crossover == 'bullish'  # immutable previous projection
    assert engine.points == calculate_smas(records+[corrected],config)


def test_all_restart_boundaries_replay_prefix_then_resume_equality_and_revisions():
    records = rows([3,2,2,2,3,1,2])
    records += [row(1,'5',sequence=8,revision=2),row(9,'3',sequence=9),
                row(8,'4',sequence=10)]
    config = SMAConfig(1,2)
    final = calculate_smas(records,config)
    for boundary in range(len(records)+1):
        engine = SMAEngine(config)
        engine.extend(records[:boundary])
        assert engine.points == calculate_smas(records[:boundary],config)
        engine.extend(records[boundary:])
        assert engine.points == final and engine.cursor == 10


@pytest.mark.parametrize('changes',[
    {'sequence':0},{'sequence':True},{'revision':0},{'outcome':'invented'},
    {'revision':2},
])
def test_invalid_record_does_not_advance_state(changes):
    engine = SMAEngine()
    with pytest.raises(ValueError):
        engine.apply(replace(row(0,'2'),**changes))
    assert engine.cursor == 0 and engine.points == ()


@pytest.mark.parametrize('scope_change',[
    {'symbol':'MSFT'},{'source':'other'},{'interval_seconds':120},
])
def test_mixed_scopes_rejected_without_mutating_state(scope_change):
    engine = SMAEngine()
    engine.apply(row(0,'2'))
    point = engine.points
    record = row(1,'3',**scope_change)
    with pytest.raises(ValueError):
        engine.apply(record)
    assert engine.cursor == 1 and engine.points == point


def test_completion_regression_and_missing_revision_prefix_are_errors():
    engine = SMAEngine()
    engine.apply(row(0,'2'))
    with pytest.raises(ValueError):
        engine.apply(row(0,'2',sequence=2,revision=2,complete=False))
    with pytest.raises(ValueError):
        engine.apply(row(0,'3',sequence=2,revision=3))
    with pytest.raises(ValueError):
        SMAEngine().apply(row(0,'2',outcome='duplicate'))
    assert engine.cursor == 1


def test_large_exact_inputs_and_zero_reference():
    records = rows(['0','1e80','0','1e-75','2e80','0'])
    config = SMAConfig(2,3)
    engine = SMAEngine(config)
    for i, record in enumerate(records):
        engine.apply(record)
        assert engine.points == calculate_smas(records[:i+1],config)
        assert_reference(engine.points,records[:i+1],config)


def test_deterministic_random_revisions_insertions_and_every_prefix():
    rng = random.Random(42)
    engine = SMAEngine()
    history = []
    revisions = {}
    indices = list(range(40))
    rng.shuffle(indices)
    indices += [rng.randrange(40) for _ in range(30)]
    for sequence,index in enumerate(indices,start=1):
        revisions[index] = revisions.get(index,0)+1
        record = row(index,str(rng.randrange(1,100)),sequence=sequence,
                     revision=revisions[index])
        history.append(record)
        engine.apply(record)
        assert engine.points == calculate_smas(history)
        assert_reference(engine.points,history,engine.config)
