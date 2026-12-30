"""Bound provider work separately from database writes. Log metadata only."""
import json
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextvars import copy_context
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

pool=ThreadPoolExecutor(max_workers=4)
limit=12
loglock=Lock()


def event(kind,**fields):
    record=dict(utc=datetime.now(timezone.utc).isoformat(),kind=kind,**fields)
    try:
        with loglock:
            dest=Path(__file__).resolve().parents[1]/".local"/"requests.jsonl"
            dest.parent.mkdir(exist_ok=True)
            with dest.open("a",encoding="utf8") as file:
                print(json.dumps(record),file=file)
    except OSError:
        pass


def bounded(fn,*args):
    started=time.monotonic()
    future=pool.submit(copy_context().run,fn,*args)
    status="success"
    try:
        return future.result(timeout=limit)
    except TimeoutError:
        future.cancel()
        status="deadline"
        raise
    except Exception as exc:
        status=type(exc).__name__
        code=getattr(exc,"code",None)
        if isinstance(code,int):
            status+=f"-{code}"
        raise
    finally:
        event("provider",status=status,ms=round(1000*(time.monotonic()-started)))
