"""Voices of languages a dump lacks, taken from another release of That's You! (for example French
from CUSA02009). Only the Wwise language folders are used; the game, its text and questions stay."""
from __future__ import annotations

from pathlib import Path

from pipeline.wwise_bank import not_installed

AUDIO = Path("Media/StreamingAssets/Audio/GeneratedSoundBanks/PS4")
LANGUAGE_INFO = Path("Media/StreamingAssets/Localisation/LanguageInfo.txt")
REFERENCE = "English(UK)"
# Wwise folder -> Localisation.LocaleCode, as serialised in the game's Party-Master scene
CODES = {"French(France)": 3, "Italian": 4, "German": 5, "Spanish(Spain)": 6, "Portuguese(Portugal)": 7,
         "Polish": 8, "Russian": 9, "Danish": 12, "Finnish": 13, "Norwegian": 14, "Swedish": 15, "Dutch": 16,
         "Turkish": 17, "Greek": 21, "Czech": 23, "Hungarian": 24}


class VoicesError(Exception):
    pass


def _banks(folder: Path) -> set[str]:
    return {p.name for p in folder.glob("*.bnk")}


def _has(game: Path, language: str) -> bool:
    folder = game / AUDIO / language
    return bool(_banks(folder)) and not not_installed(folder)


def select(donor: Path, base: Path, update: Path) -> dict[str, Path]:
    """{language: donor folder} of the languages the donor has and the player's game does not."""
    donor, base, update = Path(donor), Path(base), Path(update)
    reference = _banks(base / AUDIO / REFERENCE) | _banks(update / AUDIO / REFERENCE)
    out = {}
    for language in CODES:
        if not _has(donor, language) or _has(base, language) or _has(update, language):
            continue
        if _banks(donor / AUDIO / language) != reference:
            raise VoicesError(f"the {language} voices do not match this version of the game")
        out[language] = donor / AUDIO / language
    if not out:
        raise VoicesError("the extra voices package has no language that your game is missing")
    return out


def enable(game: Path, languages) -> None:
    """Add the languages to the list the game offers (without it, it falls back to English)."""
    info = Path(game) / LANGUAGE_INFO
    codes = info.read_text().strip().split(",")
    codes += [str(CODES[n]) for n in languages if str(CODES[n]) not in codes]
    info.write_text(",".join(codes))
