"""Bounded historical backtest API. It never subscribes or fetches market data."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Path as PathParameter
from starlette.concurrency import run_in_threadpool

from .bounded_request import bounded_model, MAX_BODY_BYTES
from .backtest import BacktestRequest
NameParam=Annotated[str,PathParameter(min_length=1,max_length=128,pattern=r"^[A-Za-z0-9_.:-]+$")]
from .backtest_storage import (BacktestConflict, BacktestNotFound, BacktestStorageError,
                               BacktestStore, DEFAULT_BACKTEST_PATH)
from .storage import DEFAULT_MARKET_PATH


router=APIRouter(prefix="/api/market/backtests",tags=["historical-backtests"])
LIMITATIONS=["Retrospective corrected-bar test; not point-in-time observation replay.",
             "Next selected completed open and idealized costs do not establish executable prices.",
             "No dividends/corporate actions, liquidity model, optimization or future-profit guarantee."]


def _store(request, *, create=False):
    path=Path(getattr(request.app.state,'backtest_database_path',DEFAULT_BACKTEST_PATH))
    if not create and not path.exists(): raise BacktestNotFound("No saved backtest runs.")
    protected=[getattr(request.app.state,name) for name in
               ('database_path','skills_database_path','market_database_path') if hasattr(request.app.state,name)]
    return BacktestStore(path,protected_paths=protected)


def gaps(run):
    complete=[item for item in run.snapshot.candles if item.observation.complete]
    return tuple({'previous_end':previous.observation.candle_end.isoformat(),
                  'next_start':current.observation.candle_start.isoformat()}
                 for previous,current in zip(complete,complete[1:])
                 if previous.observation.candle_end!=current.observation.candle_start)


def summary(run):
    return {'sequence':run.sequence,'run_id':run.run_id,'status':'completed',
        'config':run.config.model_dump(mode='json'),'snapshot_hash':run.snapshot_hash,
        'dataset':run.snapshot.model_dump(mode='json',exclude={'candles'}),
        'candle_count':len(run.snapshot.candles),'eligible_count':run.result.processed_bars,
        'excluded_unfinished_count':len(run.snapshot.candles)-run.result.processed_bars,
        'gap_count':len(gaps(run)),'stats':run.result.stats.model_dump(mode='json'),
        'final_balance':run.result.final_balance.model_dump(mode='json'),'limitations':LIMITATIONS}


def _errors(action):
    try:
        return action()
    except BacktestNotFound as error:
        raise HTTPException(404,'Backtest run not found.') from error
    except BacktestConflict as error:
        raise HTTPException(409,'Run ID is already bound to different immutable inputs.') from error
    except (BacktestStorageError,OSError) as error:
        raise HTTPException(503,'Historical backtest storage or source snapshot unavailable.') from error
    except (ValueError,ArithmeticError) as error:
        raise HTTPException(422,'Invalid or unsupported historical backtest inputs or limits.') from error


@router.post('',status_code=201)
async def create_backtest(request: Request):
    """Accept a <=1 MiB BacktestRequest; all market input is local/supplied."""
    command=await bounded_model(request,BacktestRequest)
    def create():
        store=_store(request,create=True)
        market_path=Path(getattr(request.app.state,'market_database_path',DEFAULT_MARKET_PATH))
        return summary(store.create(command,request.app.state.backtest_now_provider(),market_path=market_path))
    return await run_in_threadpool(lambda:_errors(create))


@router.get('')
def list_backtests(request: Request,
                   after_sequence: Annotated[int,Query(ge=0,le=9223372036854775807)]=0,
                   limit: Annotated[int,Query(ge=1,le=100)]=50):
    path=Path(getattr(request.app.state,'backtest_database_path',DEFAULT_BACKTEST_PATH))
    if not path.exists(): return {'items':[],'next_after_sequence':after_sequence}
    def listing():
        runs=_store(request).list(after_sequence=after_sequence,limit=limit)
        return {'items':runs,'next_after_sequence':runs[-1]['sequence'] if runs else after_sequence}
    return _errors(listing)


@router.get('/{run_id}')
def get_backtest(request: Request, run_id: NameParam):
    return _errors(lambda:summary(_store(request).get(run_id)))


@router.get('/{run_id}/items/{section}')
def get_items(request: Request, run_id: NameParam,
              section: Literal['candles','orders','fills','trades','decisions','equity','gaps'],
              offset: Annotated[int,Query(ge=0,le=1001)]=0,
              limit: Annotated[int,Query(ge=1,le=100)]=50):
    def page():
        run=_store(request).get(run_id)
        items=(run.snapshot.candles if section=='candles' else gaps(run) if section=='gaps'
               else getattr(run.result,section))
        selected=items[offset:offset+limit]
        return {'run_id':run_id,'snapshot_hash':run.snapshot_hash,'section':section,
                'total':len(items),'items':[item.model_dump(mode='json') if hasattr(item,'model_dump') else item
                                          for item in selected],
                'next_offset':offset+len(selected) if offset+len(selected)<len(items) else None}
    return _errors(page)


@router.post('/{run_id}/replay')
def replay_backtest(request: Request, run_id: NameParam):
    return _errors(lambda:{'replay_equal':True,**summary(_store(request).replay(run_id))})
