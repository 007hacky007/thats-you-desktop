import re
import unittest

from pipeline import voices
from pipeline.game_edits.recipes import r032_language_menu_extra_languages as menu


class VoicesTest(unittest.TestCase):
    def test_every_language_that_can_be_added_has_a_name_on_the_menu(self):
        named = {int(c) for c in re.findall(r"case (\d+): return", menu.HELPERS)}
        self.assertEqual(set(voices.CODES.values()) - named, set())


if __name__ == "__main__":
    unittest.main()
