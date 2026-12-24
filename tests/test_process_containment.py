"""run_contained: a timeout kills the whole descendant tree, not just the child."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" / "shopfloor" / "tools"))
import process_containment

# The child starts a grandchild that sleeps for a minute and writes its pid, then sleeps itself.
GRANDCHILD = "import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(60)"
CHILD = ("import subprocess, sys, time; "
         "subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[1]]); time.sleep(60)")


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                                   # a zombie still answers kill(0)
        with open("/proc/%d/stat" % pid) as stat:
            return stat.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:                        # reaped between kill(0) and the read; /proc itself exists (skipUnless)
        return False


class RunContainedTests(unittest.TestCase):
    def test_success_returns_completed_process_with_text_output(self):
        done = process_containment.run_contained(
            [sys.executable, "-c", "import sys; print('hello'); print('err', file=sys.stderr); sys.exit(3)"],
            timeout=30)
        self.assertEqual((done.returncode, done.stdout.strip(), done.stderr.strip()), (3, "hello", "err"))

    def test_cwd_and_env_are_passed(self):
        with tempfile.TemporaryDirectory() as cwd:
            done = process_containment.run_contained(
                [sys.executable, "-c", "import os; print(os.getcwd()); print(os.environ['AP_X'])"],
                timeout=30, cwd=cwd, env=dict(os.environ, AP_X="42"))
        out = done.stdout.split()
        self.assertEqual([os.path.realpath(out[0]), out[1]], [os.path.realpath(cwd), "42"])

    def test_timeout_raises_after_killing_the_child(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            process_containment.run_contained(
                [sys.executable, "-c", "import time; time.sleep(60)"], timeout=1)
        self.assertLess(time.monotonic() - started, 20)

    def test_failing_terminate_still_kills_the_child_and_keeps_the_timeout_in_the_chain(self):
        procs, real_popen = [], subprocess.Popen

        def spy(*args, **kwargs):
            procs.append(real_popen(*args, **kwargs))
            return procs[-1]

        boom = process_containment.ContainmentError("boom")
        with mock.patch.object(process_containment.subprocess, "Popen", spy), \
                mock.patch.object(process_containment.OwnedJob, "terminate", side_effect=boom),                 mock.patch.object(process_containment.OwnedJob, "close"):  # Job close would kill it on Windows
            with self.assertRaises(process_containment.ContainmentError) as caught:
                process_containment.run_contained(
                    [sys.executable, "-c", "import time; time.sleep(60)"], timeout=1)
        self.assertIsNotNone(procs[0].wait(timeout=10), "child survived a failing terminate")
        self.assertIsInstance(caught.exception.__context__, subprocess.TimeoutExpired)

    @unittest.skipUnless(os.name == "posix" and os.path.isdir("/proc"),
                         "grandchild liveness check uses POSIX /proc")
    def test_timeout_kills_the_grandchild_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp) / "grandchild.pid"
            with self.assertRaises(subprocess.TimeoutExpired):
                process_containment.run_contained(
                    [sys.executable, "-c", CHILD, str(pid_file), GRANDCHILD], timeout=2)
            deadline = time.monotonic() + 5
            while not pid_file.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(pid_file.exists(), "the grandchild never started")
            pid = int(pid_file.read_text())
            for _ in range(100):
                if not alive(pid):
                    break
                time.sleep(0.05)
            self.assertFalse(alive(pid), "grandchild survived the timeout")


# Пишет точки, пока жива: по файлу видно, что потомка завершили (os.kill(pid, 0) на Windows — это Ctrl+C).
TICKS = ("import sys, time\nfor _ in range(400):\n"
         "    f = open(sys.argv[1], 'a'); f.write('.'); f.close(); time.sleep(0.1)\n")
# Запускает потомка, который держит унаследованный вывод, ждёт его первой точки и делает, что сказано дальше.
SPAWN = ("import os, subprocess, sys, time\n"
         "subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[1]])\n"
         "while not os.path.exists(sys.argv[1]): time.sleep(0.02)\n")


class Pipes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ticks = Path(tmp.name) / "ticks"

    def spawner(self, then):
        return [sys.executable, "-c", SPAWN + then, str(self.ticks), TICKS]

    def assert_gone(self):
        time.sleep(0.5)
        size = self.ticks.stat().st_size
        time.sleep(0.8)
        self.assertEqual(self.ticks.stat().st_size, size, "потомок жив")

    def test_success_does_not_wait_for_a_descendant_that_holds_the_output_and_kills_it(self):
        started = time.monotonic()
        done = process_containment.run_contained(self.spawner("print('ok')"), timeout=60)
        self.assertLess(time.monotonic() - started, 25)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "ok"))
        self.assert_gone()

    def test_text_goes_to_stdin(self):
        done = process_containment.run_contained(
            [sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"], timeout=30, text="one\ntwo")
        self.assertEqual(done.stdout.split(), ["ONE", "TWO"])

    def test_a_program_may_exit_without_reading_its_input(self):
        done = process_containment.run_contained([sys.executable, "-c", "pass"], timeout=30, text="x" * 3_000_000)
        self.assertEqual(done.returncode, 0)

    def test_lines_arrive_while_the_program_runs(self):
        seen, go = [], self.ticks
        code = ("import os, sys, time\nprint('first', flush=True)\n"
                "while not os.path.exists(sys.argv[1]): time.sleep(0.02)\nprint('second')")

        def on_line(line):
            seen.append(line)
            go.write_text("go")

        done = process_containment.run_contained([sys.executable, "-c", code, str(go)], timeout=20, on_line=on_line)
        self.assertEqual((seen, done.stdout.split()), (["first", "second"], ["first", "second"]))

    def test_timeout_and_stop_work_while_output_never_pauses(self):
        chatter = [sys.executable, "-c", "import time\nfor _ in range(300):\n    print('x', flush=True); time.sleep(0.01)\n"]
        slow = lambda line: time.sleep(0.05)                   # читатель отстаёт: очередь не пустеет
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            process_containment.run_contained(chatter, timeout=1, on_line=slow)
        self.assertLess(time.monotonic() - started, 6)
        stop = threading.Event()
        timer = threading.Timer(1, stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        started = time.monotonic()
        with self.assertRaises(process_containment.Stopped):
            process_containment.run_contained(chatter, timeout=60, stop=stop, on_line=slow)
        self.assertLess(time.monotonic() - started, 6)

    def test_stop_kills_the_tree_and_raises(self):
        stop = threading.Event()
        started = time.monotonic()
        with self.assertRaises(process_containment.Stopped) as got:
            process_containment.run_contained(self.spawner("print('up', flush=True)\ntime.sleep(60)"),
                                              timeout=60, stop=stop, on_line=lambda line: stop.set())
        self.assertLess(time.monotonic() - started, 25)
        self.assertIsInstance(got.exception, process_containment.ContainmentError)
        self.assert_gone()

    def test_a_set_stop_starts_nothing(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(process_containment.Stopped):
            process_containment.run_contained(self.spawner("pass"), timeout=60, stop=stop)
        self.assertFalse(self.ticks.exists())


class OwnedJobPosixTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "kill-on-job-close is a Windows Job Object feature")
    def test_killed_parent_takes_the_child_with_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            ticks = Path(tmp) / "ticks"
            child = ("import sys, time\nfor _ in range(300):\n"
                     "    f = open(sys.argv[1], 'a'); f.write('.'); f.close(); time.sleep(0.1)\n")
            parent = subprocess.Popen(
                [sys.executable, "-c", "import sys, process_containment as p; "
                 "p.run_contained([sys.executable, '-c', sys.argv[1], sys.argv[2]], timeout=60)", child, str(ticks)],
                env=dict(os.environ, PYTHONPATH=str(Path(process_containment.__file__).parent)))
            try:
                limit = time.monotonic() + 20
                while not ticks.exists() and time.monotonic() < limit:
                    time.sleep(0.05)
                self.assertTrue(ticks.exists(), "the child never started")
            finally:
                parent.kill()
                parent.wait(timeout=10)
            time.sleep(1)                       # the kernel closes the job
            size = ticks.stat().st_size
            time.sleep(1)
            self.assertEqual(ticks.stat().st_size, size, "the child outlived its parent")

    @unittest.skipUnless(os.name == "posix", "killpg is POSIX only")
    def test_terminate_kills_the_process_group(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                start_new_session=True)
        with process_containment.OwnedJob() as job:
            job.assign(proc)
            job.terminate()
        self.assertEqual(proc.wait(timeout=10), -9)

    @unittest.skipUnless(os.name == "posix", "killpg is POSIX only")
    def test_terminate_never_signals_our_own_group(self):
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])  # same group
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        with process_containment.OwnedJob() as job:
            job.assign(proc)
            job.terminate()                      # must be a no-op, and we must survive it
        self.assertIsNone(proc.poll())


if __name__ == "__main__":
    unittest.main()
