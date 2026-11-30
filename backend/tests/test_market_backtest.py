"""Controlled retrospective fixtures, independent accounting and bounded API."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import subprocess
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from backend.app.market.backtest import (MAX_BARS, BacktestConfig, BacktestEngine,
    BacktestRequest, JournalInput, SnapshotInput, freeze_dataset, run_backtest)
from backend.app.market.backtest_storage import (BacktestConflict, BacktestNotFound,
    BacktestStorageError, BacktestStore, import_market_snapshot)
from backend.app.market.backtest_routes import router, MAX_BODY_BYTES
from backend.app.market.simulation import Evidence, SimulationConfig
from backend.app.market.storage import MarketStore
from backend.app.market import backtest_storage
from backend.tests.test_market_indicators import START, row


CAPTURED=START+timedelta(days=1)


def config(**changes):
    return BacktestConfig(**(dict(source='controlled',fast=1,slow=2,
                                  dataset_identity='synthetic-backtest-v1')|changes))


def candle(index, close, opening=None, **changes):
    opening=close if opening is None else opening
    low,high=min(Decimal(str(opening)),Decimal(str(close))),max(Decimal(str(opening)),Decimal(str(close)))
    record=row(index,str(close),open=str(opening),low=low,high=high,**changes)
    return Evidence.from_record(record)


def candles():
    # Cross at close 3 -> buy next open 100; cross at close 1 -> sell next open 110.
    return tuple(candle(i,close,opening) for i,(opening,close) in enumerate(
        [(3,3),(2,2),(3,3),(100,110),(110,1),(110,110)]))


def request(run_id='run', items=None, **settings):
    return BacktestRequest(run_id=run_id,config=config(**settings),
        data=SnapshotInput(provenance='controlled',candles=candles() if items is None else items))


def snapshot(items=None,settings=None,**selection):
    return freeze_dataset(SnapshotInput(provenance='controlled',candles=candles() if items is None else items,
                                        **selection),settings or config(),CAPTURED)


def run(items=None,**settings):
    cfg=config(**settings)
    return run_backtest('run',cfg,snapshot(items,cfg))


@pytest.fixture
def api(tmp_path):
    app=FastAPI()
    app.include_router(router)
    app.state.backtest_database_path=tmp_path/'backtests.sqlite3'
    app.state.market_database_path=tmp_path/'market.sqlite3'
    app.state.backtest_now_provider=lambda:CAPTURED
    with TestClient(app) as client:
        yield client,app


def test_independent_known_ledger_next_open_and_no_terminal_liquidation():
    result=run(fee='1')
    assert [(fill.side,fill.reference_open,fill.bar_index) for fill in result.fills]==[
        ('buy',Decimal('100'),4),('sell',Decimal('110'),6)]
    assert [(f.modeled_at,f.evidence.observation.received_at) for f in result.fills]==[
        (START+timedelta(minutes=3),START+timedelta(minutes=4,seconds=3)),
        (START+timedelta(minutes=5),START+timedelta(minutes=6,seconds=3))]
    assert result.equity[4].balance.cash==9899 and result.equity[4].balance.cost_basis==101
    assert result.equity[4].valuation.equity==10009 and result.equity[4].valuation.unrealized==9
    assert result.final_balance.cash==10008 and result.final_balance.realized==8
    assert result.stats.return_exact=='1/1250' and Decimal(result.stats.return_percent)==Decimal('0.08')
    assert result.stats.max_drawdown_exact==str(Fraction(109,10009))
    assert result.stats.win_rate_percent=='100'
    assert result.stats.closed_trades==1 and result.stats.pending_orders==1
    assert result.orders[-1].status=='pending' and result.orders[-1].decision_bar==6
    assert result.trades[0].realized_pnl==8 and result.trades[0].entry_fee==1
    for fill in result.fills:
        order=next(order for order in result.orders if order.order_id==fill.order_id)
        assert fill.bar_index==order.decision_bar+1
        assert fill.modeled_at>=order.decision_at


@pytest.mark.parametrize('fee,bps,cash,profit',[
    ('0','0','10010','10'),('1','0','10008','8'),('1','100','10005.9','5.9')])
def test_costs_match_independent_examples(fee,bps,cash,profit):
    result=run(fee=fee,slippage_bps=bps)
    assert result.final_balance.cash==Decimal(cash)
    assert result.stats.realized_pnl==Decimal(profit)
    assert result.stats.total_pnl==result.stats.ending_equity-10000
    assert result.stats.total_pnl==result.stats.realized_pnl+result.stats.unrealized_pnl


def test_last_bar_signal_cannot_fill_and_old_prefix_is_immutable():
    short=run(candles()[:3])
    full=run()
    assert short.orders[0].status=='pending' and not short.fills
    assert short.final_balance.cash==10000 and short.final_balance.quantity==0
    assert full.decisions[:3]==short.decisions
    assert full.equity[:4]==short.equity
    assert short.orders[0].status=='pending'
    assert full.orders[0].status=='filled'


def test_extreme_future_closes_cannot_change_earlier_decisions_or_open_fill():
    original=run()
    changed=list(candles())
    changed[3]=candle(3,'999999999','100')
    changed[4]=candle(4,'999999999999999','110')
    altered=run(tuple(changed))
    assert altered.decisions[:3]==original.decisions[:3]
    assert altered.fills[0].execution_price==original.fills[0].execution_price==100
    assert altered.fills[0].modeled_at==START+timedelta(minutes=3)


def test_unfinished_candles_are_excluded_not_filled_or_closed_early():
    items=list(candles())
    items[-1]=candle(5,'110','110',complete=False)
    result=run(tuple(items),fee='1')
    assert result.processed_bars==5 and len(result.fills)==1
    assert result.final_balance.quantity==1 and result.final_balance.cost_basis==101
    assert result.stats.ending_equity==9900 and result.stats.pending_orders==1
    assert result.orders[-1].side=='sell' and result.orders[-1].status=='pending'
    only_provisional=(candle(0,'5',complete=False),)
    empty=run(only_provisional)
    assert empty.processed_bars==0 and len(empty.equity)==1
    assert empty.stats.ending_equity==10000 and empty.stats.win_rate_percent is None


def test_missing_and_provisional_intervals_fill_at_next_selected_complete_open():
    items=candles()[:3]+(candle(3,'999','1',complete=False),candle(20,'110','105'))
    result=run(items)
    assert len(result.fills)==1 and result.fills[0].reference_open==105
    assert result.fills[0].modeled_at==START+timedelta(minutes=20)
    assert result.processed_bars==4


@pytest.mark.parametrize('length',[1,2,19,20,21,30])
def test_default_warmup_constant_series_and_no_trade_results(length):
    cfg=config(fast=5,slow=20)
    result=run_backtest('run',cfg,snapshot(tuple(candle(i,'2') for i in range(length)),cfg))
    assert not result.orders and not result.fills and not result.trades
    assert result.stats.ending_equity==10000 and result.stats.return_exact=='0'
    assert result.stats.max_drawdown_exact=='0' and result.stats.win_rate_percent is None
    assert all(point.fast_exact is None for point in result.decisions[:4])
    assert all(point.slow_exact is None for point in result.decisions[:19])


def test_zero_open_rejects_pending_order_without_cost_or_free_share():
    items=list(candles()[:4])
    items[3]=candle(3,'110','0')
    result=run(tuple(items))
    assert result.orders[0].status=='rejected' and result.orders[0].reason=='nonpositive_open'
    assert not result.fills and result.final_balance.cash==10000


def test_insufficient_cash_rejects_at_open_without_fee():
    result=run(starting_cash='100',fee='1')
    assert result.orders[0].reason=='insufficient_cash'
    assert not result.fills and result.final_balance.cash==100


def test_exact_accounting_and_statistics_ignore_hostile_decimal_context():
    with localcontext() as ctx:
        ctx.prec=2
        ctx.traps[Inexact]=True
        result=run(fee='1',slippage_bps='100')
        assert result.final_balance.cash==Decimal('10005.9')
        assert result.stats.return_exact==str(Fraction(59,100000))
        assert ctx.prec==2 and ctx.traps[Inexact]


def test_snapshot_preserves_unknown_time_inferred_completion_and_original_revision():
    items=list(candles())
    items[3]=candle(3,'110','100',sequence=50,revision=7,inferred=True)
    frozen=snapshot(tuple(reversed(items)))
    result=run_backtest('run',config(),frozen)
    fill=result.fills[0]
    assert fill.evidence.sequence==50 and fill.evidence.revision==7
    assert fill.evidence.observation.source_time is None
    assert fill.evidence.observation.completion_basis=='successor_observed'
    assert frozen.candles[3]==items[3]
    recaptured=freeze_dataset(SnapshotInput(provenance='controlled',candles=tuple(items)),config(),CAPTURED+timedelta(days=1))
    assert frozen.content_hash==recaptured.content_hash


def test_snapshot_range_exact_containment_no_hidden_warmup():
    selected=snapshot(start=START+timedelta(minutes=1),end=START+timedelta(minutes=4))
    assert selected.candles==candles()[1:4]
    result=run_backtest('run',config(),selected)
    assert len(result.decisions)==3 and result.decisions[0].slow_exact is None
    assert result.decisions[0].frontier.observation.candle_start==START+timedelta(minutes=1)


@pytest.mark.parametrize('case',['duplicate','sequence','scope','overlap','boundary','range','none'])
def test_invalid_or_ambiguous_snapshot_rejected(case):
    items=list(candles())
    extra={}
    if case=='duplicate': items.append(items[0])
    if case=='sequence': items[1]=candle(1,'2',sequence=1)
    if case=='scope': items[1]=candle(1,'2',symbol='MSFT')
    if case=='overlap':
        record=candle(1,'2').observation.model_copy(update={'candle_start':START+timedelta(seconds=30)})
        items[1]=Evidence(sequence=2,revision=1,observation=record)
    if case=='boundary': extra['through_sequence']=1
    if case=='range': extra.update(start=START+timedelta(days=1),end=START)
    if case=='none': extra.update(start=START+timedelta(days=1))
    with pytest.raises(ValueError): snapshot(tuple(items),**extra)


def test_every_prefix_incremental_and_restart_reconstruction_matches_batch():
    cfg=config(fee='1')
    items=candles()
    engine=BacktestEngine('run',cfg,START)
    for i,item in enumerate(items):
        engine.step(item)
        assert engine.result()==run_backtest('run',cfg,snapshot(items[:i+1],cfg))
    final=engine.result()
    for boundary in range(len(items)+1):
        restarted=BacktestEngine('run',cfg,START)
        for item in items[:boundary]: restarted.step(item)
        assert restarted.result().decisions==final.decisions[:boundary]
        for item in items[boundary:]: restarted.step(item)
        assert restarted.result()==final


def test_independent_fraction_strategy_ledger_matches_seeded_history():
    rng=random.Random(42)
    items=tuple(candle(i,str(rng.randrange(1,200)),str(rng.randrange(1,200))) for i in range(60))
    result=run(items,starting_cash='100',fee='1',slippage_bps='100')
    cash=Fraction(100); basis=Fraction(); realized=Fraction(); quantity=0
    direction=None; pending=None; expected=[]; equity=[]
    for i,item in enumerate(items):
        bar=item.observation
        if pending:
            price=Fraction(bar.open)*(Fraction(101,100) if pending=='buy' else Fraction(99,100))
            if pending=='buy' and cash>=price+1:
                cash-=price+1; basis=price+1; quantity=1
                expected.append(('buy',price,i+1))
            elif pending=='sell':
                cash+=price-1; realized+=price-1-basis; basis=Fraction(); quantity=0
                expected.append(('sell',price,i+1))
            pending=None
        equity.append(cash+quantity*Fraction(bar.close))
        if i:
            fast=Fraction(bar.close)
            slow=(Fraction(items[i-1].observation.close)+fast)/2
            sign=(fast>slow)-(fast<slow)
            crossing=sign and direction and sign!=direction
            if crossing:
                if sign>0 and not quantity: pending='buy'
                if sign<0 and quantity: pending='sell'
            if sign: direction=sign
    assert [(f.side,Fraction(f.execution_price),f.bar_index) for f in result.fills]==expected
    assert [Fraction(p.valuation.equity) for p in result.equity[1:]]==equity
    assert Fraction(result.final_balance.cash)==cash and Fraction(result.final_balance.realized)==realized


def test_store_idempotency_conflicts_frozen_snapshots_and_restart(tmp_path):
    path=tmp_path/'backtests.sqlite3'
    store=BacktestStore(path)
    command=request(fee='1')
    original=store.create(command,CAPTURED)
    assert store.create(command,CAPTURED+timedelta(days=1))==original
    assert BacktestStore(path).get('run')==BacktestStore(path).replay('run')==original
    assert len(store.list())==1
    with pytest.raises(BacktestConflict): store.create(request(fee='2'),CAPTURED)
    with pytest.raises(BacktestNotFound): store.get('missing')
    assert original.snapshot.content_hash==original.snapshot_hash


def test_atomic_failure_does_not_save_partial_run_then_retry(tmp_path):
    store=BacktestStore(tmp_path/'backtests.sqlite3')
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TRIGGER fail BEFORE INSERT ON backtest_runs BEGIN SELECT RAISE(ABORT,'controlled failure'); END")
    with pytest.raises(BacktestStorageError): store.create(request(),CAPTURED)
    assert store.list()==()
    with sqlite3.connect(store.path) as db: db.execute('DROP TRIGGER fail')
    assert store.create(request(),CAPTURED)==store.replay('run')


def test_concurrent_identical_runs_commit_once(tmp_path):
    path=tmp_path/'backtests.sqlite3'
    BacktestStore(path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs=list(pool.map(lambda _:BacktestStore(path).create(request(),CAPTURED),range(8)))
    assert all(run==runs[0] for run in runs) and len(BacktestStore(path).list())==1


def test_reopen_replay_in_a_separate_process(tmp_path):
    store=BacktestStore(tmp_path/'backtests.sqlite3')
    store.create(request(fee='1'),CAPTURED)
    code="""
from pathlib import Path
import sys
from backend.app.market.backtest_storage import BacktestStore
store=BacktestStore(Path(sys.argv[1]))
run=store.replay('run')
assert run.result.final_balance.cash==10008
assert len(run.result.fills)==2 and run.result.stats.pending_orders==1
assert run==store.get('run')
"""
    child=subprocess.run([sys.executable,'-c',code,str(store.path)],capture_output=True,text=True,
                         cwd=Path(__file__).resolve().parents[2])
    assert child.returncode==0,child.stderr


def test_read_only_journal_export_boundary_revisions_late_data_and_replay(tmp_path):
    source=MarketStore(tmp_path/'source.sqlite3')
    for item in reversed(candles()): source.ingest(item.observation)
    boundary=source.high_watermark()
    before=hashlib.sha256(source.path.read_bytes()).hexdigest()
    selected=import_market_snapshot(source.path,JournalInput(through_sequence=boundary),config(),CAPTURED)
    assert selected.provenance=='local_market_journal' and selected.through_sequence==boundary
    assert hashlib.sha256(source.path.read_bytes()).hexdigest()==before
    store=BacktestStore(tmp_path/'backtests.sqlite3',protected_paths=[source.path])
    command=BacktestRequest(run_id='run',config=config(fee='1'),data=JournalInput(through_sequence=boundary))
    frozen=store.create(command,CAPTURED,market_path=source.path)
    correction=row(3,'200',sequence=99).observation
    source.ingest(correction)
    again=import_market_snapshot(source.path,JournalInput(through_sequence=boundary),config(),CAPTURED)
    assert selected.content_hash==again.content_hash
    latest=import_market_snapshot(source.path,JournalInput(),config(),CAPTURED)
    assert latest.candles[3].revision==2 and latest.content_hash!=selected.content_hash
    assert store.replay('run')==frozen and frozen.result.final_balance.cash==10008
    assert store.create(command,CAPTURED,market_path=tmp_path/'missing.sqlite3')==frozen


def test_readonly_export_range_and_missing_database_do_not_create_source(tmp_path):
    source=MarketStore(tmp_path/'source.sqlite3')
    for item in candles(): source.ingest(item.observation)
    selected=import_market_snapshot(source.path,JournalInput(start=START+timedelta(minutes=1),
        end=START+timedelta(minutes=4)),config(),CAPTURED)
    assert selected.candles==candles()[1:4]
    with pytest.raises(ValueError): import_market_snapshot(source.path,JournalInput(through_sequence=999),config(),CAPTURED)
    missing=tmp_path/'missing.sqlite3'
    with pytest.raises(BacktestStorageError): import_market_snapshot(missing,JournalInput(),config(),CAPTURED)
    assert not missing.exists()


@pytest.mark.parametrize('alias',['direct','symlink','hardlink'])
def test_protected_existing_databases_and_aliases_unchanged(tmp_path,alias,monkeypatch):
    protected=tmp_path/'simulation.sqlite3'
    protected.write_bytes(b'protected data')
    target=protected
    if alias=='symlink': target=tmp_path/'alias'; target.symlink_to(protected)
    if alias=='hardlink': target=tmp_path/'alias'; target.hardlink_to(protected)
    monkeypatch.setattr(backtest_storage,'DEFAULT_SIMULATION_PATH',protected)
    with pytest.raises(BacktestStorageError): BacktestStore(target)
    assert protected.read_bytes()==b'protected data'


def test_foreign_version_and_tampered_result_fail_without_rewriting(tmp_path):
    foreign=tmp_path/'foreign.sqlite3'
    with sqlite3.connect(foreign) as db: db.execute('CREATE TABLE keep(value TEXT)')
    before=foreign.read_bytes()
    with pytest.raises(BacktestStorageError): BacktestStore(foreign)
    assert foreign.read_bytes()==before
    store=BacktestStore(tmp_path/'backtest.sqlite3')
    store.create(request(),CAPTURED)
    with sqlite3.connect(store.path) as db:
        result=db.execute('SELECT result FROM backtest_runs').fetchone()[0]
        db.execute('UPDATE backtest_runs SET result=?',(result.replace('"ending_cash":"10010"','"ending_cash":"1"'),))
    with pytest.raises(BacktestStorageError,match='replay differs'): store.replay('run')
    with sqlite3.connect(store.path) as db: db.execute('PRAGMA user_version=99')
    before=store.path.read_bytes()
    with pytest.raises(BacktestStorageError): BacktestStore(store.path)
    assert store.path.read_bytes()==before


def test_api_create_get_pages_replay_and_no_source_or_startup_store_creation(api):
    client,app=api
    assert client.get('/api/market/backtests').json()['items']==[]
    assert not app.state.backtest_database_path.exists() and not app.state.market_database_path.exists()
    response=client.post('/api/market/backtests',json=request(fee='1').model_dump(mode='json'))
    assert response.status_code==201,response.text
    body=response.json()
    assert body['config']['mode']=='historical_bar' and body['stats']['ending_cash']=='10008'
    assert body['eligible_count']==6 and body['excluded_unfinished_count']==0
    assert body['limitations'] and 'candles' not in body['dataset']
    for section,count in [('candles',6),('fills',2),('trades',1),('orders',3),('decisions',6),('equity',7)]:
        page=client.get(f'/api/market/backtests/run/items/{section}?limit=1').json()
        assert page['total']==count and len(page['items'])==1
        assert page['snapshot_hash']==body['snapshot_hash']
    assert client.post('/api/market/backtests/run/replay').json()['replay_equal']
    assert client.get('/api/market/backtests/run').json()==body
    assert len(client.get('/api/market/backtests').json()['items'])==1
    assert not app.state.market_database_path.exists()


def test_api_idempotent_retry_different_input_conflict_and_missing_source(api):
    client,app=api
    payload=request().model_dump(mode='json')
    first=client.post('/api/market/backtests',json=payload)
    assert client.post('/api/market/backtests',json=payload).json()==first.json()
    payload['config']['fee']='1'
    assert client.post('/api/market/backtests',json=payload).status_code==409
    missing=BacktestRequest(run_id='missing',config=config(),data=JournalInput()).model_dump(mode='json')
    response=client.post('/api/market/backtests',json=missing)
    assert response.status_code==503 and str(app.state.market_database_path) not in response.text
    assert not app.state.market_database_path.exists()
    assert client.get('/api/market/backtests/unknown').status_code==404


@pytest.mark.parametrize('change',[{'mode':'controlled'},{'slow':1001},{'starting_cash':1.2},
                                   {'fast':True},{'source':'wrong'}])
def test_api_invalid_configuration_or_scope_is_rejected(api,change):
    client,_=api
    payload=request().model_dump(mode='json'); payload['config'].update(change)
    assert client.post('/api/market/backtests',json=payload).status_code==422


def test_api_body_bar_and_page_limits_and_sanitized_validation(api):
    client,app=api
    assert client.post('/api/market/backtests',content=b'x'*(MAX_BODY_BYTES+1),
                       headers={'content-type':'application/json'}).status_code==413
    assert client.post('/api/market/backtests',content=b'bad',headers={'content-type':'application/json'}).status_code==422
    assert client.post('/api/market/backtests',content='{}').status_code==415
    payload=request().model_dump(mode='json'); payload['data']['candles']*=200
    assert client.post('/api/market/backtests',json=payload).status_code in (413,422)
    assert not app.state.backtest_database_path.exists()
    client.post('/api/market/backtests',json=request().model_dump(mode='json'))
    for suffix in ['?limit=0','?limit=101','?offset=-1','?offset=1002']:
        assert client.get('/api/market/backtests/run/items/fills'+suffix).status_code==422
    assert client.get('/api/market/backtests/run/items/unsupported').status_code==422
    assert client.get('/api/market/backtests?limit=101').status_code==422


def test_api_streamed_oversize_without_content_length_is_bounded(api):
    client,app=api
    chunks=(b'x'*65536 for _ in range(17))
    response=client.post('/api/market/backtests',content=chunks,headers={'content-type':'application/json'})
    assert response.status_code==413
    assert not app.state.backtest_database_path.exists()


def test_api_persists_across_app_restart_and_source_changes(api):
    client,app=api
    first=client.post('/api/market/backtests',json=request().model_dump(mode='json')).json()
    restarted=FastAPI(); restarted.include_router(router)
    restarted.state.backtest_database_path=app.state.backtest_database_path
    with TestClient(restarted) as second:
        assert second.get('/api/market/backtests/run').json()==first
        assert second.post('/api/market/backtests/run/replay').json()['replay_equal']


def test_historical_policy_does_not_enable_or_weaken_controlled_mode():
    assert SimulationConfig(dataset_identity='controlled').mode=='controlled'
    with pytest.raises(ValidationError): SimulationConfig(dataset_identity='bad',mode='historical_bar')
    with pytest.raises(ValidationError): config(mode='controlled')


@pytest.mark.parametrize('price',['1e999999999','NaN','Infinity'])
def test_api_rejects_unbounded_or_nonfinite_prices_before_canonical_expansion(api,price):
    client,app=api
    payload=request().model_dump(mode='json')
    for name in ('open','high','low','close'): payload['data']['candles'][0]['observation'][name]=price
    assert client.post('/api/market/backtests',json=payload).status_code==422
    assert not app.state.backtest_database_path.exists()


def test_api_gap_and_exclusion_metadata_are_explicit(api):
    client,_=api
    items=candles()[:3]+(candle(3,'999','1',complete=False),candle(20,'110','105'))
    response=client.post('/api/market/backtests',json=request(items=items).model_dump(mode='json'))
    assert response.status_code==201
    assert response.json()['eligible_count']==4 and response.json()['excluded_unfinished_count']==1
    assert response.json()['gap_count']==1
    page=client.get('/api/market/backtests/run/items/gaps').json()
    assert page['total']==1 and page['items'][0]['next_start'].startswith('2026-11-18T14:50:00')


def test_bounded_readonly_source_selection_rejects_excess_heads(tmp_path):
    source=MarketStore(tmp_path/'source.sqlite3')
    source.ingest_many([candle(i,'2').observation for i in range(MAX_BARS+1)])
    before=source.path.read_bytes()
    with pytest.raises(ValueError): import_market_snapshot(source.path,JournalInput(),config(),CAPTURED)
    assert source.path.read_bytes()==before
    narrowed=import_market_snapshot(source.path,JournalInput(start=START+timedelta(minutes=1),
        end=START+timedelta(minutes=MAX_BARS)),config(),CAPTURED)
    assert len(narrowed.candles)==MAX_BARS-1


def test_engine_invalid_steps_leave_previous_completed_prefix_available():
    engine=BacktestEngine('run',config(),START)
    engine.step(candles()[0]); original=engine.result()
    with pytest.raises(ValueError): engine.step(candles()[0])
    with pytest.raises(ValueError): engine.step(candle(1,'2',complete=False))
    assert engine.result()==original
