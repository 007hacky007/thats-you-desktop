import unittest
from pathlib import Path

try:
    import yaml
except ImportError:
    yaml = None

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"
WF = WORKFLOWS / "release.yml"


@unittest.skipIf(yaml is None, "PyYAML not installed")
class WorkflowTest(unittest.TestCase):
    def test_matrix_builds_both_systems_as_drafts(self):
        wf = yaml.safe_load(WF.read_text())
        job = wf["jobs"]["build"]
        plats = {m["platform"]: m["artifact"] for m in job["strategy"]["matrix"]["include"]}
        self.assertEqual(plats, {"macos-arm64": "ThatsYou-Builder-macOS.dmg", "win-x64": "ThatsYou-Builder-Windows.exe"})
        self.assertEqual(wf["permissions"], {"contents": "read"})
        rel = wf["jobs"]["release"]
        self.assertEqual(rel["permissions"], {"contents": "write"})
        self.assertEqual(rel["needs"], "build")
        release = [s for s in rel["steps"] if str(s.get("uses", "")).startswith("softprops/action-gh-release")][0]
        self.assertTrue(release["with"]["draft"])
        import re
        for j in wf["jobs"].values():
            for st in j["steps"]:
                if "uses" in st:
                    self.assertRegex(st["uses"], r"@[0-9a-f]{40}$", "actions pinned to a commit")
        names = [s.get("name") for s in job["steps"]]
        self.assertIn("Tests", names)
        self.assertLess(names.index("Tests"), names.index("Package"))


@unittest.skipIf(yaml is None, "PyYAML not installed")
class PhonePageWorkflowTest(unittest.TestCase):
    """phone-page.yml publishes the neutral page at the address finished games store."""

    def setUp(self):
        self.wf = yaml.safe_load((WORKFLOWS / "phone-page.yml").read_text())
        self.job = self.wf["jobs"]["publish"]
        self.steps = self.job["steps"]

    def index(self, text):
        return next(i for i, s in enumerate(self.steps) if text in s.get("run", "") + s.get("uses", ""))

    def test_runs_when_the_page_changes_or_by_hand(self):
        on = self.wf.get("on", self.wf.get(True))  # YAML 1.1 reads the key "on" as true
        self.assertIn("workflow_dispatch", on)
        self.assertEqual(on["push"]["branches"], ["master"])
        self.assertEqual(sorted(on["push"]["paths"]), sorted([
            "web/**", "pipeline/build_web.py", "pipeline/web_common.py", ".github/workflows/phone-page.yml"]))

    def test_actions_are_pinned_to_a_commit(self):
        for s in self.steps:
            if "uses" in s:
                self.assertRegex(s["uses"], r"@[0-9a-f]{40}$")

    def test_tests_come_before_the_upload_and_the_page_has_no_art(self):
        build = self.steps[self.index("pipeline.build_web")]["run"]
        self.assertIn("--no-art", build)
        self.assertIn("--out _site/p1", build)
        self.assertLess(self.index("node --test"), self.index("actions/upload-pages-artifact"))
        self.assertLess(self.index("pipeline.build_web"), self.index("actions/upload-pages-artifact"))
        upload = self.steps[self.index("actions/upload-pages-artifact")]
        self.assertEqual(upload["with"]["path"], "_site")

    def test_only_the_rights_it_needs(self):
        self.assertEqual(self.wf["permissions"], {"contents": "read", "pages": "write", "id-token": "write"})
        self.assertEqual(self.job["environment"]["name"], "github-pages")


if __name__ == "__main__":
    unittest.main()
