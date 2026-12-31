import tempfile
import unittest
from pathlib import Path

from pipeline import game_edits as ge

SRC = """using System;

public class Foo : MonoBehaviour
{
\tprivate int m_a;

\tpublic void Bar(int x)
\t{
\t\tif (x > 0)
\t\t{
\t\t\tm_a = x;
\t\t}
\t\tDebug.Log("{ not a brace }");
\t}

\tpublic void Bar(string s)
\t{
\t\tm_a = s.Length;
\t}

\tpublic class Inner
\t{
\t\tpublic void Baz() { var t = transform.FindChild("x"); }
\t}
}
"""


class LocateTest(unittest.TestCase):
    def test_finds_method_span_with_braces_in_strings(self):
        s, e = ge.member_span(SRC, "Foo.Bar")
        body = SRC[s:e]
        self.assertTrue(body.lstrip().startswith("public void Bar(int x)"))
        self.assertTrue(body.rstrip().endswith("}"))
        self.assertNotIn("string s", body)

    def test_overload_by_index_and_nested_class(self):
        s, e = ge.member_span(SRC, "Foo.Bar#2")
        self.assertIn("string s", SRC[s:e])
        s, e = ge.member_span(SRC, "Foo.Inner.Baz")
        self.assertIn("FindChild", SRC[s:e])

    def test_missing_member_raises(self):
        with self.assertRaises(ge.EditError):
            ge.member_span(SRC, "Foo.Nope")


class OpsTest(unittest.TestCase):
    def test_in_member_edit_counts_matches(self):
        out = ge.InMember("Foo.Bar", [(r"m_a = x;", "m_a = x * 2;")]).apply_text(SRC)
        self.assertIn("m_a = x * 2;", out)
        self.assertIn("m_a = s.Length;", out)
        with self.assertRaises(ge.EditError):
            ge.InMember("Foo.Bar", [(r"nothing", "x")]).apply_text(SRC)

    def test_rename(self):
        out = ge.Rename(r"\.FindChild\(", ".Find(").apply_text(SRC)
        self.assertIn('transform.Find("x")', out)

    def test_replace_add_remove_member(self):
        out = ge.ReplaceMember("Foo.Bar#2", "\tpublic void Bar(string s) { }\n").apply_text(SRC)
        self.assertIn("public void Bar(string s) { }", out)
        out = ge.AddMembers("Foo", "\tpublic int Added;\n").apply_text(SRC)
        self.assertIn("public int Added;", out)
        self.assertLess(out.index("Added"), out.rindex("}"))
        out = ge.InsertAfter("Foo.Bar", "\tpublic int After;\n").apply_text(SRC)
        self.assertIn("\t}\n\tpublic int After;\n\n\tpublic void Bar(string s)", out)
        out = ge.RemoveMember("Foo.Bar").apply_text(SRC)
        self.assertNotIn("int x", out)
        self.assertIn("string s", out)

    def test_lines_checks_hash(self):
        import hashlib
        text = "a\nb\nc\n"
        sha = hashlib.sha256(b"b\n").hexdigest()[:16]
        self.assertEqual(ge.Lines(2, 1, sha, "B1\nB2\n").apply_text(text), "a\nB1\nB2\nc\n")
        self.assertEqual(ge.Lines(2, 0, hashlib.sha256(b"").hexdigest()[:16], "x\n").apply_text(text), "a\nx\nb\nc\n")
        with self.assertRaises(ge.EditError):
            ge.Lines(1, 1, sha, "").apply_text(text)

    def test_material_shader_map(self):
        mat = "Material:\n  m_Shader: {fileID: 4800000, guid: aaa, type: 3}\n"
        out = ge.MaterialShaderMap({(4800000, "aaa"): ("bbb", 4800000, 3)}).apply_text(mat)
        self.assertEqual(out, "Material:\n  m_Shader: {fileID: 4800000, guid: bbb, type: 3}\n")


class ApplyTest(unittest.TestCase):
    def test_apply_recipe_to_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "A").mkdir()
            (root / "A/Foo.cs").write_text(SRC)
            (root / "A/Gone.cs").write_text("x")
            recipe = ge.Recipe("t", [ge.Delete(["A/Gone.cs"]),
                                     ge.File("A/Foo.cs", [ge.Rename(r"FindChild", "Find")])])
            changed = ge.apply_recipe(root, recipe)
            self.assertFalse((root / "A/Gone.cs").exists())
            self.assertIn("Find(", (root / "A/Foo.cs").read_text())
            self.assertEqual(sorted(changed), ["A/Foo.cs", "A/Gone.cs"])

    def test_delete_of_missing_file_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ge.EditError):
                ge.apply_recipe(Path(d), ge.Recipe("t", [ge.Delete(["nope.cs"])]))


SCENE = """%YAML 1.1
--- !u!1 &10
GameObject:
  m_Component:
  - 4: {fileID: 11}
  - 114: {fileID: 12}
  - 114: {fileID: 13}
  m_Name: A
--- !u!114 &12
MonoBehaviour:
  m_GameObject: {fileID: 10}
  m_Script: {fileID: 11500000, guid: dead, type: 3}
--- !u!114 &13
MonoBehaviour:
  m_GameObject: {fileID: 10}
  m_Script: {fileID: 1301386320, guid: olddll, type: 3}
"""


class SceneTest(unittest.TestCase):
    def test_remove_missing_scripts_and_their_component_entries(self):
        out = ge.RemoveScripts({"dead"}).apply_text(SCENE)
        self.assertNotIn("&12", out)
        self.assertNotIn("fileID: 12}", out)
        self.assertIn("&13", out)

    def test_remap_script_reference(self):
        out = ge.ScriptRemap({(1301386320, "olddll"): (11500000, "pkg")}).apply_text(SCENE)
        self.assertIn("m_Script: {fileID: 11500000, guid: pkg, type: 3}", out)



GRAIN = """namespace UnityStandardAssets.ImageEffects
{
\tpublic class NoiseAndGrain : Effect
\t{
\t\tprivate void BuildMesh(Mesh mesh)
\t\t{
\t\t\tfor (float num9 = 0f; num9 < 1f; num9 += num3)
\t\t\t{
\t\t\t\tfor (float num10 = 0f; num10 < 1f; num10 += num4)
\t\t\t\t{
\t\t\t\t\tAdd(num9, num10);
\t\t\t\t}
\t\t\t}
\t\t}
\t}
}
"""
COPIER = """public class ScreenCopier : MonoBehaviour
{
\tpublic Texture2D asTexture()
\t{
\t\tTexture2D t = new Texture2D(Screen.width, Screen.height);
\t\tt.ReadPixels(new Rect(0f, 0f, Screen.width, Screen.height), 0, 0);
\t\treturn t;
\t}
}
"""
FLOW = """public class FlowBase : MonoBehaviour
{
\tprotected void SetAnimatedCameraCoroutine(Coroutine coroutine)
\t{
\t\tm_IncidentalCamCoroutine = coroutine;
\t}

\tprotected IEnumerator StopIncidentalCameraRoutine()
\t{
\t\tif (m_IncidentalCamCoroutine != null)
\t\t{
\t\t\tStopCoroutine(m_IncidentalCamCoroutine);
\t\t}
\t\tyield break;
\t}
}
"""
FLAGS = """%YAML 1.1
--- !u!1 &10
GameObject:
  m_Name: Flag_03
--- !u!1 &20
GameObject:
  m_Name: Flag_01
--- !u!137 &11
SkinnedMeshRenderer:
  m_GameObject: {fileID: 10}
  m_Bones:
  - {fileID: 99}
  m_RootBone: {fileID: 99}
--- !u!183 &22
Cloth:
  m_GameObject: {fileID: 20}
--- !u!137 &21
SkinnedMeshRenderer:
  m_GameObject: {fileID: 20}
  m_Bones: []
  m_BlendShapeWeights: []
  m_RootBone: {fileID: 0}
"""


class ConsoleErrorsTest(unittest.TestCase):
    def setUp(self):
        from pipeline.game_edits.recipes import r035_console_errors as r
        self.r = r
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        scripts = "Assets/Scripts/Assembly-CSharp/"
        self.files = {
            "Assets/Plugins/Assembly-CSharp-firstpass/UnityStandardAssets/ImageEffects/NoiseAndGrain.cs": GRAIN,
            scripts + "ScreenCopier.cs": COPIER, scripts + "FlowBase.cs": FLOW, r.FLAG_SCENE: FLAGS}
        for name, text in self.files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)

    def test_the_recipe_is_applied_and_fixes_each_file(self):
        from pipeline.game_edits.recipes import ALL
        self.assertIn(self.r.RECIPE, ALL)
        self.assertEqual(sorted(ge.apply_recipe(self.root, self.r.RECIPE)), sorted(self.files))
        grain, copier, flow, flags = ((self.root / n).read_text() for n in self.files)
        self.assertIn("for (int column = 0; column < num5; column++)", grain)
        self.assertIn("float num10 = row * num4;", grain)
        self.assertNotIn("+= num", grain)
        self.assertNotIn("Screen.width", copier)
        self.assertEqual(copier.count("screenCopy.height"), 2)
        self.assertIn("m_IncidentalCamOwner = this;", flow)
        self.assertIn("m_IncidentalCamOwner.StopCoroutine(m_IncidentalCamCoroutine);", flow)
        self.assertIn("private static FlowBase m_IncidentalCamOwner;", flow)
        self.assertEqual(flags.count("  m_Bones:\n  - {fileID: 99}\n"), 2)
        self.assertNotIn("m_RootBone: {fileID: 0}", flags)

    def test_a_scene_with_windows_line_ends_is_fixed_too(self):
        p = self.root / self.r.FLAG_SCENE
        p.write_bytes(FLAGS.replace("\n", "\r\n").encode())
        self.assertEqual(self.r.link_flag_bone(self.root), [self.r.FLAG_SCENE])
        self.assertEqual(p.read_bytes().count(b"- {fileID: 99}"), 2)

    def test_a_scene_without_these_flags_stays_as_it_is(self):
        p = self.root / self.r.FLAG_SCENE
        p.write_text(FLAGS.replace("Flag_03", "Other"))
        before = p.read_bytes()
        self.assertEqual(self.r.link_flag_bone(self.root), [])
        self.assertEqual(p.read_bytes(), before)
        p.unlink()
        self.assertEqual(self.r.link_flag_bone(self.root), [])


if __name__ == "__main__":
    unittest.main()
