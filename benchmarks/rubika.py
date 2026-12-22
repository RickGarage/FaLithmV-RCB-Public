"""Mocked Rubika integration: the unmodified IDKRubika library over real HTTP against benchmarks/fakerubika.py."""
import asyncio
import io
import tempfile
import time
import unittest

from .fakerubika import TOKEN, FakeRubika
from .fakeweb import FakeWeb
from .performance import spread


async def round_trips(n=40):
    """Time from a member's message being available on the API until the answer arrives there."""
    from falithmv.config import Config
    from rcb.config import Settings
    from rcb.rubika import RubikaApp, RubikaBridge, RubikaTransport
    from rcb.runtime import Runtime
    api, lat, chat = FakeRubika(), [], "g0BENCH000000001"
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(token=TOKEN, api_base=api.base_url, data_dir=tmp, batch_window=0.0, poll_interval=0.01, drop_pending=False, flood_messages=1000,
                            repeat_limit=1000, engine=Config(db_path=":memory:"))
        app = await asyncio.to_thread(RubikaApp, TOKEN, tmp, api.base_url, 5)
        task = asyncio.create_task(RubikaBridge(app, Runtime(settings, RubikaTransport(app), web=FakeWeb())).poll(settings))
        for i in range(n):
            t = time.perf_counter()
            api.say(chat, "u0BENCH000000001", f"فالیتم {i} + ۱ چنده؟", str(i))
            while len(api.sent) <= i and time.perf_counter() - t < 10:
                await asyncio.sleep(0.001)
            lat.append((time.perf_counter() - t) * 1000)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    api.close()
    return {**spread(lat), "answered": len(api.sent), "sent_once_each": len({m["reply_to_message_id"] for m in api.sent}) == len(api.sent) == n}


def run():
    try:
        import requests  # noqa: F401 - required by IDKRubika
    except ImportError:
        raise SystemExit("the rubika category needs `pip install -r requirements.txt`") from None
    from tests import test_rubika
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream, verbosity=0).run(unittest.defaultTestLoader.loadTestsFromModule(test_rubika))
    bad = [str(t[0]) for t in result.failures + result.errors]
    return {"live_rubika_tested": False, "scenarios": result.testsRun, "passed": result.testsRun - len(bad) - len(result.skipped),
            "skipped": len(result.skipped), "failures": bad, "round_trip_local_http": asyncio.run(round_trips())}
