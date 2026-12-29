"""Compiles and runs the C# tests of the managed NativeImageUtil (toolchain shared with the audio harness)."""
import tempfile
import unittest
from pathlib import Path

from tests.test_port_audio_cs import build_and_run, find_toolchain

REPO = Path(__file__).resolve().parent.parent


class NativeImageUtilTest(unittest.TestCase):
    def test_native_image_util(self):
        tc = find_toolchain()
        if tc is None:
            self.skipTest("no .NET toolchain")
        sources = [REPO / "unity/Port/Stubs/PS4Native/Image/NativeImageUtil.cs", REPO / "tests/cs/PaTestKit.cs",
                   REPO / "tests/cs_image/NativeImageUtilTests.cs"]
        with tempfile.TemporaryDirectory() as d:
            ok, output = build_and_run(tc, "Image", sources, Path(d))
        self.assertTrue(ok, output)


if __name__ == "__main__":
    unittest.main()
