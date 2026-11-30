"""Bounded indicator projection of supplied heads; never trades or opens storage."""
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, model_validator
from starlette.concurrency import run_in_threadpool

from .accounting import FrozenModel
from .backtest import BacktestConfig, SnapshotInput, freeze_dataset
from .bounded_request import bounded_model
from .indicators import SMAConfig, SMAEngine
from .storage import ObservationRecord

router=APIRouter(prefix='/api/market',tags=['market-indicators'])


class IndicatorRequest(FrozenModel):
    cursor: Annotated[int,Field(strict=True,ge=0,le=9007199254740991)]
    fast: Annotated[int,Field(strict=True,ge=1,le=1000)]=5
    slow: Annotated[int,Field(strict=True,ge=2,le=1000)]=20
    snapshot: SnapshotInput

    @model_validator(mode='after')
    def context(self):
        SMAConfig(self.fast,self.slow)
        if any(item.sequence>self.cursor for item in self.snapshot.candles):
            raise ValueError('Indicator head exceeds its context cursor.')
        if self.snapshot.start is not None or self.snapshot.end is not None:
            raise ValueError('Projection requires the supplied full head collection, not hidden range filtering.')
        return self


def project(command):
    first=command.snapshot.candles[0].observation
    config=BacktestConfig(source=first.source,symbol=first.symbol,interval_seconds=first.interval_seconds,
                          fast=command.fast,slow=command.slow,dataset_identity='indicator-projection')
    snapshot=freeze_dataset(command.snapshot,config,datetime.now(timezone.utc))
    eligible=[item for item in snapshot.candles if item.observation.complete]
    engine=SMAEngine(SMAConfig(command.fast,command.slow))
    points=[]
    for index,item in enumerate(eligible,start=1):
        point=engine.apply(ObservationRecord(index,item.observation,'accepted',1))[-1]
        points.append({'candle_id':item.observation.candle_id,'candle_start':item.observation.candle_start.isoformat(),
            'sequence':item.sequence,'revision':item.revision,'completion_basis':item.observation.completion_basis,
            'source_time':item.observation.source_time.isoformat() if item.observation.source_time else None,
            'fast_exact':str(point.fast) if point.fast is not None else None,
            'slow_exact':str(point.slow) if point.slow is not None else None,
            'fast_decimal':str(point.fast_decimal) if point.fast_decimal is not None else None,
            'slow_decimal':str(point.slow_decimal) if point.slow_decimal is not None else None,
            'comparison':point.comparison,'crossover':point.crossover})
    return {'cursor':command.cursor,'fast':command.fast,'slow':command.slow,'input_hash':snapshot.content_hash,
            'projection_only':True,'eligible_count':len(eligible),
            'excluded_unfinished_count':len(snapshot.candles)-len(eligible),'points':points}


@router.post('/indicators')
async def indicator_projection(request: Request):
    command=await bounded_model(request,IndicatorRequest,label='indicator')
    def calculate():
        try: return project(command)
        except (ValueError,ArithmeticError) as error:
            raise HTTPException(422,'Unsupported indicator snapshot or numerical limits.') from error
    return await run_in_threadpool(calculate)
