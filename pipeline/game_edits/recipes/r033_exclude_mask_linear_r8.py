"""033-exclude-mask-linear-r8."""
from pipeline.game_edits import *  # noqa: F401,F403

STEPS = [
    # R8 is a data mask, not a colour texture. Unity 6 has no R8 sRGB RenderTexture support, so the
    # default read/write mode fails on Windows before falling back to RGBA8.
    File("Assets/Scripts/Assembly-CSharp/EffectExcludeMask.cs", [
        InMember("EffectExcludeMask.RefreshCommandBuffer", [(
            r"RenderTextureFormat\.R8\)", "RenderTextureFormat.R8, RenderTextureReadWrite.Linear)", 2)]),
    ]),
]

RECIPE = Recipe("033-exclude-mask-linear-r8", STEPS)
