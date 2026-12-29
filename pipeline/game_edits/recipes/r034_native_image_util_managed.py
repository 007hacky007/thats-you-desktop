"""034-native-image-util-managed: unity/Port has a managed version of this PS4 plugin's class."""
from pipeline.game_edits import *  # noqa: F401,F403

STEPS = [
    Delete(["Assets/Scripts/Assembly-CSharp/NativeImageUtil.cs"]),
]

RECIPE = Recipe("034-native-image-util-managed", STEPS)
