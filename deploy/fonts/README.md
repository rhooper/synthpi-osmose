# deploy/fonts — faces this appliance ships rather than finds

`osmose/qt/config.py`'s `load_bundled()` registers every `.ttf`/`.otf` in this
directory with Qt **before** any face is resolved, so a font here wins over
whatever the machine happens to have. `deploy.sh` rsyncs the directory to the
Pi like any other part of the tree.

**FONTS ARE LAYOUT HERE.** The surface is budgeted to the pixel and a face that
resolves differently on two machines is two different layouts — which is
exactly what happened before this directory existed: the dev Mac rendered every
picture in DIN Condensed while the panel ran Piboto Condensed, 35% wider for
`F#4`, so every render taken on the Mac flattered the panel. A bundled face is
the only way a render on one machine is evidence about the other.

## What is here, and why

### `Oswald[wght].ttf` — the note labels (`Theme.faceNarrow`)

A condensed screen gothic, and the narrowest face measured that still has
enough weight to read on a dark panel at arm's length. It serves ONE thing:
the played-note labels in `VoiceNotes.qml`, which sit on a ~17.8px-per-semitone
axis and run into each other when two adjacent notes are held.

Chosen by measurement, at EQUAL CAP HEIGHT — a face that is narrow because it
draws small is not narrower, and comparing raw advance widths at one pixel size
says nothing. Normalised to Piboto Condensed's own cap height (12.1px at 17px),
`F` and `G` and the `F#4 G4` pair:

| face | `F` | `G` | pair | |
|---|---|---|---|---|
| Yanone Kaffeesatz | 5.6 | 6.9 | 35.1 | lighter; thin stems on a dark panel |
| **Oswald** | **5.9** | **8.0** | **35.6** | **chosen** |
| Pathway Gothic One | 5.8 | 7.3 | 35.6 | one weight, stencil-thin |
| Fjalla One | 6.0 | 7.5 | 36.4 | heaviest, tightest spacing |
| Fira Sans Extra Condensed | 7.2 | 9.5 | 39.9 | |
| PT Sans Narrow | 7.4 | 8.8 | 40.5 | |
| *Piboto Condensed* | | | *43.8* | *what the panel drew before* |
| *Liberation Sans Narrow* | | | *42.6* | *the Arial Narrow attempt: 2.7%* |
| Roboto Condensed | 8.7 | 10.6 | 46.9 | |
| IBM Plex Sans Condensed | 9.1 | 11.3 | 51.2 | wider than Piboto |

19% narrower than Piboto on the pair. It still does not make two adjacent
semitones separate — nothing at a legible size does, against 17.8px of spacing
— it makes the collision smaller.

**It is drawn at `Theme.sizeNote` (15) and not `sizeLabel` (17)**, because
Oswald's cap height at 17px is larger than Piboto's. Swapping the face and
keeping the number would have made the labels visibly BIGGER while the table
above says they got narrower, which is the trap this whole comparison exists to
avoid.

**Licence: SIL Open Font License 1.1** — `OFL-Oswald.txt`, shipped unmodified
beside the font, which is what the OFL asks for. Upstream is
<https://github.com/googlefonts/OswaldFont> via the Google Fonts repository;
the file here is `ofl/oswald/Oswald[wght].ttf` copied unmodified.

```
sha256  5b38c246e255a12f5712d640d56bcced0472466fc68983d2d0410ec0457c2817
```

**THIS IS NOT THE `HakenMidi.h` QUESTION AND MUST NOT BE CONFLATED WITH IT.**
The OFL is a real grant, satisfied by shipping the font unmodified with its
licence text — the same shape as `scripts/vendor/`'s EPL-2.0 elkjs, and
equally settled. `HakenMidi.h` remains unresolved; see CLAUDE.md's Status.

## What is NOT here, deliberately

The panel's own label and value faces (`Theme.faceLabel` / `faceValue`) are
still resolved against what the machine has — Piboto Condensed and DejaVu Sans
Mono on the Pi, installed by `deploy/pi/install.sh`. Every width budget on the
surface was measured against those, so bundling a replacement would move every
one of them at once. The narrow role exists precisely so one drawing could
change face without that happening.
