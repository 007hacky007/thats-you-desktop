import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from builder import state, steps


def choices(root: Path, **kw) -> steps.Choices:
    d = dict(base=root / "base", update=root / "upd", apk=root / "a.apk", host="public",
             out=root / "out", work=root / "work")
    d.update(kw)
    return steps.Choices(**d)


class PlanTest(unittest.TestCase):
    def test_order(self):
        names = [s.name for s in steps.plan(choices(Path("/x")))]
        self.assertEqual(names, ["inputs", "unity", "merge", "extract-game", "extract-app", "project",
                                 "phone-page", "hosting", "player", "finish"])
        self.assertAlmostEqual(sum(s.weight for s in steps.plan(choices(Path("/x")))), 1.0, places=6)

    def test_config_written_for_the_pipeline(self):
        import os
        before = os.environ.get("IWYK_CONFIG")
        with tempfile.TemporaryDirectory() as d:
            c = choices(Path(d), apk=None, host="account")
            p = steps.write_config(c, page_url="https://x.example.workers.dev/")
            data = json.loads(p.read_text())
            self.assertEqual(data["work_dir"], str(Path(d) / "work"))
            self.assertNotIn("apk", data)
            self.assertEqual((data["page_host"], data["phone_page_url"]), ("url", "https://x.example.workers.dev/"))
            c = choices(Path(d))
            data = json.loads(steps.write_config(c).read_text())
            self.assertEqual((data["page_host"], data["phone_page_url"]), ("public", None))
            data = json.loads(steps.write_config(choices(Path(d), host="tunnel")).read_text())
            self.assertEqual((data["page_host"], data["phone_page_url"]), ("tunnel", None))
            # the address of the account page is not known before the hosting step
            data = json.loads(steps.write_config(choices(Path(d), host="account")).read_text())
            self.assertEqual((data["page_host"], data["phone_page_url"]), ("public", None))
            self.assertEqual(data["apk"], str(Path(d) / "a.apk"))
        self.assertEqual(os.environ.get("IWYK_CONFIG"), before, "writing the config must not change the environment")


class CommandLineTest(unittest.TestCase):
    def host(self, *args):
        from builder import __main__ as cli
        with tempfile.TemporaryDirectory() as d, mock.patch.object(steps, "build", return_value=Path(d)) as build, \
                mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            argv = ["--base", d, "--update", d, "--no-apk", "--out", d, *args]
            self.assertEqual(cli.main(argv), 0)
        return build.call_args.args[0].host

    def test_page_host_choices(self):
        self.assertEqual(self.host(), "public")
        for h in ("public", "account", "tunnel"):
            self.assertEqual(self.host("--host", h), h)
        with self.assertRaises(SystemExit):
            self.host("--host", "magic")


class RunTest(unittest.TestCase):
    def fake_steps(self, log, fail_at=None):
        out = []
        for i, name in enumerate(["a", "b", "c"]):
            def run(ctx, progress, name=name):
                log.append(name)
                progress(0.5, f"{name} half")
                if name == fail_at:
                    raise RuntimeError(f"{name} broke")
            out.append(steps.Step(name, 1 / 3, run, digest=lambda ctx, name=name: name + "-v1"))
        return out

    def test_rerun_skips_finished_steps_and_failure_leaves_no_mark(self):
        with tempfile.TemporaryDirectory() as d:
            st = state.State(Path(d))
            log, seen = [], []
            with self.assertRaises(RuntimeError):
                steps.run_all(self.fake_steps(log, fail_at="b"), None, st, lambda f, m: seen.append(f))
            self.assertEqual(log, ["a", "b"])
            self.assertTrue(st.done("a", "a-v1"))
            self.assertFalse(st.done("b", "b-v1"))
            self.assertEqual(seen, sorted(seen), "progress never goes back")
            log.clear()
            seen.clear()
            steps.run_all(self.fake_steps(log), None, state.State(Path(d)), lambda f, m: seen.append(f))
            self.assertEqual(log, ["b", "c"])
            self.assertEqual(seen[-1], 1.0)
            self.assertEqual(seen, sorted(seen), "progress never goes back")

    def test_changed_digest_reruns(self):
        with tempfile.TemporaryDirectory() as d:
            st = state.State(Path(d))
            st.mark("a", "a-v0")
            log = []
            steps.run_all(self.fake_steps(log), None, st, lambda f, m: None)
            self.assertEqual(log, ["a", "b", "c"])


class DiskTest(unittest.TestCase):
    def test_check_disk(self):
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=10 * 2**30)):
            with self.assertRaises(steps.BuildError) as cm:
                steps.check_disk(Path("/"), need_gb=60)
            self.assertIn("60 GB", str(cm.exception))
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=100 * 2**30)):
            steps.check_disk(Path("/"), need_gb=60)


class FinishTest(unittest.TestCase):
    def test_finish_moves_the_build_into_the_output_folder(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            build = d / "work" / "builds" / "mac"
            (build / "ThatsYou.app" / "Contents").mkdir(parents=True)
            (build / "iwyk-net.json").write_text("{}")
            (build / "PhonePage").mkdir()
            out = d / "out"
            got = steps.finish(build, out)
            self.assertEqual(got, out)
            self.assertTrue((out / "ThatsYou.app" / "Contents").is_dir())
            self.assertTrue((out / "iwyk-net.json").is_file())
            self.assertFalse(build.exists())

    def test_finish_removes_page_files_an_earlier_build_left(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            build, out = d / "build", d / "out"
            build.mkdir()
            (build / "PhoneArt.pack").write_text("new")
            (out / "PhonePage").mkdir(parents=True)
            (out / "cloudflared").write_text("old")
            (out / "my notes.txt").write_text("keep")
            steps.finish(build, out)
            self.assertEqual(sorted(p.name for p in out.iterdir()), ["PhoneArt.pack", "my notes.txt"])


class ReleaseDigestTest(unittest.TestCase):
    LONG = ("merge", "extract-game", "extract-app", "project")

    def digests(self, d):
        c = choices(Path(d))
        ctx = steps.Context(c)
        return {s.name: s.digest(ctx) for s in steps.plan(c) if s.name in self.LONG}

    def test_new_release_keeps_finished_steps(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("base", "upd", "a.apk"):
                (Path(d) / name).write_text(name)
            before = self.digests(d)
            self.assertEqual(sorted(before), sorted(self.LONG))
            with mock.patch("builder.VERSION", "9.9.9"), mock.patch.object(steps, "VERSION", "9.9.9", create=True):
                self.assertEqual(self.digests(d), before)
            with mock.patch.object(steps, "STEPS_VERSION", "9.9.9"):
                after = self.digests(d)
            for name in self.LONG:
                self.assertNotEqual(after[name], before[name], name)


class ProjectDigestTest(unittest.TestCase):
    def test_project_is_redone_when_the_game_edits_change(self):
        from pipeline import build_all
        with tempfile.TemporaryDirectory() as d:
            for name in ("base", "upd", "a.apk"):
                (Path(d) / name).write_text(name)
            c = choices(Path(d))
            step = next(s for s in steps.plan(c) if s.name == "project")
            ctx = steps.Context(c)
            before = step.digest(ctx)
            self.assertEqual(before, step.digest(ctx))
            with mock.patch.object(build_all.GameEdits, "digest", return_value="x"):
                self.assertNotEqual(before, step.digest(ctx))


if __name__ == "__main__":
    unittest.main()


class LockTest(unittest.TestCase):
    def test_second_builder_on_the_same_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with steps.work_lock(Path(d)):
                with self.assertRaises(steps.BuildError) as cm:
                    with steps.work_lock(Path(d)):
                        pass
                self.assertIn("already", str(cm.exception))
            with steps.work_lock(Path(d)):  # released after the first one ended
                pass

    def test_stale_lock_of_a_dead_process_is_taken_over(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / steps.LOCK_FILE).write_text("999999")
            with steps.work_lock(Path(d)):
                pass
