################################################################################
# config.py — which fonts this machine actually has.
#
# ─── FONTS ARE LAYOUT ────────────────────────────────────────────────────────
#
# Every width budget on the surface was measured against a CONDENSED face.
# Without one the panel comes up overlapping and elided with no error anywhere,
# so the resolution below is not cosmetic — it is the difference between a
# surface and a mess. QML's `font` value type exposes `family` — one string, not
# a CSS-style fallback stack — so the winner has to be picked here, against what
# is installed, and handed over.
#
# What it is handed to is `models/Ui`, registered as a QML singleton. This
# file used to own that object as well; it owns only the resolution now.
################################################################################

from pathlib import Path

from PySide6.QtGui import QFontDatabase

#: Font files shipped with the deployment, registered before anything is
#: resolved. This is how IBM Plex wins on a Pi OS Lite image, which has neither
#: it nor Piboto Condensed.
FONT_DIR = Path(__file__).resolve().parents[2] / "deploy" / "fonts"

# In preference order. IBM Plex leads because it was drawn for an engineering
# identity and is the intended look; DIN Condensed is the industrial-measurement
# face macOS happens to ship, and is a close second for an instrument panel.
LABEL_FACES = [
    "IBM Plex Sans Condensed",
    "DIN Condensed",
    "Avenir Next Condensed",
    "Roboto Condensed",
    "Piboto Condensed",          # ships with Raspberry Pi OS
    "DejaVu Sans Condensed",
    "Noto Sans",
    "DejaVu Sans",
]

# ── A THIRD ROLE, AND WHY IT IS NOT JUST A LINE IN `LABEL_FACES` ────────────
#
# The note labels (`VoiceNotes.qml`) want the narrowest face the machine has,
# and nothing else on the panel does. Adding a narrower face to `LABEL_FACES`
# would have re-lettered the WHOLE surface — every knob caption, every tab,
# the preset panel — and every width budget on it was measured against
# whichever face that list resolves to. A tab does not report leaving the
# panel; it simply is not drawn. So the note labels get their own preference
# list instead, and nothing already measured moves.
#
# OSWALD LEADS IT, AND IT IS BUNDLED rather than resolved — `deploy/fonts/`,
# registered by `load_bundled()` above before anything is resolved, so the Pi
# and the dev Mac draw the IDENTICAL face. That is not tidiness: every picture
# taken on the Mac before this was DIN Condensed while the panel ran Piboto
# Condensed, 35% wider for `F#4`, so no render was evidence about the panel.
#
# CHOSEN BY MEASUREMENT AT EQUAL CAP HEIGHT — a face that is narrow because it
# draws SMALL is not narrower, and raw advance widths at one pixel size say
# nothing. Normalised to Piboto's own cap height, `F` 5.9 and `G` 8.0 against
# Piboto's pair total of 43.8px: Oswald's is 35.6, i.e. 19% narrower. The full
# table, and the four faces it was chosen from, is in `deploy/fonts/README.md`.
#
# THE TWO BEHIND IT ARE FALLBACKS FOR A MISSING BUNDLE. Liberation Sans Narrow
# is Arial Narrow's metrics under a licence this project can ship (`install.sh`
# installs it) and Arial Narrow itself is what the dev Mac has. Both were tried
# as the PRIMARY and were worth only 2.7% on the pair, which is why a bundled
# face was the answer instead.
#
# The tail is the label list, so a machine with none of them gets exactly what
# it got before this role existed.
NARROW_FACES = [
    "Oswald",                    # deploy/fonts/, OFL — see that README
    "Liberation Sans Narrow",    # install.sh puts this on the Pi
    "Arial Narrow",              # the dev Mac has this and not Liberation
    *LABEL_FACES,
]

# Mono numerals read as measurement rather than styling.
VALUE_FACES = [
    "IBM Plex Mono",
    "SF Mono",
    "Menlo",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Courier New",
]


def load_bundled(font_dir: Path | None = None) -> list[str]:
    """Register any font files shipped in deploy/fonts/. Returns what was added."""
    font_dir = font_dir or FONT_DIR
    if not font_dir.is_dir():
        return []

    added: list[str] = []
    for path in sorted(font_dir.glob("*.[to]tf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id != -1:
            added.extend(QFontDatabase.applicationFontFamilies(font_id))
    return added


def resolve(preferences: list[str], installed: set[str] | None = None) -> str:
    """First preference that is actually installed, else the last as a hint."""
    installed = installed if installed is not None else set(QFontDatabase.families())
    for family in preferences:
        if family in installed:
            return family
    return preferences[-1]


def resolve_all(font_dir: Path | None = None) -> dict[str, str]:
    """Register bundled fonts, then pick a family for each role."""
    load_bundled(font_dir)
    installed = set(QFontDatabase.families())
    return {"faceLabel": resolve(LABEL_FACES, installed),
            "faceValue": resolve(VALUE_FACES, installed),
            "faceNarrow": resolve(NARROW_FACES, installed)}
