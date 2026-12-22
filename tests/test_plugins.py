"""External algorithms: nothing runs without approval, and the sandbox holds against code that tries to get out."""
import asyncio
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from benchmarks.fakeweb import FakeWeb
from falithmv.config import Config
from falithmv.core import FaLithmV
from falithmv.plugins import BUILT_IN, Approvals, PluginError, Sandbox, manifest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (ROOT / "algorithm" / "_template_sandboxed.py").read_text(encoding="utf-8")
IN_PROCESS = '''
from pathlib import Path
from falithmv.base import BaseAlgorithm, Result
Path(__file__).with_suffix(".ran").touch()
class X(BaseAlgorithm):
    number, name = 1000, "x"
    def match(self, ctx): return 0.99 if "ققنوس" in ctx.plain else 0.0
    def run(self, ctx): return Result("اجرا شد")
'''


class Folder(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        for f in (ROOT / "algorithm").glob("algorithm_*.py"):
            shutil.copy(f, self.dir)
        self.approvals = str(self.dir / "plugins.json")

    def engine(self):
        core = FaLithmV(Config(db_path=":memory:", algorithms_dir=str(self.dir), approvals_path=self.approvals), web=FakeWeb())
        self.addCleanup(core.close)
        return core


class Trust(Folder):
    def test_built_in_list_matches_the_folder(self):
        self.assertEqual(BUILT_IN, {f.name for f in (ROOT / "algorithm").glob("algorithm_*.py")})

    def test_unknown_file_is_never_executed(self):
        file = self.dir / "algorithm_1000_x.py"
        file.write_text(IN_PROCESS, encoding="utf-8")
        core = self.engine()
        self.assertIsNone(core.algorithm(1000))
        self.assertIn(file.name, core.skipped)
        self.assertFalse(file.with_suffix(".ran").exists())

    def test_trusted_file_runs_until_it_changes(self):
        file = self.dir / "algorithm_1000_x.py"
        file.write_text(IN_PROCESS, encoding="utf-8")
        Approvals(self.approvals).approve(file, "trusted")
        self.assertEqual(os.stat(self.approvals).st_mode & 0o077, 0)
        self.assertIsNotNone(self.engine().algorithm(1000))
        file.with_suffix(".ran").unlink()
        file.write_text(IN_PROCESS + "\n# changed", encoding="utf-8")
        core = self.engine()
        self.assertIsNone(core.algorithm(1000))
        self.assertIn("changed", core.skipped[file.name])
        self.assertFalse(file.with_suffix(".ran").exists())

    def test_built_in_names_and_numbers_are_reserved(self):
        with self.assertRaises(PluginError):
            Approvals(self.approvals).approve(self.dir / "algorithm_005_math.py", "trusted")
        with self.assertRaises(PluginError):
            manifest(TEMPLATE.replace("1001", "5"))
        with self.assertRaises(PluginError):
            manifest("PLUGIN = dict(number=1001)")

    def test_no_sandbox_means_off(self):
        file = self.dir / "algorithm_1001_reverse.py"
        file.write_text(TEMPLATE, encoding="utf-8")
        Approvals(self.approvals).approve(file, "sandboxed")
        core = self.engine()
        core.sandbox._problem = "no namespaces here"
        core.reload()
        self.assertIsNone(core.algorithm(1001))
        self.assertIn("no namespaces here", core.skipped[file.name])


@unittest.skipIf(Sandbox().problem() and not os.environ.get("RCB_REQUIRE_SANDBOX"), f"no sandbox on this machine: {Sandbox().problem()}")
class Isolation(Folder):
    def run_code(self, body, request=None, **limits):
        return Sandbox(**limits).call("def answer(request):\n" + "\n".join("    " + line for line in body.splitlines()), request or {}).get("response")

    def test_the_probe_finds_nothing_open(self):
        self.assertEqual(Sandbox().problem(), "")

    def test_answers_through_the_bot(self):
        file = self.dir / "algorithm_1001_reverse.py"
        file.write_text(TEMPLATE, encoding="utf-8")
        Approvals(self.approvals).approve(file, "sandboxed")
        core = self.engine()
        self.assertEqual(core.ask("برعکس کن سلام")["response"], "مالس")
        self.assertIn("تهران", core.ask("پایتخت ایران کجاست؟")["response"])

    def test_cannot_reach_anything(self):
        for body in ("import socket\nsocket.create_connection(('127.0.0.1', 80), 1)", "import os\nos.fork()", "import subprocess\nsubprocess.run(['/usr/bin/true'])",
                     f"return open({str(ROOT / 'main.py')!r}).read()", "return open('/etc/passwd').read()", "return open('/proc/1/environ').read()",
                     "open('/tmp/x', 'w')", "import threading\nthreading.Thread(target=print).start()\nreturn 'x'"):
            with self.subTest(body), self.assertRaises(PluginError):
                self.run_code(body)

    def test_environment_is_empty(self):
        os.environ["RUBIKA_TOKEN_TEST"] = "secret"
        self.addCleanup(os.environ.pop, "RUBIKA_TOKEN_TEST")
        self.assertNotIn("RUBIKA", self.run_code("import os\nreturn str(dict(os.environ))"))

    def test_raw_system_calls_are_refused(self):
        out = self.run_code("import ctypes\nl = ctypes.CDLL(None)\nreturn str([l.prctl(1, 0), l.setsid(), l.unshare(0x10000000), l.socket(2, 1, 0), l.shmget(0, 4096, 0o1600), l.chroot(b'/usr'), l.mount(b'none', b'/usr', b'tmpfs', 0, None)])")
        self.assertEqual(out, str([-1] * 7))

    def test_limits(self):
        for body in ("return 'x' * 10**9", "return 'x' * 10**6", "while True: pass"):
            with self.subTest(body), self.assertRaises(PluginError):
                self.run_code(body, cpu_seconds=1)
        start = time.monotonic()
        with self.assertRaises(PluginError):
            self.run_code("import time\ntime.sleep(60)", wall_seconds=0.7)
        self.assertLess(time.monotonic() - start, 3)

    def test_nothing_survives_between_calls(self):
        body = "import builtins\nold = getattr(builtins, 'kept', 'nothing')\nbuiltins.kept = request['text']\nreturn old"
        self.assertEqual([self.run_code(body, {"text": "راز"}) for _ in range(2)], ["nothing"] * 2)

    def test_sees_only_permitted_data_of_the_asking_member(self):
        from benchmarks.harness import Sim
        source = TEMPLATE.split("def answer")[0] + "def answer(request):\n    import json\n    return json.dumps(request, ensure_ascii=False)\n"
        file = self.dir / "algorithm_1001_reverse.py"
        file.write_text(source, encoding="utf-8")

        async def talk(permissions):
            Approvals(self.approvals).approve(file, "sandboxed", permissions)
            async with Sim() as sim:
                cfg = sim.runtime.engine.cfg
                cfg.algorithms_dir, cfg.approvals_path = str(self.dir), self.approvals
                sim.runtime.engine.reload()
                await sim.say("g1", "u2", "فالیتم من عاشق کوهنوردی هستم")
                await sim.say("g1", "u1", "فالیتم من عاشق شطرنج هستم")
                return str(await sim.say("g1", "u1", "فالیتم برعکس کن سلام"))
        plain, full = asyncio.run(talk(())), asyncio.run(talk(("history", "facts")))
        self.assertIn('"text"', plain)
        self.assertNotIn("شطرنج", plain)
        self.assertIn("شطرنج", full)
        for out in (plain, full):
            self.assertNotIn("کوهنوردی", out)


if __name__ == "__main__":
    unittest.main()
