"""Pure controlled ledgers and isolated persistence; no provider requests."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, Inexact, ROUND_UP, localcontext
from fractions import Fraction
import hashlib
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
from pydantic import ValidationError

from backend.app.market.accounting import (AccountingError, Balance, exact, execute,
                                           execution_price, money, usd, value_account)
from backend.app.market.simulation import (DecisionEvent, Evidence, FillEvent, MarkEvent,
    SimulationConfig, StopEvent, new_simulation, transition)
from backend.app.market.simulation_storage import (SimulationConflict, SimulationStore,
                                                    SimulationStorageError)
from backend.app.market import simulation_storage
from backend.tests.test_market_indicators import START, row, rows


CREATED = START-timedelta(minutes=1)


def config(**changes):
    return SimulationConfig(**(dict(source='controlled', fast=1, slow=2,
                                    dataset_identity='synthetic-ledger-v1') | changes))


def buy_history():
    return rows([3,2,3])


def decision(identity='buy-signal', history=None, **changes):
    history = buy_history() if history is None else history
    at = max(record.observation.received_at for record in history)
    return DecisionEvent(**(dict(event_id=identity, at=at, history=tuple(history)) | changes))


def evidence(record):
    return Evidence.from_record(record)


def fill_event(state, record, identity='buy-fill', **changes):
    return FillEvent(**(dict(event_id=identity, at=record.observation.received_at,
                            order_id=state.pending.order_id, evidence=evidence(record)) | changes))


def pending_state(**settings):
    state = new_simulation('run',config(**settings),CREATED)
    return transition(state,decision()).state


def store_run(tmp_path, **settings):
    store = SimulationStore(tmp_path/'simulation.sqlite3')
    store.create_run('run',config(**settings),CREATED)
    return store


def complete_ledger(store):
    buy = store.apply('run',decision()).state
    buy_bar = row(4,'100',sequence=4)
    bought = store.apply('run',fill_event(buy,buy_bar)).state
    sell_history = buy_history()+[buy_bar,row(5,'1',sequence=5)]
    sell = store.apply('run',decision('sell-signal',sell_history)).state
    sell_bar = row(7,'110',sequence=6)
    marked = store.apply('run',MarkEvent(event_id='mark',at=sell_bar.observation.received_at,
                                        evidence=evidence(sell_bar))).state
    sold = store.apply('run',fill_event(sell,sell_bar,'sell-fill')).state
    return bought, marked, sold


def test_independent_known_ledger_and_equity_identity():
    initial = Balance(cash='10000')
    bought = execute(initial,'buy',Decimal('100'),Decimal('1'))
    assert (bought.cash,bought.quantity,bought.cost_basis,bought.realized) == (9899,1,101,0)
    marked = value_account(bought,Decimal('110'))
    assert (marked.equity,marked.unrealized,marked.total_pnl) == (10009,9,9)
    sold = execute(bought,'sell',Decimal('110'),Decimal('1'))
    assert (sold.cash,sold.quantity,sold.cost_basis,sold.realized) == (10008,0,0,8)
    value = value_account(sold)
    assert (value.equity,value.unrealized,value.total_pnl) == (10008,0,8)
    assert value.total_pnl == value.equity-10000 == value.realized+value.unrealized
    assert initial.cash == 10000 and initial.quantity == 0


@pytest.mark.parametrize('exit_price,expected', [('110','10'),('90','-10'),('100','0')])
def test_zero_cost_gain_loss_breakeven(exit_price,expected):
    bought = execute(Balance(cash='10000'),'buy',Decimal('100'))
    sold = execute(bought,'sell',Decimal(exit_price))
    assert sold.realized == Decimal(expected)
    assert sold.cash == Decimal('10000')+Decimal(expected)


def test_slippage_and_fees_independently_calculated():
    buy = execution_price(Decimal('100'),'buy',Decimal('100'))
    sell = execution_price(Decimal('110'),'sell',Decimal('100'))
    assert buy == Decimal('101') and sell == Decimal('108.9')
    position = execute(Balance(cash='10000'),'buy',buy,Decimal('1'))
    assert position.cash == 9898 and position.cost_basis == 102
    closed = execute(position,'sell',sell,Decimal('1'))
    assert closed.cash == Decimal('10005.9') and closed.realized == Decimal('5.9')


def test_unknown_mark_flat_account_and_exact_display_rounding():
    flat = Balance(cash='10000')
    assert value_account(flat).equity == 10000
    held = execute(flat,'buy',Decimal('100'))
    valuation = value_account(held)
    assert valuation.equity is valuation.unrealized is valuation.total_pnl is None
    assert valuation.realized == 0
    assert value_account(held,Decimal(0)).unrealized == -100
    assert usd(Decimal('1.005')) == '1.01'
    assert usd(Decimal('-1.005')) == '-1.01'
    assert usd(Decimal('1.00499999999999999999999999999')) == '1.00'


def test_precise_inputs_ignore_decimal_context_and_never_round_cash():
    price = Decimal('0.'+'1234567890'*8)
    fee = Decimal('0.'+'0'*79+'1')
    with localcontext() as context:
        context.prec = 2
        context.rounding = ROUND_UP
        context.traps[Inexact] = True
        bought = execute(Balance(cash='1'),'buy',price,fee)
        assert Fraction(bought.cash) == Fraction(1)-Fraction(price)-Fraction(fee)
        sold = execute(bought,'sell',price,fee)
        assert Fraction(sold.realized) == -2*Fraction(fee)
        assert Fraction(sold.cash) == Fraction(1)-2*Fraction(fee)
        assert usd(price) == '0.12'
        assert execution_price(price,'buy',fee) > price
        assert context.prec == 2 and context.traps[Inexact]
    assert exact(Fraction(1,8)) == Decimal('0.125')
    with pytest.raises(ValueError):
        exact(Fraction(1,3))


@pytest.mark.parametrize('value',[1.2,True,None,'NaN','Infinity','-Infinity','bad','1e1001'])
def test_money_rejects_unsafe_or_unsupported_inputs(value):
    with pytest.raises(ValueError):
        money(value)


@pytest.mark.parametrize('settings',[{'fee':'-1'},{'slippage_bps':'10000'},
    {'starting_cash':'0'},{'starting_cash':1.0},{'fast':True},{'fast':'1'},
    {'fast':2,'slow':2},{'mode':'paper'},{'execution_policy':'next-open'},
    {'source':' '},{'symbol':' '},{'currency':'EUR'}])
def test_invalid_immutable_settings(settings):
    with pytest.raises(ValidationError):
        config(**settings)


def test_no_borrowing_pyramiding_or_naked_sells():
    flat = Balance(cash='100')
    with pytest.raises(AccountingError,match='insufficient_cash'):
        execute(flat,'buy',Decimal('100'),Decimal('1'))
    with pytest.raises(AccountingError,match='no_position'):
        execute(flat,'sell',Decimal('100'))
    held = execute(flat,'buy',Decimal('100'))
    with pytest.raises(AccountingError,match='already_long'):
        execute(held,'buy',Decimal('1'))
    with pytest.raises(AccountingError,match='insufficient_cash_for_fee'):
        execute(held,'sell',Decimal('1'),Decimal('2'))
    for side,price,fee in [('buy','0','0'),('buy','1','-1'),('unknown','1','0')]:
        with pytest.raises(ValueError):
            execute(flat,side,Decimal(price),Decimal(fee))
    with pytest.raises(ValueError):
        value_account(flat,Decimal('-1'))
    with pytest.raises(ValidationError):
        Balance(cash='0',quantity=True)
    with pytest.raises(ValidationError):
        Balance(cash='0',cost_basis='1')


def test_strategy_derives_crossing_and_keeps_order_input_identity():
    state = pending_state()
    order = state.pending
    assert order.side == 'buy' and order.quantity == 1 and state.balance.cash == 10000
    assert order.frontier.sequence == 3 and order.frontier.revision == 1
    assert order.frontier.observation.complete
    assert order.input_revisions == tuple(evidence(r) for r in buy_history())
    assert state.cursor == state.history_count == 3
    with pytest.raises(ValidationError):
        state.config.fee = Decimal(5)


def test_bootstrap_warmup_no_crossing_and_flat_bearish_are_ignored():
    initial = new_simulation('run',config(),CREATED)
    for event,reason in [(decision(bootstrap=True),'bootstrap_only'),
        (decision(history=rows([1])),'indicator_warmup'),
        (decision(history=rows([1,2,3])),'no_crossover'),
        (decision(history=rows([1,2,1])),'already_flat'),
        (decision(history=[row(0,'1',complete=False)]),'no_completed_candle')]:
        result = transition(initial,event)
        assert result.status == 'ignored' and result.reason == reason
        assert not result.state.orders
    boot = transition(initial,decision(bootstrap=True)).state
    result = transition(boot,decision('after-bootstrap'))
    assert result.reason == 'frontier_already_evaluated'


def test_pending_and_already_long_ignore_new_bullish_signals():
    pending = pending_state()
    history = buy_history()+[row(3,'1'),row(4,'2')]
    result = transition(pending,decision('second-bull',history))
    assert result.reason == 'order_pending' and len(result.state.orders) == 1
    buy_bar = row(4,'100',sequence=4)
    bought = transition(pending,fill_event(pending,buy_bar)).state
    history = buy_history()+[buy_bar,row(5,'1',sequence=5),row(6,'2',sequence=6)]
    result = transition(bought,decision('long-bull',history))
    assert result.reason == 'already_long' and len(result.state.orders) == 1


def test_accepted_revision_does_not_rewrite_decision_or_pending_order():
    state = pending_state()
    corrected = row(1,'4',sequence=4,revision=2)
    event = decision('correction',buy_history()+[corrected])
    result = transition(state,event)
    assert result.reason == 'frontier_already_evaluated'
    assert result.state.orders == state.orders and result.state.cursor == 4
    assert state.orders[0].frontier.sequence == 3


def test_invalid_or_backdated_decision_prefix_is_rejected():
    state = pending_state()
    changed = buy_history()
    changed[0] = row(0,'9')
    with pytest.raises(ValueError,match='replaced'):
        transition(state,decision('changed-prefix',changed))
    with pytest.raises(ValueError):
        transition(state,decision('truncated',buy_history()[:2],at=state.last_at))
    with pytest.raises(ValueError,match='strictly ordered'):
        transition(state,decision('sequence',buy_history()+[buy_history()[0]]))
    with pytest.raises(ValueError,match='predate receipt'):
        transition(new_simulation('run',config(),CREATED),
                   decision(at=START+timedelta(minutes=2)))
    with pytest.raises(ValueError,match='scope'):
        transition(state,decision('scope',buy_history()+[row(3,'1',symbol='MSFT')]))
    with pytest.raises(ValidationError):
        decision(at=START.replace(tzinfo=None))


@pytest.mark.parametrize('kind',['same_candle','past_open','old_sequence','before_receipt','future_label'])
def test_fill_cannot_use_same_candle_past_open_or_unavailable_evidence(kind):
    state = pending_state()
    record = row(4,'100',sequence=4)
    at = record.observation.received_at
    if kind == 'same_candle': record = row(2,'100',sequence=4)
    elif kind == 'past_open': record = row(3,'100',sequence=4)
    elif kind == 'old_sequence': record = row(4,'100',sequence=3)
    elif kind == 'before_receipt': at = state.last_at
    elif kind == 'future_label':
        record = row(10,'100',sequence=4,received_at=at)
    with pytest.raises(ValueError,match='future-open'):
        transition(state,fill_event(state,record,at=at))
    assert state.balance.quantity == 0 and len(state.fills) == 0


def test_insufficient_cash_rejects_order_without_fill_or_cost():
    state = pending_state(starting_cash='100',fee='1')
    record = row(4,'100',sequence=4)
    result = transition(state,fill_event(state,record))
    assert result.status == 'rejected' and result.reason == 'insufficient_cash'
    assert result.state.pending is None and result.state.orders[0].status == 'rejected'
    assert result.state.balance.cash == 100 and not result.state.fills


def test_marks_keep_provisional_provenance_and_ignore_older_versions():
    state = pending_state()
    bought = transition(state,fill_event(state,row(4,'100',sequence=4))).state
    record = row(5,'110',sequence=5,complete=False)
    marked = transition(bought,MarkEvent(event_id='mark',at=record.observation.received_at,
                                         evidence=evidence(record))).state
    assert marked.valuation.unrealized == 10
    assert marked.mark.observation.source_time is None and not marked.mark.observation.complete
    newer = row(5,'111',sequence=6,revision=2,complete=False)
    result = transition(marked,MarkEvent(event_id='revision',at=newer.observation.received_at,
                                       evidence=evidence(newer)))
    assert result.state.valuation.unrealized == 11
    assert result.state.fills == bought.fills  # fill remains immutable
    for name, old,reason in [('redelivery',record,'mark_redelivery'),
                             ('older',row(4,'80',sequence=7),'older_mark')]:
        ignored = transition(result.state,MarkEvent(event_id=name,at=result.state.last_at,
                                                    evidence=evidence(old)))
        assert ignored.reason == reason and ignored.state.mark == result.state.mark
    with pytest.raises(ValueError):
        Evidence.from_record(replace(record,outcome='duplicate'))


def test_stop_cancels_pending_without_sale_and_blocks_new_commands():
    state = pending_state()
    stopped = transition(state,StopEvent(event_id='stop',at=state.last_at,reason='coursework stop')).state
    assert stopped.stopped and stopped.orders[0].status == 'cancelled'
    assert stopped.balance.quantity == 0 and stopped.balance.cash == 10000
    with pytest.raises(ValueError,match='stopped'):
        transition(stopped,decision('again'))
    held = transition(state,fill_event(state,row(4,'100',sequence=4))).state
    held_stop = transition(held,StopEvent(event_id='stop-held',at=held.last_at,reason='stop')).state
    assert held_stop.balance.quantity == 1 and held_stop.balance.realized == 0
    assert len(held_stop.fills) == 1


def test_sqlite_known_ledger_reopen_and_replay(tmp_path):
    store = store_run(tmp_path,fee='1')
    bought,marked,sold = complete_ledger(store)
    assert bought.balance.cash == 9899 and bought.balance.cost_basis == 101
    assert marked.valuation.equity == 10009 and marked.valuation.unrealized == 9
    assert sold.balance.cash == 10008 and sold.balance.realized == 8
    assert sold.valuation.equity == 10008 and sold.valuation.total_pnl == 8
    reopened = SimulationStore(store.path)
    assert reopened.state('run') == reopened.replay('run') == sold
    assert len(reopened.events('run')) == 5
    assert reopened.state('run').fills[0].evidence.observation.candle_start == START+timedelta(minutes=4)


def test_fee_slippage_persist_frozen_and_exact_strings_in_sqlite(tmp_path):
    store = store_run(tmp_path,fee='1',slippage_bps='100')
    _,_,sold = complete_ledger(store)
    assert sold.balance.cash == Decimal('10005.9') and sold.balance.realized == Decimal('5.9')
    assert sold.fills[0].execution_price == 101 and sold.fills[1].execution_price == Decimal('108.9')
    with sqlite3.connect(store.path) as connection:
        saved = connection.execute('SELECT state FROM simulation_runs').fetchone()[0]
    assert '"cash":"10005.9"' in saved
    assert '"slippage_bps":"100"' in saved
    with pytest.raises(SimulationConflict):
        store.create_run('run',config(fee='2'),CREATED)
    assert store.replay('run') == sold


def test_idempotent_event_retry_after_later_events_returns_original_result(tmp_path):
    store = store_run(tmp_path)
    first = store.apply('run',decision())
    fill = fill_event(first.state,row(4,'100',sequence=4))
    filled = store.apply('run',fill)
    assert store.apply('run',decision()) == first
    assert store.apply('run',fill) == filled
    assert len(store.events('run')) == 2 and store.state('run') == filled.state
    assert store.create_run('run',config(),CREATED) == filled.state
    with pytest.raises(SimulationConflict):
        store.apply('run',decision(bootstrap=True))
    another = fill_event(first.state,row(4,'101',sequence=4),'another-fill')
    with pytest.raises(ValueError,match='pending order'):
        store.apply('run',another)
    assert len(store.events('run')) == 2


def test_two_connections_concurrent_same_decision_and_fill_execute_once(tmp_path):
    store = store_run(tmp_path)
    def decide(_): return SimulationStore(store.path).apply('run',decision())
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(decide,range(8)))
    assert all(r == results[0] for r in results)
    state = store.state('run')
    command = fill_event(state,row(4,'100',sequence=4))
    with ThreadPoolExecutor(max_workers=4) as executor:
        fills = list(executor.map(lambda _:SimulationStore(store.path).apply('run',command),range(8)))
    assert all(r == fills[0] for r in fills)
    assert len(store.events('run')) == 2 and len(store.state('run').fills) == 1
    assert store.state('run').balance.cash == 9900


def test_concurrent_distinct_events_cannot_create_two_pending_orders(tmp_path):
    store = store_run(tmp_path)
    def decide(i): return SimulationStore(store.path).apply('run',decision(f'signal-{i}'))
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(decide,range(4)))
    assert sum(r.status == 'pending' for r in results) == 1
    assert len(store.state('run').orders) == 1 and len(store.events('run')) == 4


@pytest.mark.parametrize('table,operation',[('simulation_events','INSERT'),('simulation_runs','UPDATE')])
def test_database_failure_rolls_back_event_account_and_cursor(tmp_path,table,operation):
    store = store_run(tmp_path)
    original = store.state('run')
    with sqlite3.connect(store.path) as connection:
        connection.execute(f"CREATE TRIGGER fail BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'controlled failure'); END")
    with pytest.raises(SimulationStorageError):
        store.apply('run',decision())
    assert store.state('run') == original and store.events('run') == ()
    with sqlite3.connect(store.path) as connection: connection.execute('DROP TRIGGER fail')
    result = store.apply('run',decision())
    assert result.state.cursor == 3 and len(store.events('run')) == 1
    assert store.replay('run') == result.state


def test_domain_validation_rolls_back_without_an_audit_row(tmp_path):
    store = store_run(tmp_path)
    pending = store.apply('run',decision()).state
    invalid = fill_event(pending,row(2,'100',sequence=4),at=pending.last_at)
    with pytest.raises(ValueError): store.apply('run',invalid)
    assert store.state('run') == pending and len(store.events('run')) == 1


def test_runs_isolated_event_ids_reusable_and_bounded_event_pages(tmp_path):
    store = store_run(tmp_path)
    store.create_run('other',config(starting_cash='500'),CREATED)
    first = store.apply('run',decision())
    second = store.apply('other',decision())
    assert first.state.run_id != second.state.run_id
    assert first.state.pending.order_id != second.state.pending.order_id
    assert store.state('other').balance.cash == 500
    initial_page = store.events('run',limit=1)
    boundary = initial_page[-1][0]
    store.apply('run',fill_event(first.state,row(4,'100',sequence=4)))
    assert store.events('run',through_sequence=boundary) == initial_page
    assert len(store.events('run',after_sequence=boundary)) == 1
    for options in [{'limit':0},{'limit':1001},{'after_sequence':True},{'through_sequence':-1}]:
        with pytest.raises(ValueError): store.events('run',**options)
    with pytest.raises(SimulationStorageError): store.state('missing')
    assert second.state.balance.cash == 500


def test_foreign_and_unsupported_database_preserved(tmp_path):
    foreign = tmp_path/'travel.sqlite3'
    with sqlite3.connect(foreign) as connection:
        connection.execute('CREATE TABLE course_input(value TEXT)')
        connection.execute("INSERT INTO course_input VALUES ('keep')")
    before = hashlib.sha256(foreign.read_bytes()).hexdigest()
    with pytest.raises(SimulationStorageError): SimulationStore(foreign)
    assert hashlib.sha256(foreign.read_bytes()).hexdigest() == before
    store = SimulationStore(tmp_path/'unsupported.sqlite3')
    with sqlite3.connect(store.path) as connection: connection.execute('PRAGMA user_version=99')
    before = store.path.read_bytes()
    with pytest.raises(SimulationStorageError): SimulationStore(store.path)
    assert store.path.read_bytes() == before


@pytest.mark.parametrize('alias',['direct','symlink','hardlink'])
def test_protected_paths_and_aliases_refused_before_open(tmp_path,alias,monkeypatch):
    protected = tmp_path/'market.sqlite3'
    protected.write_bytes(b'protected read-only coursework bytes')
    target = protected
    if alias == 'symlink':
        target = tmp_path/'alias.sqlite3'
        target.symlink_to(protected)
    elif alias == 'hardlink':
        target = tmp_path/'alias.sqlite3'
        target.hardlink_to(protected)
    monkeypatch.setattr(simulation_storage,'DEFAULT_MARKET_PATH',protected)
    with pytest.raises(SimulationStorageError): SimulationStore(target)
    assert protected.read_bytes() == b'protected read-only coursework bytes'
    custom = tmp_path/'custom.sqlite3'
    custom.write_bytes(b'custom protected')
    with pytest.raises(SimulationStorageError): SimulationStore(custom,protected_paths=[custom])


def test_separate_process_reopens_replays_and_retries_without_double_spend(tmp_path):
    store = store_run(tmp_path,fee='1')
    complete_ledger(store)
    script = '''
from pathlib import Path
import sys
from backend.app.market.simulation_storage import SimulationStore
store=SimulationStore(Path(sys.argv[1]))
assert store.state('run') == store.replay('run')
assert str(store.state('run').balance.cash) == '10008'
_,command,original=store.events('run')[0]
assert store.apply('run',command) == original
assert len(store.events('run')) == 5
'''
    result = subprocess.run([sys.executable,'-c',script,str(store.path)],
                            cwd=Path(__file__).resolve().parents[2],capture_output=True,text=True)
    assert result.returncode == 0,result.stderr


def test_tampered_saved_projection_is_detected_by_event_replay(tmp_path):
    store = store_run(tmp_path)
    state = store.apply('run',decision()).state
    with sqlite3.connect(store.path) as connection:
        altered = state.model_dump_json().replace('"cash":"10000"','"cash":"1"')
        connection.execute('UPDATE simulation_runs SET state=?',(altered,))
    with pytest.raises(SimulationStorageError,match='replay differs'):
        store.replay('run')


def test_completed_future_clock_evidence_cannot_create_a_decision():
    record = row(20,'3',sequence=1,received_at=START+timedelta(minutes=1))
    with pytest.raises(ValueError,match='decision clock'):
        transition(new_simulation('run',config(),CREATED),
                   decision(history=[record],at=START+timedelta(minutes=2)))


def test_later_decision_cannot_omit_or_replace_used_fill_evidence():
    state = pending_state()
    actual = row(4,'100',sequence=4)
    filled = transition(state,fill_event(state,actual)).state
    omitted = decision('omitted',buy_history(),at=filled.last_at)
    with pytest.raises(ValueError,match='previously used'):
        transition(filled,omitted)
    changed = row(4,'200',sequence=4)
    with pytest.raises(ValueError,match='previously used'):
        transition(filled,decision('changed',buy_history()+[changed]))


def test_fill_rollback_keeps_cash_order_fills_and_cursor_then_retries_once(tmp_path):
    store = store_run(tmp_path,fee='1')
    pending = store.apply('run',decision()).state
    command = fill_event(pending,row(4,'100',sequence=4))
    with sqlite3.connect(store.path) as connection:
        connection.execute("CREATE TRIGGER fail_fill BEFORE UPDATE ON simulation_runs BEGIN SELECT RAISE(ABORT,'controlled failure'); END")
    with pytest.raises(SimulationStorageError):
        store.apply('run',command)
    assert store.state('run') == pending and len(store.events('run')) == 1
    assert pending.balance.cash == 10000 and pending.pending is not None
    with sqlite3.connect(store.path) as connection: connection.execute('DROP TRIGGER fail_fill')
    reopened = SimulationStore(store.path)
    result = reopened.apply('run',command)
    assert result.state.balance.cash == 9899 and len(result.state.fills) == 1
    assert reopened.apply('run',command) == result and len(reopened.events('run')) == 2
    assert reopened.replay('run') == result.state


def test_pending_order_survives_restart_without_an_implicit_fill(tmp_path):
    store = store_run(tmp_path)
    pending = store.apply('run',decision()).state
    reopened = SimulationStore(store.path)
    assert reopened.state('run') == reopened.replay('run') == pending
    assert reopened.state('run').pending is not None and not reopened.state('run').fills


def test_provisional_revision_duplicates_and_late_insertions_cannot_retrade(tmp_path):
    from backend.app.market.storage import MarketStore
    market = MarketStore(tmp_path/'controlled-source.sqlite3')
    initial = [market.ingest(record.observation) for record in buy_history()]
    state = transition(new_simulation('run',config(),CREATED),decision(history=initial)).state
    extra = [row(1,'5',sequence=4),row(1,'5',sequence=5),
             row(0,'9',sequence=6),row(5,'99',sequence=7,complete=False)]
    history = list(initial)
    for i, supplied in enumerate(extra):
        history.append(market.ingest(supplied.observation))
        at = max([state.last_at]+[r.observation.received_at for r in history])
        result = transition(state,decision(f'reconcile-{i}',history,at=at))
        assert result.reason == 'frontier_already_evaluated'
        assert result.state.orders == state.orders and not result.state.fills
        state = result.state
    assert state.cursor == 7


def test_imports_do_not_open_databases_or_connect_to_any_feed():
    script = """
import sqlite3,socket

def forbidden(*args,**kwargs):
    raise AssertionError('external effect during import')

sqlite3.connect=forbidden
socket.socket.connect=forbidden
from backend.app.market import accounting,simulation,simulation_storage
assert simulation.SimulationConfig(dataset_identity='synthetic').mode == 'controlled'
"""
    result = subprocess.run([sys.executable,'-c',script],
                            cwd=Path(__file__).resolve().parents[2],capture_output=True,text=True)
    assert result.returncode == 0,result.stderr
