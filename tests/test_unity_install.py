import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import unity_install

NO_LICENSE_LOG = """[Licensing::Module] Error: Access token is unavailable; failed to update
No valid Unity Editor license found. Please activate your license.
"""
OK_LOG = """[Licensing::Module] Successfully resolved entitlement details
Exiting batchmode successfully now!
"""
NOISY_OK_LOG = """[Licensing::Module] LicensingClient has failed validation; ignoring
[Licensing::Module] Successfully launched the LicensingClient
Exiting batchmode successfully now!
"""


class StatusTest(unittest.TestCase):
    def test_missing_unlicensed_ready(self):
        self.assertEqual(unity_install.status("v", find=lambda v: None, licensed=lambda e: True), "missing")
        self.assertEqual(unity_install.status("v", find=lambda v: Path("/u"), licensed=lambda e: False), "unlicensed")
        self.assertEqual(unity_install.status("v", find=lambda v: Path("/u"), licensed=lambda e: True), "ready")

    def test_licence_log_parsing(self):
        self.assertFalse(unity_install.log_says_licensed(NO_LICENSE_LOG, 1))
        self.assertTrue(unity_install.log_says_licensed(OK_LOG, 0))
        self.assertTrue(unity_install.log_says_licensed(NOISY_OK_LOG, 0))
        self.assertFalse(unity_install.log_says_licensed(OK_LOG, 1))

    def test_licensed_runs_a_throwaway_project(self):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            Path(argv[argv.index("-logFile") + 1]).write_text(OK_LOG)
            return mock.Mock(returncode=0)

        self.assertTrue(unity_install.licensed(Path("/u/Unity"), run=run))
        argv = calls[0]
        self.assertEqual(argv[0], str(Path("/u/Unity")))
        for flag in ("-batchmode", "-quit", "-nographics", "-createProject"):
            self.assertIn(flag, argv)


class HubTest(unittest.TestCase):
    def test_hub_paths(self):
        self.assertEqual(unity_install.hub_exe("darwin"), Path("/Applications/Unity Hub.app/Contents/MacOS/Unity Hub"))
        with tempfile.TemporaryDirectory() as d, mock.patch.dict("os.environ", {"LOCALAPPDATA": d}):
            self.assertTrue(str(unity_install.hub_exe("win32")).endswith("Unity Hub.exe"))

    def test_headless_install_argv(self):
        argv = unity_install.install_argv(Path("/h/Unity Hub"), "6000.6.10f1", "40e81493c67d")
        self.assertEqual(argv, [str(Path("/h/Unity Hub")), "--", "--headless", "install", "--version", "6000.6.10f1",
                                "--changeset", "40e81493c67d"])

    def test_install_needs_hub_and_reports_failure(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(unity_install.UnityInstallError):
                unity_install.install("v", "c", hub=Path(d) / "missing", run=lambda *a, **k: None)
            hub = Path(d) / "hub"
            hub.write_text("")
            found = iter([None, Path("/u/Unity")])
            got = unity_install.install("v", "c", hub=hub, run=lambda a, **k: mock.Mock(returncode=0, stdout="", stderr=""),
                                        find=lambda v: next(found))
            self.assertEqual(got, Path("/u/Unity"))
            with self.assertRaises(unity_install.UnityInstallError):
                unity_install.install("v", "c", hub=hub, run=lambda a, **k: mock.Mock(returncode=1, stdout="no", stderr=""),
                                      find=lambda v: None)

    def test_hub_4_on_windows_is_found_and_hub_3_is_preferred(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"ProgramFiles": str(Path(d) / "pf"), "LOCALAPPDATA": str(Path(d) / "local")}
            hub3 = Path(d) / "pf" / "Unity Hub" / "Unity Hub.exe"
            hub4 = Path(d) / "local" / "Microsoft" / "WindowsApps" / "unityhub.exe"
            with mock.patch.dict("os.environ", env):
                self.assertEqual(unity_install.hub_exe("win32"), hub3)
                hub4.parent.mkdir(parents=True)
                hub4.write_text("")
                self.assertEqual(unity_install.hub_exe("win32"), hub4)
                hub3.parent.mkdir(parents=True)
                hub3.write_text("")
                self.assertEqual(unity_install.hub_exe("win32"), hub3)
            self.assertTrue(unity_install.hub_is_v4(hub4))
            self.assertFalse(unity_install.hub_is_v4(hub3))

    def test_hub_version_on_macos(self):
        import plistlib
        with tempfile.TemporaryDirectory() as d:
            hub = Path(d) / "Unity Hub.app" / "Contents" / "MacOS" / "Unity Hub"
            hub.parent.mkdir(parents=True)
            for version, v4 in (("3.22.6", False), ("4.0.4", True), ("10.1", True), ("x", False)):
                (hub.parents[1] / "Info.plist").write_bytes(plistlib.dumps({"CFBundleShortVersionString": version}))
                self.assertEqual(unity_install.hub_is_v4(hub), v4, version)

    def test_command_line_tool_in_the_hub_package_folder(self):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d)
            with mock.patch.dict("os.environ", {"LOCALAPPDATA": d}):
                import os
                os.environ.pop("UNITY_CLI_HOME", None)
                self.assertIsNone(unity_install.unity_cli("win32"))
                tool = local / "Packages/UnityTechnologies.UnityHub_abc/LocalCache/Local/Unity/bin/unity.exe"
                tool.parent.mkdir(parents=True)
                tool.write_text("")
                self.assertEqual(unity_install.unity_cli("win32"), tool)
                own = local / "Unity" / "bin" / "unity.exe"
                own.parent.mkdir(parents=True)
                own.write_text("")
                self.assertEqual(unity_install.unity_cli("win32"), own)

    def test_hub_4_installs_with_the_command_line_tool(self):
        with tempfile.TemporaryDirectory() as d:
            hub = Path(d) / "unityhub.exe"
            hub.write_text("")
            calls = []

            def run(argv, **kw):
                calls.append(argv)
                return mock.Mock(returncode=0, stdout="", stderr="")

            found = iter([None, Path("/u/Unity")])
            got = unity_install.install("6000.6.10f1", "40e81493c67d", hub=hub, run=run, find=lambda v: next(found),
                                        cli=lambda: Path("/t/unity"))
            self.assertEqual(got, Path("/u/Unity"))
            self.assertEqual(calls, [[str(Path("/t/unity")), "install", "6000.6.10f1", "-c", "40e81493c67d", "--yes",
                                      "--non-interactive", "--no-banner"]])
            with self.assertRaises(unity_install.UnityInstallError) as cm:
                unity_install.install("v", "c", hub=hub, run=run, find=lambda v: None, cli=lambda: None)
            self.assertIn("open Unity Hub", str(cm.exception))
            self.assertEqual(len(calls), 1)

    def test_signature_check_on_macos(self):
        good = mock.Mock(returncode=0, stdout="", stderr="Authority=Developer ID Application: Unity Technologies SF (9QW8UQUTAA)\nTeamIdentifier=9QW8UQUTAA\n")
        bad = mock.Mock(returncode=0, stdout="", stderr="Authority=Developer ID Application: Unity Technologies SF (XXXX)\nTeamIdentifier=XXXX\n")
        self.assertTrue(unity_install.signed_by_unity(Path("/x.app"), "darwin", run=lambda a, **k: good))
        self.assertFalse(unity_install.signed_by_unity(Path("/x.app"), "darwin", run=lambda a, **k: bad))

    def test_signature_check_on_windows(self):
        good = mock.Mock(returncode=0, stdout="Valid|CN=Unity Technologies SF, O=Unity Technologies SF\n", stderr="")
        bad = mock.Mock(returncode=0, stdout="NotSigned|\n", stderr="")
        self.assertTrue(unity_install.signed_by_unity(Path("C:/x.exe"), "win32", run=lambda a, **k: good))
        self.assertFalse(unity_install.signed_by_unity(Path("C:/x.exe"), "win32", run=lambda a, **k: bad))
        for subject in ("CN=Evil, O=Unity Technologies Fake Ltd", "CN=O=Unity Technologies SF, O=Evil",
                        "CN=x, OU=Unity Technologies SF, O=Evil"):
            fake = mock.Mock(returncode=0, stdout="Valid|" + subject + "\n", stderr="")
            self.assertFalse(unity_install.signed_by_unity(Path("C:/x.exe"), "win32", run=lambda a, **k: fake), subject)
        quoted = mock.Mock(returncode=0, stdout='Valid|CN="Unity Technologies SF", O="Unity Technologies SF", C=US\n', stderr="")
        self.assertTrue(unity_install.signed_by_unity(Path("C:/x.exe"), "win32", run=lambda a, **k: quoted))


if __name__ == "__main__":
    unittest.main()
