import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from runs import dispatcher, services, transport
from runs.models import WorkerPulse


class Command(BaseCommand):
    help = "启动自测派发进程。仅允许使用固定内网 mTLS 隔离节点。"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="处理一条待运行记录后退出")

    def handle(self, *args, **options):
        if not transport.configured():
            raise CommandError("请配置 CB_RUNNER_IP 和 CB_RUNNER_TLS，禁止直接执行用户程序。")
        if options["once"]:
            services.refresh()
            dispatcher.expire()
            pk = dispatcher.claim()
            if pk:
                dispatcher.dispatch(pk)
            return
        stop = threading.Event()
        previous = {}
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous[sig] = signal.signal(sig, lambda *_: stop.set())
        try:
            running = set()
            refreshed = 0
            with ThreadPoolExecutor(max_workers=2, thread_name_prefix="private-dispatch") as executor:
                while not stop.is_set():
                    if time.monotonic() - refreshed >= 4:
                        close_old_connections()
                        services.refresh()
                        dispatcher.expire()
                        refreshed = time.monotonic()
                    for future in list(running):
                        if future.done():
                            running.remove(future)
                            if future.exception():
                                self.stderr.write("调度异常。任务将按租期回收，不自动重试。")
                    while len(running) < 2 and not stop.is_set():
                        pk = dispatcher.claim()
                        if not pk:
                            break
                        running.add(executor.submit(dispatcher.dispatch, pk, stop))
                    stop.wait(0.4)
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
            WorkerPulse.objects.filter(name=services.WORKER).delete()
            close_old_connections()
