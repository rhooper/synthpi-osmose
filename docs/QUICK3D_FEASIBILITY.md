# Qt Quick 3D on this Pi — measured, 2026-08-05

**STATUS 2026-09-25.** The two pieces this enabled — the molecule and the
chain — were removed on the owner's call, and `PySide6-Addons` left
`requirements.txt` with them. Nothing below is withdrawn: the board still
runs Qt Quick 3D, the per-`Model` cost and the instancing condition (§4b)
still decide any 3D design, and `scripts/probe_quick3d.py` still
measures it once the wheel is installed by hand.

**The question.** The owner asked for the molecule and the chain to be drawn
with *"3d textures and shapes instead of 2d"*. `TODO.md` listed three routes
and named Qt Quick 3D as the third, with the download and the Pi's disk as
the cost, and nobody had measured any of it.

**This is CONTENT, not performance, and the distinction is load-bearing.**
`TODO.md` already says so and this document does not disturb it: the GPU is
idle most of every frame, nothing here is over budget, and Qt Quick 3D
would not touch the ~640 bindings that are the 2D pieces' actual cost. What
it buys is meshes, depth, lighting and real perspective — things that do not
exist yet. Nothing below is an argument for a speed-up.

**The answer is yes, with one condition that decides the whole design.**

---

## The verdict, in four lines

| | |
|---|---|
| Does the wheel exist for this Pi? | **Yes.** `pyside6_addons-6.11.1-cp310-abi3-manylinux_2_39_aarch64.whl`, 170.6 MB down, +375 MB on disk |
| Does it run on the V3D? | **Yes.** OpenGL through the RHI, 60 fps, no compositor, nothing added to X |
| Does it survive the 270° turn? | **Yes.** `View3D` in `Offscreen` mode composites through a texture and every 2D transform above it applies |
| What does it cost? | **Per `Model`, and that is the whole budget.** 80–120 `Model`s is where 60 Hz breaks. Instancing is the answer — **and it needs OpenGL ES on this board, see §4b**, or it silently draws one object. |

**§4's INSTANCED FIGURES ARE WITHDRAWN, 2026-08-05 — read §4b.** They were
taken on a scene that was drawing one cylinder. The built pieces measure
**59.5 and 59.3 fps at 12.4 and 12.9 ms of CPU a frame** on the board, which
is the number to quote.

---

## 1. Is it installed, and can it be?

`PySide6.QtQuick3D` is in **PySide6-Addons**, not in `PySide6-Essentials`
which is what `requirements.txt` names and what both the Pi and the
development Mac have. What is present today is the `.pyi` STUB and nothing
else — `QtQuick3D.pyi` with no `QtQuick3D.abi3.so` beside it, and no
`Qt/qml/QtQuick3D/` at all. **A stub file is not a module**, and a
directory listing that stops at the name says the opposite of the truth.

The wheel resolves. Read off the wheel rather than assumed, as
`f2d7b78`'s numpy branch established is the only honest way to state a tag:

```
pyside6_addons-6.11.1-cp310-abi3-manylinux_2_39_aarch64.whl   170,553,429 bytes
```

- `manylinux_2_39` needs glibc ≥ 2.39. The Pi is Trixie, **glibc 2.41**. Fine.
- `cp310-abi3` is the stable ABI, so Python 3.14 takes it.
- **`requirements.txt`'s note that "the wheel resolves at manylinux_2_31" is
  stale for 6.11.1** — `pyside6_essentials-6.11.1` is `manylinux_2_39` too,
  measured in the same resolution. So adding Addons does **not** raise the
  OS floor; Essentials already did.

**Disk.** The app's venv is **284 MB** today. Essentials + Addons together
is **659 MB** — **+375 MB**, against 6.7 GB free after the probe was
installed. Not a blocker on a 15 GB card, and not nothing either.

**AND YOU CANNOT BUY ONLY THE PART YOU WANT.** Every `libQt6Quick3D*.so`
plus the whole `Qt/qml/QtQuick3D/` tree is **18 MB** of that 375. The other
357 MB is Multimedia, Charts, PDF, WebEngine's neighbours and the rest of
the Addons wheel, which is monolithic and has no extras to narrow it. The
disk cost is twenty times the thing being bought.

## 2. Does it draw, on this board?

`scripts/probe_quick3d.py` puts a real scene up — 25 spheres on a
Fibonacci sphere, 25 cylinders, a `DirectionalLight`, a `PointLight`,
`PrincipledMaterial` with metalness and roughness, MSAA, tumbling — on the
Pi's own X display, and then **grabs the frame and judges the pixels**. A
window that maps and stays black is indistinguishable from one that drew
nothing, so the verdict is not "it did not crash".

```
QtQuick3D — 186 frames presented, rotate 270, 25 atoms
    interval mean  16.81   median  16.80   p95  16.96   max  19.40
    grab           400x1280, 1645 distinct colours in the sample
    graphics api   GraphicsApi.OpenGL
    board          throttled=0x0  frequency(48)=1500345728  temp=64.7'C
```

Lit spheres with specular terminators, shaded cylinders, real depth. On the
board's own display, with **no compositor**, X at the panel's native mode,
and `Option "Rotate"` still absent — nothing about the appliance had to
change.

`throttled=0x0` at 1500 MHz on every reading here. The old Pi figures in
this repository were taken at an undiagnosed under-voltage 600 MHz and none
of these are.

## 3. Does it survive the 270° turn?

**Yes, and the evidence is a marker rather than a vibe.** A tumbling ball
of spheres is nearly symmetric, so a grab of it says the scene DREW and says
nothing about whether the turn was applied — two claims that look identical
in one dark image. The probe draws a 120×10 bar at surface (0,0), asymmetric
in both axes.

At `--rotate 270` the bar appears at the **bottom-left of the portrait
window, 10 wide and 120 tall**: the surface's horizontal top edge became a
vertical left edge and its origin moved to the bottom. That is exactly a
270° turn, and the `View3D`'s own content and clear colour went through the
same transform with it.

**The mechanism is `renderMode: View3D.Offscreen`, which is the default.**
The 3D scene lands in a texture and the 2D scene graph draws that texture as
an ordinary quad, so every 2D transform above it applies exactly as it does
to a `Rectangle`. `Inline` shares the window's framebuffer and its depth
buffer and is the mode that would have to fight the turn. **Do not change
it.**

## 4. What it costs — and the one condition

The frame INTERVAL cannot answer this on this board. Qt paces itself to the
panel's 60 Hz whatever it is drawing, and **`vblank_mode=0` does not free
it** — Mesa honours the switch, Qt does not care, and both scenes read
16.00 ms under both render loops. So the cost lines are CPU per frame and
the load at which 60 Hz breaks.

`--atoms N` draws **2N `Model`s** (N spheres, N cylinders). 240 frames each,
rotated 270°, threaded render loop, `throttled=0x0` throughout:

| atoms | Models | interval (ms) | fps | CPU ms/frame, all threads |
|---:|---:|---:|---:|---:|
| 25 | 50 | 16.80 | 60 | 5.95 |
| 40 | 80 | 16.80 | 60 | 7.76 |
| 60 | 120 | 18.18 | 55 | 10.61 |
| 80 | 160 | 20.90 | 48 | 13.22 |
| 100 | 200 | 23.81 | 42 | 16.21 |
| 400 | 800 | 60.25 | 17 | 60.27 |
| 800 | 1600 | 120.56 | 8 | 120.76 |

**It is linear in the object count and it is CPU-bound, not GPU-bound** —
99.2% of one core at 800 Models and above, on a straight line of about
**0.075 ms of CPU per `Model` per frame**. The V3D is not the thing that
runs out.

The 2D control, the same counts as plain `Rectangle`s, for scale:

| atoms | Rectangles | interval (ms) | CPU ms/frame |
|---:|---:|---:|---:|
| 25 | 25 | 16.80 | 2.35 |
| 100 | 100 | 16.81 | 4.14 |
| 400 | 400 | 16.81 | 11.59 |
| 800 | 800 | 16.80 | 21.80 |

**1,600 `Rectangle`s hold 60 fps where 120 `Model`s do not.** Per object, a
Qt Quick 3D `Model` costs roughly **twenty-five times** a `Rectangle` here.

### ...and instancing removes the ceiling entirely

> ## ⚠ THE TABLE BELOW IS WRONG. See §4b, written 2026-08-05.
>
> **Every one of those runs was drawing ONE CYLINDER.** QRhi will not
> instance on this board's desktop OpenGL, and Qt Quick 3D does not refuse
> an instanced `Model` it cannot instance — it draws the mesh once, at the
> node's transform, in the material's base colour, silently. The flat line
> is the signature of that, and it read as the signature of a win.
>
> **The conclusion it was used for survives; the numbers do not.** Instancing
> IS the right shape for this piece and it does work on this board — under
> OpenGL ES, which §4b measures. The paragraph *"Why this decides the
> design"* below is still correct, and it is correct for a reason it did not
> state.

The same scene as **two** `Model`s carrying `InstanceList`s instead of 2N
`Model`s — identical geometry, identical lighting, identical tumble, one
draw call per mesh:

| atoms | instances | interval (ms) | fps | CPU ms/frame |
|---:|---:|---:|---:|---:|
| 25 | 50 | 16.80 | 60 | 3.12 |
| 100 | 200 | 16.80 | 60 | 3.17 |
| 400 | 800 | 16.81 | 60 | 3.14 |
| 800 | 1600 | 16.80 | 60 | 3.10 |
| 1600 | 3200 | 16.80 | 60 | 3.15 |

**Flat. 3,200 instances cost what 50 cost, and less than 25 atoms cost the
naive way.** It is also cheaper than the 2D control at every count above 25.
The per-frame cost stops being a function of the patch at all.

### Why this decides the design

The molecule's own structure, on the committed fixture: **13 column balls +
8 hub rings = 21 atoms, 25 bonds, 11 chains**. Drawn the obvious way — one
`Model` a ball, one a bond, one a chain — that is 57 `Model`s before a bond
is given any bend, and a bent bond is several. **57 is already inside the
band where 60 Hz starts to go**, and a denser patch than the fixture's would
walk straight out of it.

So: *"draw the molecule with Qt Quick 3D"* is feasible and *"draw each atom
as its own `Model`"* is not. The piece has to be built on `InstanceList`
from the first line — a cloud rebuilt when the patch changes and a fixed
cost per frame thereafter, which is the same shape as the existing
`rebuild()` / `project()` split and not a new idea to the file.

## 4a. SETTLED, AND THE ANSWER MOVED — the owner chose both machines, and
## installing it turned out to be the easy half

**2026-08-05, after §5's first bullet was written.** The owner was asked where
the dependency should live and chose **both the Mac and the Pi**, so that a 3D
piece stays visible to `render_ui.py` and to the suite. Both are installed:

| | wheel | download | venv before → after |
|---|---|---|---|
| Pi | `pyside6_addons-6.11.1-cp310-abi3-manylinux_2_39_aarch64` | 170.6 MB | 284 → 659 MB |
| Mac | `…-macosx_13_0_universal2` | 331.7 MB | 463 MB → 1.3 GB |

`from PySide6 import QtQuick3D` imports on both and `Qt/qml/QtQuick3D` is
present on both. The Pi's free disk went 6.7 → 6.9 GB net, the probe venv
having been removed in the same pass. `requirements.txt` and
`deploy/pi/install.sh` both carry it now, guarded on `import
PySide6.QtQuick3D` rather than on the install script's Qt-choice case — that
case is empty on every install after the first.

**AND THE THING THE OWNER WAS BUYING IS NOT WHAT THEY GOT.** Installing Addons
does not make a 3D piece visible to either tool, because **Qt Quick 3D draws
nothing under `QT_QPA_PLATFORM=offscreen`** — the platform both
`render_ui.py:43` and `tests/conftest.py:32` select. Offscreen means Qt Quick's
software backend, which is not QRhi-based, and `View3D` refuses rather than
degrades: `loaded: True`, no QML warning, a valid image, **one distinct
colour**. `QSG_RHI_BACKEND=metal` and `QSG_RHI=1` change nothing. Under the
default cocoa platform the same scene grabs 187 colours.

Both `setdefault`, so the environment overrides them, and that is the escape
route — a 3D piece would be rendered and tested on a REAL PLATFORM, which on
the Mac means a visible window. **That is a workflow change, not a dependency
one**, and it is the thing still unbought. The trap is in
`docs/TRAPS_SURFACE.md` under the same words.

So the two bullets below are half-answered: the machines have the wheel, and
the blindness is still there for a different reason than the one predicted.

## 4b. THE INSTANCED NUMBERS IN §4 WERE MEASURED ON A SCENE THAT DREW ONE
## CYLINDER — and the fix is one line of surface format

**2026-08-05, on the board, found by building the piece.** §4's headline —
*"3,200 instances cost what 50 cost"*, a flat 3.1 ms of CPU a frame — was
quoted twice as established fact and was not one. Recorded here in full,
because the way it went wrong is more useful than the number.

**What happened.** The molecule, ported to Qt Quick 3D on four instanced
`Model`s, came back on the Pi as **a single white cylinder filling the middle
of the panel**: 150 distinct colours in the grab where the Mac's Metal
rendering of the identical tree gave 8,555. No QML warning. No Qt message.
Every instance table correctly populated and checked — 13 destination
spheres, 8 source spheres, 75 bond segments, 33 chain segments, each with a
real position, scale and colour.

**Why.** Qt Quick 3D does not refuse an instanced `Model` whose RHI has no
instancing. It draws the mesh **once**, at the node's own transform, in the
material's base colour. `#FFFFFF` at the rig's scale is exactly what was on
the panel. The capability is a version test:

| | |
|---|---|
| Mesa 25.0.7, V3D 4.2.14 offers | desktop **GL 3.1**, and **GLES 3.1** |
| QRhi enables instancing at | desktop **GL 3.3**, or **GLES 3.0** |

The silicon can instance — `glDrawElementsInstanced` has been core since GL
3.1 — and Qt will not, because the threshold for the desktop profile is two
versions above what this board offers. **Asking for OpenGL ES on the same
driver crosses a threshold that is far lower.**

```
desktop GL 3.1   molecule    150 colours, one white cylinder
GLES 3.0         molecule  4,232 colours, the object
GLES 3.0         chain     3,765 colours, the object
```

`osmose/qt/graphics.py` sets the default `QSurfaceFormat` to OpenGL ES 3.0 on
Linux — the lowest version that buys instancing, so it survives a board with
less — and does nothing on macOS, where Metal decides. It runs AT IMPORT,
because the format is read once when the graphics context is made;
`test_the_surface_format_is_chosen_BEFORE_the_application` reads the six
files that build an application and fails if that import ever drifts below
the line that makes one. `OSMOSE_GL=desktop` opts out.

### How the probe missed it, which is the transferable part

**`probe_quick3d.py` asks the pixel question and the cost question in
SEPARATE RUNS, by design** — `--grab` forces `QSG_RENDER_LOOP=basic`, because
`grabWindow()` blocks the GUI thread on the render thread, and the timing
runs keep the threaded loop the panel itself uses. The probe says so, in as
many words, in this very document. The consequence nobody drew: **its pixel
judgement never once saw an instanced frame.** `--instanced` was only ever
timed, and timing a scene that draws one cylinder is a very fast scene.

**A COST THAT COMES BACK INDEPENDENT OF THE LOAD IS THE SIGNATURE OF A LOAD
THAT IS NOT BEING DRAWN.** 50 instances and 3,200 costing the same to a
hundredth of a millisecond is not a GPU being efficient, it is a GPU being
handed the same work twice. That reading was available on the day and the
flatness was celebrated instead.

The rule that follows: **ask the pixel question and the cost question of the
SAME configuration**, even when the harness makes that awkward — and
especially then, because the awkwardness is what separated them here.

### What it costs, measured properly

Both pieces, on the board, `throttled=0x0` at 1500 MHz throughout, 300 frames
a run, GLES, the real surface with the real 25-point patch:

| | frames | interval | fps | CPU ms/frame | colours |
|---|---:|---:|---:|---:|---:|
| molecule | 300 | 16.82 ms | **59.5** | 12.36 | 2,009 |
| chain | 300 | 16.86 ms | **59.3** | 12.86 | 1,937 |

...and the antialiasing is where the board's remaining headroom went. Same
runs, molecule then chain:

| `antialiasingMode` | fps | CPU ms/frame |
|---|---:|---:|
| `NoAA` | **59.5 / 59.7** | 12.0 / 13.3 |
| `SSAA` Low | 49.3 / — | 12.6 |
| `MSAA` Low (2x) | 41.2 / 53.6 | 13.1 / 13.6 |
| `MSAA` Medium (4x) | 34.8 / 32.5 | 13.6 / 15.4 |

**It is FILL-bound, not CPU-bound**: the CPU figure barely moves across four
rows while the frame rate halves. SSAA Low supersamples by 1.2 — 1.44× the
pixels — and costs a fifth of the frame rate, which says there is about 17%
of headroom at 1:1 and no more. The piece ships `NoAA`; judged at the panel's
own 1280x400 rather than on a crop, the silhouettes read clean.
**MSAA is the WORSE of the two trades on this GPU**, which is not the usual
answer and is worth knowing before somebody tries it.

**FOR SCALE, and it reframes the whole cost question:** `chladni`, a 2D piece
that has shipped for months, measures **39.1 fps and 29.7 ms of CPU a frame**
on the same board in the same session; `lissajous` is 59.6 fps at 19.7 ms.
Both 3D pieces are cheaper on CPU than either. Qt Quick 3D is not the
expensive thing here.

### And it was left running for three minutes

§5's *"nothing here ran for hours"* is still true, and is now less true by
three minutes: **11,000 frames of the molecule, 186 s, 59.1 fps, 11.36 ms of
CPU a frame.** The board went 66.7 → 71.5 °C and read `throttled=0x0` at the
end. That is the range the 2D pieces already live in. The dwell is 120 s and
the panel is on for as long as the instrument is, so an hours-long answer is
still unmeasured.

---

## 5. What this does NOT cover

- ~~**The development Mac has no Addons either**~~ — installed 2026-08-05, see
  §4a. The workflow is still blind, but because of the offscreen platform
  rather than because the wheel is missing.
- **The test suite would be blind too.** `tests/test_screensaver.py` puts
  every piece on screen and asserts pixels; a piece that cannot load on the
  machine running pytest either fails the suite or has to be excused from
  it, and an excused piece is one nobody checks. **Still true, and now
  measured**: it is not that the piece cannot load — it loads clean and draws
  nothing, which is worse, because every gate the suite uses to say a piece
  is on screen passes.
- **Nothing here ran for hours.** The longest run is 24 s. The screensaver's
  dwell is 120 s and the panel is on for as long as the instrument is, so
  thermal behaviour under a sustained 3D scene is unmeasured. The board sat
  at 62–72 °C across the sweep, which is the range the 2D pieces already
  live in, but that is not the same statement.
- **Nothing was deployed.** The panel app ran untouched throughout; every
  measurement is a separate process against the same X display, out of an
  isolated venv at `~/quick3d-probe/` that is not the app's.
- **One firmware, one Mesa, one Qt.** Qt 6.11.1, PySide6 6.11.1, Raspberry
  Pi OS Trixie, glibc 2.41, Python 3.14.3.

## How to re-run it

The app's venv does **not** have Addons and is not to be changed for this.
Build a separate one:

```bash
ssh synthpi.local      # or read CLAUDE.md's note about the DNS search domain
~/.pyenv/versions/3.14.3/bin/python3 -m venv ~/quick3d-probe/.venv
~/quick3d-probe/.venv/bin/python -m pip install \
    pyside6-essentials==6.11.1 pyside6-addons==6.11.1     # ~55 s, 250 MB down
```

Then, against the running panel's display — this opens a window OVER the
panel for the length of the run and leaves nothing behind:

```bash
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
P=~/quick3d-probe/.venv/bin/python; S=~/quick3d-probe/probe_quick3d.py
$P $S --report-only                                   # is it even installed
$P $S --frames 120 --rotate 270 --grab /tmp/q3d.png   # does it DRAW, turned
$P $S --frames 240 --rotate 270 --atoms 100           # what it costs
$P $S --frames 240 --rotate 270 --atoms 1600 --instanced
```

**`--grab` forces `QSG_RENDER_LOOP=basic` and says so**, because
`grabWindow()` blocks the GUI thread on the render thread. Ask the pixel
question and the cost question in separate runs.

**`~/quick3d-probe/` was LEFT IN PLACE on the Pi**, 659 MB, so the numbers
above can be re-checked without a 250 MB download. It is not on any import
path the app uses and nothing starts it. `rm -rf ~/quick3d-probe` is the
whole cleanup, and the four lines above rebuild it.

## The traps this cost

Both are about **Python on the render thread**, and neither is a fact about
Qt Quick 3D — the app does not do either, and the probe did.

1. **`frameSwapped` is emitted on the RENDER thread**, so a Python slot
   connected to it with no receiver object runs there. `app.quit()` from
   that slot deadlocked. `grabWindow()` from the GUI thread deadlocked
   against it — **with the GIL held, so a watchdog thread could not fire
   either**, which is why the first three attempts looked like a hang with
   no output rather than like an error. And the 3D scene alone wedged where
   the flat control survived the identical arrangement: the extra render
   pass a `View3D` costs is enough to turn contention into a wedge. The hook
   is `afterAnimating` now, which is the GUI thread.
2. **A Qt message handler runs on whichever thread logged**, so turning
   `qt.scenegraph.time.renderloop` on puts Python on the render thread three
   times a frame for the same reason. It is off unless `--qt-timing` asks.

And one about the records themselves: **Qt 6.11's threaded render loop emits
no `sync=/render=/swap=` summary line in that category at all.** The
`render mean 1.80 ms, swap 13.35 ms` figure quoted in `MoleculeSaver.qml` (removed 2026-09-25; git history)
cannot be reproduced with this Qt and must not be compared with anything the
probe prints.
