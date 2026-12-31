"""035-console-errors: small bugs of the original game that show up as errors in the player log."""
import re

from pipeline.game_edits import *  # noqa: F401,F403

FLAG_SCENE = "Assets/_Scene/Scenarios/Scenario_07.unity"


def _renderer_of(text: str, name: str):
    """The skinned mesh renderer block of the object called `name` in a scene file, or None."""
    m = re.search(r"^--- !u!1 &(-?\d+)[^\n]*\nGameObject:\n(?:(?!^--- ).*\n)*?  m_Name: " + re.escape(name) + r"\n", text, re.M)
    if not m:
        return None
    return next((b for b in re.finditer(r"^--- !u!137 [^\n]*\n(?:(?!^--- ).*\n?)*", text, re.M)
                 if f"m_GameObject: {{fileID: {m[1]}}}\n" in b[0]), None)


def link_flag_bone(root: Path) -> list[str]:
    """Flag_01 lost its bone in the scene, so Unity 6 switches its cloth off. All these flags hang on
    the same bone; take it from Flag_03. Another release without these flags stays as it is."""
    p = Path(root) / FLAG_SCENE
    if not p.exists():
        return []
    text = p.read_text(encoding="utf-8", newline="")
    flag, other = _renderer_of(text, "Flag_01"), _renderer_of(text, "Flag_03")
    bones = other and re.search(r"  m_Bones:\n(?:  - .*\n)+", other[0])
    bone = other and re.search(r"  m_RootBone: .*\n", other[0])
    if not (flag and bones and bone and "  m_Bones: []\n" in flag[0]):
        return []
    block = flag[0].replace("  m_Bones: []\n", bones[0])
    block = re.sub(r"  m_RootBone: .*\n", lambda _: bone[0], block)
    p.write_text(text[:flag.start()] + block + text[flag.end():], encoding="utf-8", newline="")
    return [FLAG_SCENE]


STEPS = [
    # The grid is counted with Ceil but was filled by adding up floats, which makes one step too
    # many at some window sizes (1366x768, 2560x1440): an error every frame and no grain.
    File("Assets/Plugins/Assembly-CSharp-firstpass/UnityStandardAssets/ImageEffects/NoiseAndGrain.cs", [
        Rename(r"for \(float num9 = 0f; num9 < 1f; num9 \+= num3\)(\s*)\{",
               r"for (int column = 0; column < num5; column++)\1{\1\tfloat num9 = column * num3;", 1),
        Rename(r"for \(float num10 = 0f; num10 < 1f; num10 \+= num4\)(\s*)\{",
               r"for (int row = 0; row < num6; row++)\1{\1\tfloat num10 = row * num4;", 1),
    ]),
    # The copy keeps the size the window had at the start; the window can be another size by now.
    File("Assets/Scripts/Assembly-CSharp/ScreenCopier.cs", [
        InMember("ScreenCopier.asTexture", [
            (r"Screen\.width", "screenCopy.width", 2), (r"Screen\.height", "screenCopy.height", 2)]),
    ]),
    # A coroutine can only be stopped by the object that started it.
    File("Assets/Scripts/Assembly-CSharp/FlowBase.cs", [
        InMember("FlowBase.SetAnimatedCameraCoroutine", [
            (r"(\s*)m_IncidentalCamCoroutine = coroutine;",
             r"\1m_IncidentalCamCoroutine = coroutine;\1m_IncidentalCamOwner = this;", 1)]),
        InMember("FlowBase.StopIncidentalCameraRoutine", [
            (r"if \(m_IncidentalCamCoroutine != null\)", "if (m_IncidentalCamCoroutine != null && m_IncidentalCamOwner != null)", 1),
            (r"StopCoroutine\(m_IncidentalCamCoroutine\)", "m_IncidentalCamOwner.StopCoroutine(m_IncidentalCamCoroutine)", 1)]),
        AddMembers("FlowBase", "\n\tprivate static FlowBase m_IncidentalCamOwner;\n"),
    ]),
    Custom("link the bone of Flag_01", link_flag_bone),
]

RECIPE = Recipe("035-console-errors", STEPS)
