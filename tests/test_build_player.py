import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from pipeline import build_player

LOG = """\
Refreshing native plugins compatible for Editor in 12.34 ms
Assets/Scripts/Assembly-CSharp/Foo.cs(10,5): error CS0103: The name 'x' does not exist in the current context
Assets/Scripts/Assembly-CSharp/Foo.cs(10,5): error CS0103: The name 'x' does not exist in the current context
Assets/Scripts/Assembly-CSharp/Bar.cs(3,1): warning CS0618: obsolete
Shader error in 'Wish/Water': undeclared identifier 'foo' at line 12 (on metal)
Shader error in 'Wish/Water': undeclared identifier 'foo' at line 12 (on metal)
The referenced script (Unknown) on this Behaviour is missing!
The referenced script on this Behaviour (Game Object 'Menu') is missing!
The referenced script on this Behaviour (Game Object 'Menu') is missing!
[PortBuild] scenes: 15
DllNotFoundException: dlopen(/w/project/AkSoundEngine, 1): no such file
DllNotFoundException: dlopen(/w/project/AkSoundEngine, 1): no such file
Error building Player: 2 errors
Build Finished, Result: Failure.
"""


class SummarizeLogTests(unittest.TestCase):
    def test_categories_are_deduplicated_with_counts(self):
        s = build_player.summarize_log(LOG)
        self.assertEqual(s["compiler"], [("Assets/Scripts/Assembly-CSharp/Foo.cs(10,5): error CS0103: "
                                          "The name 'x' does not exist in the current context", 2)])
        self.assertEqual(s["shader"], [("Shader error in 'Wish/Water': undeclared identifier 'foo' "
                                        "at line 12 (on metal)", 2)])
        self.assertEqual(dict(s["missing_script"]), {
            "The referenced script on this Behaviour (Game Object 'Menu') is missing!": 2,
            "The referenced script (Unknown) on this Behaviour is missing!": 1})
        self.assertIn(("Error building Player: 2 errors", 1), s["build"])
        self.assertEqual(s["result"], "Failure")
        self.assertEqual(s["exception"], [("DllNotFoundException: dlopen(/w/project/AkSoundEngine, 1): no such file", 2)])
        self.assertEqual(s["port"], ["[PortBuild] scenes: 15"])

    def test_success_result(self):
        s = build_player.summarize_log("Build Finished, Result: Success.\n")
        self.assertEqual(s["result"], "Success")
        self.assertEqual(s["compiler"], [])

    def test_format_summary_mentions_counts(self):
        text = build_player.format_summary(build_player.summarize_log(LOG), rc=1)
        self.assertIn("exit code 1", text)
        self.assertIn("compiler errors: 1 distinct", text)
        self.assertIn("(x2)", text)


class LockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "project"
        (self.project / "Temp").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def fake_run(self, lsof_out="", ps_out=""):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            out = lsof_out if argv[0] == "lsof" else ps_out
            return subprocess.CompletedProcess(argv, 0 if out else 1, stdout=out, stderr="")
        return run, calls

    def test_no_lockfile_no_process_means_free(self):
        run, calls = self.fake_run(ps_out="  12 /usr/bin/other -projectPath /elsewhere\n")
        self.assertEqual(build_player.lock_holders(self.project, run=run, plat="darwin"), [])
        self.assertFalse(any(c[0] == "lsof" for c in calls))

    def test_lockfile_held_reports_pid(self):
        (self.project / "Temp/UnityLockfile").write_text("")
        run, _ = self.fake_run(lsof_out="4242\n")
        self.assertEqual(build_player.lock_holders(self.project, run=run, plat="darwin"), [4242])

    def test_stale_lockfile_is_free(self):
        (self.project / "Temp/UnityLockfile").write_text("")
        run, _ = self.fake_run(lsof_out="")
        self.assertEqual(build_player.lock_holders(self.project, run=run, plat="darwin"), [])

    def test_unity_process_with_project_path_counts(self):
        ps = (f"  77 /Applications/Unity/Hub/Editor/x/Unity.app/Contents/MacOS/Unity -projectpath {self.project} -x\n"
              f"  78 /bin/zsh -c echo {self.project}\n")
        run, _ = self.fake_run(ps_out=ps)
        self.assertEqual(build_player.lock_holders(self.project, run=run, plat="darwin"), [77])

    def test_real_check_works_on_this_system(self):
        self.assertEqual(build_player.lock_holders(self.project), [])

    def test_build_argv(self):
        editor, project, log = Path("/U/Unity"), Path("/w/project"), Path("/w/reports/build-mac.log")
        argv = build_player.build_argv(editor, project, log)
        self.assertEqual(argv, [str(editor), "-batchmode", "-quit", "-projectPath", str(project),
                                "-executeMethod", "PortBuild.BuildMac", "-buildTarget", "OSXUniversal",
                                "-logFile", str(log)])


class WindowsLockTests(unittest.TestCase):
    """Windows has neither ps nor lsof."""

    def holders(self, out="", project="D:/My Games/.build/project", error=None):
        self.calls = []

        def run(argv, **kw):
            self.calls.append(argv)
            if error:
                raise error
            return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")
        return build_player.lock_holders(Path(project), run=run, plat="win32")

    def test_only_uses_programs_windows_has(self):
        self.assertEqual(self.holders(), [])
        self.assertEqual({c[0] for c in self.calls}, {"powershell"})

    def test_unity_with_the_project_open_is_reported(self):
        exe = '"C:\\Program Files\\Unity\\Hub\\Editor\\6000.6.10f1\\Editor\\Unity.exe"'
        out = (f'77 {exe} -projectPath "D:\\My Games\\.build\\project" -useHub -hubIPC\r\n'
               f'78 {exe} -projectPath "D:\\Other" -useHub\r\n'
               f'79 {exe} -batchmode -projectpath "d:/my games/.build/project/"\r\n'
               f'80 \r\n')
        self.assertEqual(self.holders(out), [77, 79])

    def test_path_without_quotes(self):
        out = "77 C:\\Unity\\Unity.exe -projectPath D:\\Games\\project -quit\r\n"
        self.assertEqual(self.holders(out, "D:/Games/project"), [77])
        self.assertEqual(self.holders(out, "D:/Games/project2"), [])

    def test_check_that_cannot_run_does_not_stop_the_build(self):
        self.assertEqual(self.holders(error=FileNotFoundError(2, "not found")), [])


class InstallAudioTests(unittest.TestCase):
    def test_installs_when_staged_audio_exists(self):
        with tempfile.TemporaryDirectory() as t:
            work = Path(t)
            (work / "audio/PortAudio").mkdir(parents=True)
            (work / "audio/PortAudio/manifest.json").write_text("{}")
            calls, logs = [], []

            def install(staged, project):
                calls.append((staged, project))
                return {"copied": 2, "unchanged": 5, "deleted": 0, "pruned": 0}

            r = build_player.install_audio(work, work / "project", install=install, log=logs.append)
            self.assertEqual(calls, [(work / "audio/PortAudio", work / "project")])
            self.assertEqual(r["copied"], 2)
            self.assertIn("2 copied", logs[0])

    def test_warns_and_continues_without_staged_audio(self):
        with tempfile.TemporaryDirectory() as t:
            logs = []
            r = build_player.install_audio(Path(t), Path(t) / "project",
                                           install=lambda *a: self.fail("must not install"), log=logs.append)
            self.assertIsNone(r)
            self.assertEqual(logs, ["audio: no converted audio (run python3 -m pipeline.audio); "
                                    "the player will be silent"])


if __name__ == "__main__":
    unittest.main()


class NetConfigStepTest(unittest.TestCase):
    def test_skips_without_page_url(self):
        import tempfile
        from types import SimpleNamespace
        from pipeline.build_player import write_net_config
        with tempfile.TemporaryDirectory() as d:
            msgs = []
            write_net_config(SimpleNamespace(phone_page_url=None), Path(d), log=msgs.append)
            self.assertFalse((Path(d) / "iwyk-net.json").exists())
            self.assertIn("phone_page_url", msgs[0])

    def test_writes_page_url_next_to_app(self):
        import json
        from types import SimpleNamespace
        from pipeline import config
        from pipeline.build_player import write_net_config
        out = config.REPO_ROOT / "work" / "test-net-config"
        try:
            write_net_config(SimpleNamespace(phone_page_url="https://example.invalid/iwyk/"), out, log=lambda m: None)
            data = json.loads((out / "iwyk-net.json").read_text())
            self.assertEqual(data["phone_page_url"], "https://example.invalid/iwyk/")
        finally:
            import shutil
            shutil.rmtree(out, ignore_errors=True)


class TargetArgvTest(unittest.TestCase):
    def test_windows_target(self):
        from pipeline.build_player import build_argv
        argv = build_argv(Path("/u"), Path("/p"), Path("/l"), "win")
        self.assertIn("PortBuild.BuildWin", argv)
        self.assertEqual(argv[argv.index("-buildTarget") + 1], "Win64")

    def test_mac_is_default(self):
        from pipeline.build_player import build_argv
        self.assertIn("PortBuild.BuildMac", build_argv(Path("/u"), Path("/p"), Path("/l")))


class PageHostInstallTest(unittest.TestCase):
    def test_copies_page_and_cloudflared_next_to_the_game(self):
        import tempfile
        from pipeline.build_player import install_page_host
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            web = d / "web-dist"
            (web / "js").mkdir(parents=True)
            (web / "index.html").write_text("hi")
            (web / "js" / "a.js").write_text("x")
            cf = d / "cf" / "cloudflared"
            cf.parent.mkdir()
            cf.write_text("bin")
            out = d / "build"
            (out / "PhonePage" / "stale.txt").parent.mkdir(parents=True)
            (out / "PhonePage" / "stale.txt").write_text("old")
            install_page_host(out, web, cf, log=lambda m: None)
            self.assertEqual((out / "PhonePage" / "js" / "a.js").read_text(), "x")
            self.assertFalse((out / "PhonePage" / "stale.txt").exists())
            self.assertEqual((out / "cloudflared").read_text(), "bin")
            self.assertTrue(os.access(out / "cloudflared", os.X_OK))


class WriteNetConfigTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name) / "work"
        self.out = self.work / "builds" / "mac"
        self.out.mkdir(parents=True)

    def write(self, **kw):
        from pipeline import build_player
        c = mock.Mock(work_dir=self.work, page_host="public", phone_page_url=None)
        c.configure_mock(**kw)
        with mock.patch.object(build_player, "cloudflared_binary", side_effect=AssertionError("not needed")):
            build_player.write_net_config(c, self.out, log=lambda m: None)
        return json.loads((self.out / "iwyk-net.json").read_text())

    def test_public_mode_puts_only_the_art_pack_next_to_the_game(self):
        (self.work / "PhoneArt.pack").write_bytes(b"pack")
        self.assertEqual(self.write()["page_host"], "public")
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["PhoneArt.pack", "iwyk-net.json"])
        self.assertEqual((self.out / "PhoneArt.pack").read_bytes(), b"pack")

    def test_public_mode_without_the_app(self):
        self.assertEqual(self.write()["page_host"], "public")
        self.assertEqual([p.name for p in self.out.iterdir()], ["iwyk-net.json"])

    def test_files_of_another_mode_are_removed(self):
        (self.out / "PhonePage").mkdir()
        (self.out / "PhonePage" / "index.html").write_text("old")
        for name in ("cloudflared", "cloudflared.exe", "PhoneArt.pack"):
            (self.out / name).write_text("old")
        (self.out / "ThatsYou.app").mkdir()
        self.write(page_host="url", phone_page_url="https://example.invalid/x/")
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["ThatsYou.app", "iwyk-net.json"])


class PrebuiltNativeTest(unittest.TestCase):
    def test_prebuilt_library_skips_the_go_build(self):
        import tempfile
        from pipeline import build_player, build_native
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pre = d / "prebuilt"
            (pre / "native" / "macos-arm64").mkdir(parents=True)
            (pre / "native" / "macos-arm64" / "iwyknet.dylib").write_text("lib")
            installed = []
            with mock.patch.dict(os.environ, {"IWYK_PREBUILT_DIR": str(pre)}), \
                    mock.patch.object(build_native, "build", side_effect=AssertionError("no Go build")), \
                    mock.patch.object(build_native, "install", side_effect=lambda src, proj: installed.append(src)):
                build_player.install_native(d / "work", d / "project", log=lambda m: None)
            self.assertEqual(installed, [pre / "native"])
