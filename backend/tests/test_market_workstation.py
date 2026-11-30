"""Bounded presentation adapters and explicitly synthetic browser harness."""
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from backend.app.market.indicator_routes import router
from backend.app.market.backtest_routes import MAX_BODY_BYTES
from backend.app.market.simulation import Evidence
from backend.scripts.market_workstation_demo import create_workstation_demo
from backend.tests.test_market_indicators import START, row


def payload(records=None):
    records=records or [row(i,str(value)) for i,value in enumerate([3,2,1,2,3,2,1])]
    return {'cursor':max(r.sequence for r in records),'fast':2,'slow':3,'snapshot':{
        'kind':'snapshot','provenance':'controlled','candles':[Evidence.from_record(r).model_dump(mode='json') for r in records]}}


@pytest.fixture
def client():
    app=FastAPI();app.include_router(router)
    with TestClient(app) as client: yield client


def test_projection_uses_known_backend_values_and_original_revision_metadata(client):
    response=client.post('/api/market/indicators',json=payload())
    assert response.status_code==200,response.text
    body=response.json()
    assert body['projection_only'] and body['cursor']==7
    assert [point['slow_exact'] for point in body['points']]==[None,None,'2','5/3','2','7/3','2']
    assert [(i,p['crossover']) for i,p in enumerate(body['points']) if p['crossover']]==[(4,'bullish'),(6,'bearish')]
    assert body['points'][3]['slow_decimal']=='1.666666666666666666666666666666667'


def test_projection_excludes_provisional_and_handles_late_head_revisions(client):
    records=[row(0,'3'),row(2,'1',sequence=2,revision=4,inferred=True),row(1,'2',sequence=3),
             row(3,'4',sequence=4,complete=False)]
    body=client.post('/api/market/indicators',json=payload(records)).json()
    assert body['eligible_count']==3 and body['excluded_unfinished_count']==1
    assert body['points'][-1]['revision']==4 and body['points'][-1]['sequence']==2
    assert body['points'][-1]['source_time'] is None
    assert body['points'][-1]['completion_basis']=='successor_observed'
    assert body['points'][-1]['slow_exact']=='2'


@pytest.mark.parametrize('change',[{'fast':True},{'fast':3},{'slow':1001},{'cursor':1}])
def test_projection_rejects_invalid_context(client,change):
    value=payload();value.update(change)
    assert client.post('/api/market/indicators',json=value).status_code==422


def test_projection_bounds_body_scope_duplicates_and_raw_price_expansion(client):
    value=payload()
    value['snapshot']['candles'][0]['observation']['close']='1e999999999'
    assert client.post('/api/market/indicators',json=value).status_code==422
    value=payload();value['snapshot']['candles'][0]['observation']['symbol']='MSFT'
    assert client.post('/api/market/indicators',json=value).status_code==422
    value=payload();value['snapshot']['candles']*=200
    assert client.post('/api/market/indicators',json=value).status_code in (413,422)
    assert client.post('/api/market/indicators',content=b'x'*(MAX_BODY_BYTES+1),headers={'content-type':'application/json'}).status_code==413
    assert client.post('/api/market/indicators',content='{}').status_code==415


def test_projection_hash_stable_for_same_heads_but_changes_with_revision(client):
    value=payload()
    first=client.post('/api/market/indicators',json=value).json()
    assert client.post('/api/market/indicators',json=value).json()==first
    value['snapshot']['candles'][0]=Evidence.from_record(row(0,'4',sequence=8,revision=2)).model_dump(mode='json')
    value['cursor']=8
    revised=client.post('/api/market/indicators',json=value).json()
    assert revised['input_hash']!=first['input_hash'] and revised['points'][2]['slow_exact']=='7/3'


def test_controlled_demo_exposes_saved_ledger_and_keeps_all_storage_temporary(tmp_path):
    app=create_workstation_demo(tmp_path)
    with TestClient(app) as client:
        value=client.get('/api/market/backtests/controlled-ledger').json()
        assert value['dataset']['provenance']=='controlled'
        assert value['stats']['ending_cash']=='10008' and value['stats']['realized_pnl']=='8'
        assert client.post('/api/market/backtests/controlled-ledger/replay').json()['replay_equal']
        assert app.state.market_service.store is None and app.state.market_service.task is None
        assert set(p.name for p in tmp_path.iterdir())=={'controlled-backtests.sqlite3'}
        assert Path(app.state.backtest_database_path).parent==tmp_path
