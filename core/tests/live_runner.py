"""Opt-in bridge for local browser tests. Production workers use runworker."""

import os
import threading
from contextlib import contextmanager

from django.db import connections


@contextmanager
def dispatching(enabled):
    if not enabled:
        yield
        return
    if os.getenv("CB_RUNNER_IP") != "127.0.0.1":
        raise RuntimeError("浏览器测试只能使用专用本机隔离节点。")
    from runs import dispatcher, services

    services.refresh()
    if not services.health()["available"]:
        connections.close_all()
        raise RuntimeError("未接通验收隔离节点，不能运行")
    stop = threading.Event()

    def dispatch():
        try:
            while not stop.is_set():
                services.refresh()
                pk = dispatcher.claim()
                if pk:
                    dispatcher.dispatch(pk, stop)
                else:
                    stop.wait(0.55)
        finally:
            connections.close_all()

    thread = threading.Thread(target=dispatch, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(15)
