import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    from PIL import Image
except ImportError:  # the plain test run has no Pillow; the builder venv has
    Image = None

from pipeline import art_pack, build_web


def png(color) -> bytes:
    b = io.BytesIO()
    Image.new("RGBA", (8, 8), color).save(b, "PNG")
    return b.getvalue()


def make_page(root: Path) -> None:
    files = {
        "art/ui/a.png": png((200, 10, 10, 0)),
        "art/fx/map.png": png((1, 2, 3, 255)),
        "art/fonts/f.ttf": b"font",
        "art/manifest.json": json.dumps({"schema": 1, "ui": {"a": "art/ui/a.png", "list": ["art/ui/a.png"]},
                                         "effects": {"map": "art/fx/map.png"}, "fonts": {"body": "art/fonts/f.ttf"}}).encode(),
        "i18n/index.json": b'{"default":"en","languages":{}}',
        "js/main.js": b"//",
        "index.html": b"<html>",
    }
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


@unittest.skipIf(Image is None, "Pillow not installed")
class ArtPackTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.page = self.root / "page"
        make_page(self.page)
        self.map_png = (self.page / "art/fx/map.png").read_bytes()
        self.neutral = self.root / "neutral"
        (self.neutral / "js").mkdir(parents=True)
        self.pack = self.root / art_pack.FILE_NAME
        self.version = art_pack.build(self.page, self.pack)

    def test_pack_holds_only_art_and_texts(self):
        files = art_pack.read(self.pack)
        self.assertEqual(sorted(files), ["art/fonts/f.ttf", "art/fx/map.png", "art/manifest.json", "art/ui/a.webp",
                                         "i18n/index.json"])
        self.assertEqual(files["art/ui/a.webp"][0], "image/webp")
        self.assertEqual(files["art/fonts/f.ttf"], ("font/ttf", b"font"))

    def test_manifest_names_the_converted_pictures(self):
        m = json.loads(art_pack.read(self.pack)["art/manifest.json"][1])
        self.assertEqual(m["ui"]["a"], "art/ui/a.webp")
        self.assertEqual(m["ui"]["list"], ["art/ui/a.webp"])
        self.assertEqual(m["effects"]["map"], "art/fx/map.png")

    def test_converted_picture_keeps_size_and_alpha(self):
        im = Image.open(io.BytesIO(art_pack.read(self.pack)["art/ui/a.webp"][1]))
        self.assertEqual((im.format, im.size), ("WEBP", (8, 8)))
        self.assertEqual(im.convert("RGBA").getpixel((4, 4))[3], 0)

    def test_effect_maps_are_untouched(self):  # their colours are coordinates
        self.assertEqual(art_pack.read(self.pack)["art/fx/map.png"][1], self.map_png)

    def test_same_input_gives_the_same_version(self):
        self.assertEqual(art_pack.build(self.page, self.root / "again.pack"), self.version)
        self.assertEqual(self.version, hashlib.sha256(self.pack.read_bytes()).hexdigest()[:16])

    def test_neutral_page_is_refused(self):  # no art/manifest.json
        with self.assertRaises(ValueError):
            art_pack.build(self.neutral, self.root / "n.pack")

    def test_foreign_file_is_refused(self):
        (self.root / "x").write_bytes(b"something else")
        with self.assertRaises(ValueError):
            art_pack.read(self.root / "x")


@unittest.skipIf(Image is None, "Pillow not installed")
class BuildWebPackTest(unittest.TestCase):
    """build_web.main keeps <work>/PhoneArt.pack in step with the page in <work>/web-dist."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.work = self.root / "work"
        self.pack = self.work / art_pack.FILE_NAME
        self.cfg = self.root / "local.json"
        self.cfg.write_text(json.dumps({"work_dir": str(self.work)}))

    def run_main(self, mode, *args):
        def fake_build(web, out, assets, **kw):
            if mode == "art":
                make_page(Path(out))
            return {"mode": mode, "files": 1, "version": "v", "warnings": []}
        with mock.patch.object(build_web, "build", fake_build), mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(build_web.main(["--config", str(self.cfg), *args]), 0)

    def test_art_build_writes_the_pack(self):
        self.run_main("art")
        self.assertIn("art/manifest.json", art_pack.read(self.pack))

    def test_neutral_build_removes_an_old_pack(self):
        self.work.mkdir()
        self.pack.write_bytes(b"old")
        self.run_main("neutral", "--no-art")
        self.assertFalse(self.pack.exists())

    def test_other_output_folder_leaves_the_pack_alone(self):
        self.work.mkdir()
        self.pack.write_bytes(b"old")
        self.run_main("neutral", "--no-art", "--out", str(self.root / "site"))
        self.assertEqual(self.pack.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
