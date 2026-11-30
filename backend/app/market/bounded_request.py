"""Streaming size limit shared by market calculation endpoints."""
from fastapi import HTTPException
from pydantic import ValidationError

MAX_BODY_BYTES=1048576


async def bounded_model(request, model, *, label='backtest'):
    if request.headers.get('content-type','').split(';')[0].lower()!='application/json':
        raise HTTPException(415,f'A JSON {label} request is required.')
    declared=request.headers.get('content-length')
    if declared is not None:
        if not declared.isascii() or not declared.isdigit() or len(declared)>12:
            raise HTTPException(400,'Invalid request size.')
        if int(declared)>MAX_BODY_BYTES: raise HTTPException(413,f'{label.title()} body exceeds 1 MiB.')
    chunks=[]; size=0
    async for chunk in request.stream():
        size+=len(chunk)
        if size>MAX_BODY_BYTES: raise HTTPException(413,f'{label.title()} body exceeds 1 MiB.')
        chunks.append(chunk)
    try:
        return model.model_validate_json(b''.join(chunks))
    except ValidationError as error:
        raise HTTPException(422,f'Invalid bounded {label} request.') from error
