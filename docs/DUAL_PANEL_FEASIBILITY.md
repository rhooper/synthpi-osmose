# Two panels, one Pi — feasibility, 2026-08-06

**The question.** The owner asked whether the fix for "too much has to fit on
one 1280×400 strip" is a second panel rather than a redesign of the first —
clarified as **one more Waveshare 7.9" panel, on the SAME Raspberry Pi 4**,
not a second Pi and not a network-proxied companion (the MIDI proxy already
built 2026-08-05 could reach a second *device*; that is explicitly not what
was asked). Nobody has bought a second panel or touched the Pi for this.
Everything below is reasoned from this repository's own measured facts
(`docs/PI_SETUP.md`, `deploy/pi/install.sh`, `deploy/pi/session.sh`,
`osmose/qt/app.py`, `osmose/qt/registry.py`), from `docs/QUICK3D_FEASIBILITY.
md`'s own method for the parts that need a real board, and from public
Raspberry Pi 4 hardware facts where stated as such — never from a spec sheet
standing in for a measurement this project already knows how to take.

**The answer: buildable, with one real unknown and one real risk, neither of
which is where the owner's framing expected them.** The video path, the
process/window architecture, and the state model are all *more* settled than
"two windows on one Pi" sounds — this repository already solved the hard part
of the Qt question for a different reason. The two things that need the real
board are (1) whether two identical touchscreens can be told apart by X, and
(2) what two live Qt Quick scenes actually cost together, which nothing here
has ever measured because there has only ever been one.

---

## The verdict, in five lines

| | |
|---|---|
| Video: two heads, two panels | **Yes, cleanly.** The Pi 4's second micro-HDMI is idle today; at 400×1280 the bandwidth question does not arise, and this exact panel's EDID already autodetects with zero mode-forcing on the first head |
| Touch: a second input path | **Yes, physically — USB headroom is not close.** Telling the SECOND identical panel's touch device apart from the first, and pinning each to its own output, is unmeasured and the single real risk below |
| Qt/PySide6: one engine, two windows | **Not the hard part.** `registry.py` already solved multi-engine singleton binding for the TEST SUITE's sake; a second top-level `Window` on the SAME engine needs none of that machinery — every model is already shared for free |
| GPU/CPU: two live scenes | **Unmeasured, and it is the other real unknown.** `QUICK3D_FEASIBILITY.md`'s numbers are for ONE window; nothing here has run two |
| State model: one Engine, two views | **Sound as designed.** `Wiring`, `Engine`, and every singleton in `registry.Singletons` are plain Python objects with no window ever in scope — confirmed by reading, not assumed |

---

## 1. Video — two heads, and this exact panel already proved the easy path

The Pi 4's SoC (BCM2711) drives **two independent HDMI outputs** off one
VideoCore VI GPU — this is a public hardware fact, not something this
project measured, and it is the one respect in which a Pi 4 differs from
every Pi before it. Official Raspberry Pi documentation states dual-4K30 or
single-4K60 as the headline bandwidth figures; **400×1280@60 is a tiny
fraction of either budget**, so bandwidth is not a real question here at all
— it would only become one if the second output were asked to drive
something far larger.

**The panel's own EDID behaviour is the more interesting fact, and it is
already measured, not assumed.** `docs/PI_SETUP.md` records the Waveshare
7.9" as the **HDMI variant**, `card0-HDMI-A-1`, native mode **400×1280**,
detected over EDID with "no display configuration at all beyond stock
`display_auto_detect=1`". `deploy/pi/install.sh` confirms this operationally:
its output-detection loop (`for card in /sys/class/drm/card*-*/`) finds the
first `connected` DRM card and uses whatever mode it reports — **there is no
forced `video=HDMI-A-1:400x1280M@60` override anywhere in the actually
deployed configuration**, which is worth stating plainly because
`docs/PI_SETUP.md`'s own "Trixie Lite setup" section (§2, `cmdline.txt`)
*sketches* that override as a fallback for an eglfs approach the project did
not end up taking — the real, running system is X11, autodetecting.

So the owner's own caveat — "two 7.9" panels are likely non-standard EDID...
a real complication" — is *not* the risk it might look like, for the specific
case of buying a **second unit of the identical panel**. The first one's EDID
already resolves cleanly with zero hand-holding; there is no reason to expect
a second, identical unit's EDID to behave differently on the second HDMI
input of the same SoC. This is reasoned from what is already measured about
unit #1, not confirmed for unit #2 — **that confirmation needs the actual
second panel connected**, which is the honest boundary here.

**What changes in `install.sh`:** the output-detection loop currently
`break`s on the first connected card — with two connected, it would need to
enumerate both rather than pick one, and the two outputs need arranging with
`xrandr --output HDMI-1 ... --pos 0x0 --output HDMI-2 ... --pos <w>x0` (an
ordinary **extended-desktop RandR layout**, one X screen, two CRTCs) rather
than the more exotic and harder-to-drive "Zaphod mode" (genuinely separate X
screens, no window ever able to cross between them). RandR extended-desktop
is the standard approach for any dual-monitor X11 kiosk and is what Qt's
`Window.screen` property already expects — this is a config change, not new
engineering.

## 2. Touch — a second physical path, and where the real risk is

`docs/PI_SETUP.md` confirms touch on this panel is **genuine multitouch
protocol B over USB HID**, `WaveShare WaveShare` on `event0` — a second panel
needs its own USB HID touch controller, over its own USB connection, entirely
separate from the HDMI video path. That part is unambiguous and needs no new
mechanism: it is exactly the same kind of device the Pi already has one of.

**USB headroom is not close to a constraint.** Today's Pi 4 already carries
the Osmose over USB (per `osmose/wire/backend_usb.py`, class-compliant USB
MIDI — `CLAUDE.md`'s "USB MIDI to the synth") and the first panel's touch
controller, on a board with **four physical USB ports** (two USB 2, two USB
3) and headroom neither of those two devices comes close to saturating. A
second HID touch controller is a third low-bandwidth USB device. This is not
one of the load-bearing unknowns.

**The load-bearing unknown is telling the two touch devices apart.**
`deploy/pi/install.sh` writes exactly one `InputClass` stanza,
`MatchProduct "$TOUCH_PRODUCT"` (default `"WaveShare"`), because there has
only ever been one touchscreen to match. **Two identical panels report the
same USB product string** — that is what "identical panel" means at the
`xinput`/libinput level — so a second `MatchProduct "WaveShare"` class either
matches both devices ambiguously or (with `MatchOutput` added to each) relies
on `xinput`/libinput resolving which physical device is which, which the
product string alone cannot do. `docs/PI_SETUP.md` already flags this exact
class of fragility for the ONE touch device that exists today: *"Match the
device by path only after pinning it with a udev rule — `event0` is not
stable across reboots or USB re-enumeration."* With two identical devices,
that pinning stops being a nicety and becomes load-bearing — the two panels'
touch inputs must be distinguished by **USB port topology** (a udev rule
keyed on `ATTRS{devpath}` or the equivalent stable-by-path symlink under
`/dev/input/by-path/`), and each `InputClass` then needs a `MatchOutput`
naming the RandR output it belongs to. This is well-trodden ground for
dual-monitor point-of-sale kiosks — it is not a research problem — but it is
genuinely new work in this tree, and it is the one thing on this whole list
that plausibly does not work on the first attempt. **This is the single
biggest unresolved risk in Part 1.**

## 3. X11/lightdm — an ordinary two-head layout, not a rewrite

The current `xorg.conf.d` setup (`98-osmose-rotate.conf`,
`99-osmose-touch.conf`, `10-osmose-blanking.conf`) already states, in its own
comments, exactly why **`Option "Rotate"` must never come back**: it forces
the modesetting driver onto a shadow framebuffer with page flipping disabled,
which read as tearing on this panel. That reasoning is unchanged and does not
compound with a second output — the whole point of rotating in Qt rather than
in X (`session.sh`'s `--rotate 270`, applied as a GPU transform during
drawing) is that **X never rotates anything, on one head or two**. A second,
independently-rotated output is not a new class of risk; it is the same
non-rotating X configuration, twice, with each window doing its own Qt-side
turn. If the two panels are ever mounted at different physical orientations,
`Ui.rotation` (`osmose/qt/models/ui.py`) is currently **one global property**
applied to whichever window's root item reads it — that would need to become
two values, one per window, which is a small, well-understood change and not
an architectural one, since nothing else in the model layer depends on there
being exactly one rotation.

The DPMS/blanking stanza (`10-osmose-blanking.conf`) is server-wide already
and needs no change for a second output. lightdm itself launches ONE session
(`osmose.desktop` → `session.sh`) regardless of how many screens that session
opens windows on — nothing here is per-display.

## 4. Qt/PySide6 — not the hard part, and this repo already proved why

This is where the owner's own framing of the question ("would this need a
second `QQmlEngine`, which the singleton-registration traps suggest is a
materially bigger lift") turns out to be answerable cleanly, and the answer
is **no, and the reason is already built.**

Two Qt rules are true and both are already respected in `osmose/qt/
registry.py`:

- **A QML type must be registered before the first `QQmlEngine` in the
  process** — `_install_types()` runs at import, so this is satisfied the
  moment `osmose.qt.app` is imported, regardless of how many engines or
  windows follow.
- **`qmlRegisterSingletonInstance` binds an instance to one engine** —
  which is why `registry.py` uses `qmlRegisterSingletonType` with a
  per-engine **callback** instead: the callback fires once per engine,
  during that engine's `load()`, and hands back the SAME Python instance
  every time (`attach()` keeps it keyed by `id(engine)`; `CppOwnership` is
  forced so the engine cannot delete it).

**That second mechanism was built for the test suite** — several hundred
tests each build a fresh `Shell`, and each needs its own engine bound to the
SAME kind of `Ui`/`Matrix`/`Device` objects without the second engine getting
a null pointer. It is *already* the multi-engine-safe design. But a second
panel does not need a second engine at all: **`QQmlApplicationEngine.load()`
loads one QML document, and that document can declare more than one
top-level `Window`** — a completely ordinary Qt Quick pattern (this is how
transient dialogs and multi-monitor apps are built generically), needing a
second `Window {}` with its own `screen: Qt.application.screens[1]`,
`x`/`y`, and `visible: true`, as a sibling to the first. Every singleton
`registry.attach()` bound to that ONE engine is automatically visible to
BOTH windows — `Matrix`, `Device`, `CurrentPreset`, all of it — with **zero
additional registration work**, because the callback already returns the
same instance regardless of which window's binding asks for it.

The one code-level adjustment this surfaces: `build_qml()` (`osmose/qt/
app.py`) currently does `roots = shell.qml.rootObjects(); shell.window =
roots[0]`, taking exactly one root object and discarding the rest. With two
top-level `Window`s in `Main.qml`, `rootObjects()` would return both, and
`Shell.window` (singular, held for the reason its own docstring gives — a
`QQmlApplicationEngine`'s root objects have no QObject parent, so the
Python wrapper owns them and a dropped reference destroys the window) would
need to become two held references, not one. That is a small, mechanical
change to a dataclass and a handful of call sites, not a redesign.

**What does need duplicating, and is genuinely per-window rather than
per-engine:** `CursorPolicy` is explicitly scoped to one `self._window`
(`osmose/qt/cursor.py`) and would need a second instance. `IdlePolicy`
installs its event filter on `QGuiApplication.instance()` (`osmose/qt/
idle.py`), which is already window-agnostic and catches touches on either
panel for free — but that raises a **design** question, not a technical one:
does either panel being touched count as "the appliance is not idle" for
both, or does each panel idle independently? (See Part 2.) Neither of these
is a blocker; both are small, and both were only findable by reading the
actual files rather than guessing from the trap list.

## 5. GPU/CPU cost — the genuinely unmeasured half

`docs/QUICK3D_FEASIBILITY.md` measured this Pi 4's V3D and CPU budget
exhaustively — but **every number in that document is for one window.** The
2D-control baseline it gives for scale (`chladni`: 39.1 fps, 29.7 ms of CPU a
frame; `lissajous`: 59.6 fps, 19.7 ms) already shows that an *animated* Qt
Quick scene on this board is not free — it is a meaningful slice of a 16.7 ms
frame budget on its own, on hardware sharing one V3D core and four CPU cores
between everything the OS is doing. Two live `QQuickWindow`s, each with its
own render thread and its own scene graph, are not "the same cost twice
because nothing new is being drawn" — Qt only skips a repaint for a window
whose scene genuinely has not changed, so **the real cost depends entirely on
how animated each panel's content is**, exactly the same "ask the pixel
question and the cost question of the same configuration" discipline
`QUICK3D_FEASIBILITY.md` §4b had to relearn the hard way after being wrong
about instancing. A quiet, mostly-static second panel (say, a metering/
readout view with few live bindings) costs little beyond its own vsync
bookkeeping; two panels both running continuously-animated content (macro
glow, VU-style meters, the screensavers) is a real, additive CPU/GPU cost
this project has never had reason to measure, because it has only ever had
one screen to put anything on.

**This is the second load-bearing unknown**, alongside touch identification
in §2, and the two together are what "genuinely uncertain without hardware"
means for this proposal. The right measurement, when a second panel exists,
is the same one `QUICK3D_FEASIBILITY.md` already knows how to take: two
processes' worth of content on one board, `throttled=0x0` confirmed, CPU
ms/frame per thread, swept from "both panels idle" to "both panels animating
something," with the pixel question and the cost question asked of the exact
same configuration.

## 6. One MIDI connection, one Engine, two windows — confirmed sound by reading

The concern behind this question — is there a hidden "one window" assumption
somewhere in the state layer — does not hold up. `registry.Singletons` (the
one dataclass every model lives in: `Ui`, `ViewState`, `Params`, `Device`,
`Transport`, `Matrix`, `Voices`, `Log`, `Wire`, `Stash`, `Remote`, `Looper`,
`CurrentPreset`, `Library`, `Stale`) is built **once**, by `registry.build()`,
entirely independently of any QML engine or window — `build()`'s own
docstring is explicit: *"No Qt engine and no instrument required."* `Wiring`
(`osmose/qt/wiring.py`), which is what actually pumps `Engine` state into
those models, holds no reference to a window at all — the only "window" it
mentions is the matrix grid's own scroll position, an unrelated use of the
word. `Engine` itself (`osmose/core/engine.py`) is built from ONE `Router`
over ONE MIDI connection, and nothing in `build_shell()` constructs more than
one of it regardless of how many `Window`s the QML side ends up declaring.

So: one `Engine`, one `Router`, one USB connection to the instrument, one set
of singleton models — and two windows would simply be two independent QML
view trees reading the same Python objects, which is exactly the shape
`registry.py`'s per-engine callback was already built to support (§4). No
model in this codebase assumes "there is exactly one window somewhere
watching me." The two per-window exceptions found by reading (`CursorPolicy`,
and the *design* question inside `IdlePolicy`) are noted in §4 and are not
counter-examples to this — they are host/window-management concerns, not
state-model ones.

## 7. Power and physical — briefly, and honestly out of scope of measurement

Not this document's focus, and not measured against real hardware, but not
silently absent either: a second Waveshare 7.9" HDMI panel is, going by this
same panel class, very likely **separately powered** (its own 5V input, not
drawn off the Pi's own USB bus) — worth confirming against the actual unit's
manual before assuming it is free on the Pi's own power budget. Beyond that,
a second panel means a second HDMI cable run, a second USB cable run, a
second mounting point, and a decision about physical arrangement (side by
side facing the player, or one facing the player and one facing whoever is
adjusting something) that has real consequences for §2's rotation and output
layout — this document takes no position on where the second panel physically
goes, only on what driving it would cost.

---

## What this does not cover

- **No second panel has been bought.** Every figure above that says
  "measured" is measured about the ONE panel and ONE Pi 4 this project
  already has; every figure about a second panel is reasoned from that, not
  confirmed against it.
- **Touch-device disambiguation (§2) is asserted as standard practice, not
  tried in this tree.** The udev-by-path pattern is well documented
  elsewhere; nobody has written the second `InputClass` stanza or tested
  that two identical `WaveShare WaveShare` HID devices actually expose
  distinguishable `by-path` symlinks on this board.
- **No two-window cost sweep exists (§5).** `QUICK3D_FEASIBILITY.md`'s method
  is the right one to reuse; nobody has run it with two windows.
- **Nothing about audio, MIDI routing to a second surface's controls, or
  whether both panels need identical MIDI reach was asked or answered here**
  — Part 1 is "can the Pi physically and architecturally drive two panels,"
  not "should every control be reachable from either one."
- **The rotation-per-window change (§3), the `Shell.window` → plural change
  (§4), and the second `CursorPolicy` (§4) are none of them built** — each is
  assessed as small and mechanical, not verified by writing the code.

---

## Part 2 — a first-cut content split

**The constraint that makes this worth doing at all, restated plainly:** the
current single strip already carries nine tabs (PRESETS, MATRIX, FX, EQ,
Output, Assign, Playing, Arp, Seq) plus two full-screen destinations
(`DeviceView`, `InfoView`, itself four tabs — DIAGNOSTICS, PRESET, CONFIG,
FORMULAS) reached from outside the strip, and CLAUDE.md already records the
tab strip's own `Theme.tabMinWidth` floor going unenforced at nine tabs
(~87.2px against an 88px floor) as "a considered acceptance" — i.e., the
first panel is already past comfortable, before counting the modular-matrix
prototype, the radial sketch, or the standalone formula editor, none of
which have a stable home yet.

### The split: PLAY and BUILD, not "editing vs. performance" as a slogan

**Panel A (the one facing the player, unchanged in spirit from today):**
PRESETS, Playing, Arp, Seq, and the header (FAULT/SCAN/REMOTE/READING). This
is the panel a hand reaches for *while sound is happening* — picking a
preset, the arpeggiator, the sequencer/looper controls, and glanceable status.
Nothing on this panel requires a second look to understand; it is the surface
that has to answer instantly.

**Panel B (a workbench, not a second copy of the first):** FX, EQ, Output,
Assign, MATRIX (`points`), and `InfoView`'s four tabs (DIAGNOSTICS, PRESET,
CONFIG, FORMULAS) — everything that is *inspection or configuration under no
time pressure*: dialling in an effects chain, reading the patch as a graph,
editing a formula, watching the wire. This is also where the modular-matrix
prototype and (should it ever leave "medium priority rethink") the radial
patchbay belong — both are explicitly deep-inspection tools, not
performance controls, and both are exactly the kind of content this session
found does not fit comfortably alongside nine tabs' worth of live playing
controls.

**Why this split and not "editing tab vs. performance tab" as an abstract
rule:** it is drawn from what each existing page actually *asks of a
player's attention*, not from a guess at a genre. Playing/Arp/Seq change
while notes are sounding and have to be legible at a glance; FX/EQ/Output/
Assign and the whole of MATRIX/InfoView are things dialled in while thinking,
not while playing — and this is exactly the same distinction `CurrentPreset`
and `Dump.substantive` already draw in the wire protocol between what a
recall must apply instantly and what a background dump fills in later. Two
physical panels means this distinction, which the codebase already lives by
internally, can finally be *drawn on screen* rather than merged into one
strip that has to serve both.

### DeviceView

Stays reachable from **either** panel — "what is this session talking to" is
a question that can be asked from the performance side (is the instrument
even connected?) as readily as the workbench side (which screensaver, which
firmware). It is cheap: `DeviceMenu`'s content is a modal, not a live scene,
and duplicating its *entry point* on both panels costs nothing architecturally
— `ViewState.deviceOpen` is one boolean either window's tap handler can set.

### The header's four badges — mirrored, not independently computed

**FAULT, SCAN, REMOTE, READING are ONE source of truth, mirrored onto two
headers, not two independent notions.** `Device`, `Log`, `Remote` and the
scan/reading state already live in the single shared `registry.Singletons`
(§6) — there is exactly one `Device.saverAllowed`, one `Remote` claim state,
one fault flash timer (`models/eventlog.py`'s `Log.poll`). Two headers simply
means **two `Header.qml` instances bound to the same singletons**, each
running the identical priority logic CLAUDE.md already states (FAULT
outranks SCAN outranks REMOTE outranks READING) against the same underlying
state. This falls out of §6's finding for free: nothing in the model layer
needs duplicating, only the QML that draws it. The one thing to decide, not
resolve here: whether BOTH headers show the badge simultaneously (redundant
but simple, and arguably correct — a fault is a fault regardless of which
panel someone happens to be looking at) or only the panel that "owns" the
relevant concern shows it (FAULT wherever the error surfaced, REMOTE only on
whichever panel a remote client would touch). The simple answer — mirror
everything, always — is recommended: a fault flash that only sometimes
appears depending on which panel you're looking at is a worse trap than
mild redundancy, and it costs no new state.

### Does this resolve the tensions the review flagged?

The review (relayed in this session, not itself a file in this repository)
flagged FAULT/REMOTE/READING having nowhere to live once a page hides its
chrome, and a corner-pill/CLEAR collision — both symptoms of one strip
carrying too many concerns that each want a corner of it.

**Partially resolves, and it is worth being exact about which part.** The
badge-collision problem (§ "FOUR THINGS NOW WANT THE HEADER'S ONE SLOT" in
CLAUDE.md) is **not** solved by a second panel — it is the SAME header,
mirrored, still with one slot, still needing the same FAULT > SCAN > REMOTE
> READING priority order CLAUDE.md already settled. A second panel does not
give that logic anywhere new to put four things; it gives the *rest of the
surface* more room, which indirectly helps by taking pressure off pages that
currently hide chrome (like `MatrixPage.qml` hiding `macroBay`/`presetPanel`
to claim their 190px) — a workbench panel with a page to itself does not need
to fight the header or the macro bay for space the way a ninth tab does. But
the header's OWN four-way collision is a fixed cost independent of how many
panels exist, because it lives in ONE 52px strip's worth of design regardless
of screen count.

**The corner-pill/CLEAR collision is a layout-budget problem on ONE page**
(a picker or a modal running out of room for a status pill and a CLEAR
affordance in the same corner) and a second panel does not touch it at all
— it is not a chrome-hiding problem, it is a within-page space problem, and
moving that page to a panel with no header sharing its space does not
change the page's own internal layout. **This is a new, cleaner canvas for a
follow-on layout pass, not a fix delivered by the existence of the second
panel.**

**What a second panel genuinely does fix, plainly stated:** it removes the
single biggest external pressure that pushed pages toward hiding chrome in
the first place — nine tabs and four InfoView tabs competing for one strip's
worth of room. `MatrixPage.qml`'s own header comment already states the
reasoning precisely: it hides `macroBay`/`presetPanel` because "a page
cannot borrow [the old modal's] trick" of sitting behind a dimmed layer that
still occupies 190px. Splitting the content in half so each panel carries
roughly five destinations instead of thirteen is a genuine reduction in that
pressure — not a redesign of any one page's internal layout, but a reduction
in how many pages are forced to make that trade at all.

### What this does not attempt

No detailed UI is designed here, per the brief — no mockup of either panel's
own layout, no answer to whether the second panel is landscape or portrait,
side-facing or player-facing, and no decision about the modular-matrix
redesign's own "2-3U rack row" direction beyond noting it belongs on the
workbench panel wherever it lands. Those are follow-on design work if this
proceeds, and none of them are blocked by anything in Part 1 — the technical
answer does not depend on which page goes where.

---

## The verdict, restated

**Buildable, with real caveats — not "buildable" unconditionally and not
"genuinely uncertain" across the board.** The parts of this question that
sound hardest from the outside (a second `QQmlApplicationEngine`, singleton
registration order, two live windows sharing one state model) are the parts
this repository already has the machinery for, built for an unrelated
reason (the test suite). The parts that sound like formalities (two
identical touchscreens, two live scenes' combined GPU/CPU cost) are the
genuine unknowns, because nothing here has ever needed a second panel to
find out. Buy the second panel, wire it up with an ordinary RandR
extended-desktop layout, and the two questions worth spending the first
afternoon on are: does `udev`-by-path actually distinguish two identical
`WaveShare WaveShare` HID devices on this board, and what does
`QUICK3D_FEASIBILITY.md`'s own measurement method say about two windows
instead of one.
