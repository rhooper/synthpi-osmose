# synthpi-osmose — Touch control surface for the Expressive E Osmose

> **Superseded — kept for the reasoning.** This is the plan as it stood on
> 2026-07-27, and its central technology choice did not survive contact with the
> hardware. The stack described below — FastAPI, uvicorn, a vanilla JS/Canvas
> frontend over a WebSocket, a Chromium kiosk — was never built. What shipped is
> the thing this document names as the escape hatch: PySide6 and QML, running as
> the whole X session.
>
> It is kept because it records *why*, and because one of its claims came true
> and is load-bearing. The driver layer was designed to be reusable under a
> different UI unchanged, and it was: `osmose_ui/device/` and `osmose_ui/midi/`
> still import no toolkit at all, and the boundary this document drew — Osmose
> semantics on one side, transports on the other, HTTP on neither — is the
> boundary the surface is written against today.
>
> For the decision as it stands now, including why the web-kiosk approach was
> re-examined and rejected a second time and on what grounds, see
> `docs/superpowers/specs/archive/2026-07-31-v2-architecture-design.md`. For what the
> system actually does, see `docs/THEORY_OF_OPERATION.md`.

## Context

The Osmose's front panel is a four-encoder + menu-tree interface. Reaching a macro or an FX
parameter mid-performance costs several button presses. We want a touch surface that sits on
top of the synth, beside the knob UI, giving one-tap access to Macros, Global FX, EQ, Comp/Drive,
Voice, Assign and Playing — as far as MIDI allows.

Target hardware is already in hand: a **Raspberry Pi 4** driving a **Waveshare 7.9" 1280×400**
panoramic panel (already configured and rotated on the Pi), talking to the Osmose over USB MIDI,
with GPIO serial MIDI as a second transport. Development happens on a Mac; the Pi is the
deployment target.

`/Users/rhooper/Devel/synth/synthpi-osmose/` is currently empty. This is greenfield.

---

## What research established

**The protocol is published, not secret.** `HakenMidi.h` — *"Haken Audio Midi Protocol by Lippold
Haken, (C) Copyright 1999-2026. These definitions are used by the Haken Editor, as well as
third-party EaganMatrix Overlays."* — ships verbatim in the MIT-licensed
[Paul-Dempsey/pachde-CHEM](https://github.com/Paul-Dempsey/pachde-CHEM) at `src/em/HakenMidi.h`
(1,852 lines). Every constant below was read out of that header directly, not inferred.

> *[Correction, 2026-08-10 and again 2026-09-28: "ships verbatim in the MIT-licensed pachde-CHEM"
> is true of the bundling and not of the header's licence — it carries no grant. See
> `docs/OSMOSE_MIDI_PROTOCOL.md` § Licensing of `HakenMidi.h`. Left in place above because this is
> a dated snapshot.]*

**There is no SysEx anywhere in the EaganMatrix protocol.** The header annotates
`SysEx = 0xF0` as *"sysex for old Preset files: now use sData"*. Bulk data rides on **channel-16
polyphonic key pressure (`0xAF`), repurposed as `sData`** — two 7-bit bytes per message —
with `ccStream` (CC 56, ch16) selecting which stream. This is a completely different engineering
shape from the Opcode 128X work next door: a CC/stream state machine, not a SysEx codec.

**Three tiers of reachability**, and the plan is built around this distinction:

| Tier | Meaning | Contents |
|---|---|---|
| **A — Documented** | Expressive E publishes it; ships in v1 with no probing | Macros 1–6, Global FX 1–4 + mix, EQ, pregain/postgain, comp mix, sustain/sostenuto, preset recall |
| **B — In the header, unverified on Osmose** | Defined in `HakenMidi.h`, must be confirmed on hardware | Comp threshold/attack/ratio, comp-vs-drive switch, FX algorithm, bend range, pedal assign, recirc dials 5–6, extended macros |
| **C — Unreachable** | Expressive E *mainboard* features the Haken protocol cannot address | Arpeggiator, sensitivity menus, pressure glide, global settings |

### Tier A — verified CC map (all on **channel 1**, to **USB Port 2 "Osmose Haken"**)

| Parameter | CC | Header symbol |
|---|---|---|
| Macro i–vi | 12–17 | `ccI..ccVI` |
| Postgain | 18 | `ccPost` |
| Recirculator (Global FX) dial 1–4 | 20–23 | `ccReci1..ccReci4` |
| Global FX mix | 24 | `ccReciMix` |
| Pregain | 26 | `ccPre` |
| Sustain / Sostenuto 1 / Sostenuto 2 | 64 / 66 / 69 | — |
| EQ tilt / frequency / mix | 83 / 84 / 85 | `ccEqTilt`, `ccEqFreq`, `ccEqMix` |
| Compressor mix | 93 | `ccCoThMix` |

Preset recall: `CC 0` (bank) + Program Change on **ch1** to Port 2. Banks 0–29 are playlists
(30 × 128 slots), 30–34 are factory (529 presets), 34 also carries Expansion 01.
Note Expressive E's ch1 differs from the header's ch2/ch16 — the Osmose mainboard adds a
translation layer, and pachde-CHEM branches on this via its `osmose_target` flag.

### Tier B — the ch16 configuration space (probe targets)

Access pattern: `ch16 CC56 = <stream>` then `0xAF` pairs of `(id, value)`.

| Target | Address | Header symbol |
|---|---|---|
| Comp vs Drive switch | stream 20, id 16 (0=compressor, 1=masterTanh) | `idCompOpt` |
| FX algorithm select | stream 20, id 62 | `ReciType` |
| FX disable | stream 20, id 15 | `RecircDisab` |
| **Voice** — bend range | stream 20, id 40 | `idBendRange` |
| **Assign** — pedal 1 / pedal 2 | stream 20, ids 52 / 53 | `Pedal1`, `Pedal2` |
| Auto-emit config on any change | stream 20, id 59 | `idCfgOut` |
| Comp threshold / attack / ratio | CC 90 / 91 / 92 ch1 | `ccThrDrv`, `ccAtkCut`, `ccRatMkp` |
| Recirc dials 5–6 | CC 95 / 96 ch1 | `ccReci5`, `ccReci6` |
| Extended macros m7–m90 | CC 40–63 / 102–119, bank chosen by preceding LSB CC 86 or CC 97 | `ccFracIM48`, `ccFracM49M90` |
| Full config dump | `ch16 CC109 = 16` | `ccTask` = `configToMidi` |

`ccCoThMix = 93` is annotated *"Compressor Mix / Master tanh Mix"* and `ccThrDrv = 90` as
*"Compressor Thresh / Master tanh Drive"* — so **drive amt and drive mix share CC 90 and CC 93
with their compressor counterparts**, switched by `idCompOpt`. That resolves a gap Expressive E's
docs leave open.

Adversarial verification refuted two tempting assumptions, both now excluded:
- **CC 27 (Attenuation) does not work on Osmose.** pachde-CHEM's `doc/core.md` states volume uses
  *"Attenuation on Haken devices, and Post level on an Osmose."* Use CC 18.
- **CC 19 (AES input level) is inapplicable** — the Osmose has no audio input.
- CC 90/91/92 are *absent* from Expressive E's whitelist while CC 93 from the same block is
  present. Selective omission within one contiguous block is a warning sign. **Probe, don't assume.**

### Constraints that shape the architecture

- **The UI is open-loop by default.** Expressive E: *"There is no full bidirectional synchronization
  between Osmose and Haken Editor. It is expected that the user interface of Osmose will not update
  when changing macros via the Haken Editor."* Front-panel encoders emit no CC; the device sends no
  Program Change on preset load. The UI is authoritative for what it sent.
- **Readback requires a manual device setting**: `global > midi i/o > usb haken mode` must be
  `2/3 note & matrix`. It defaults to `3/3 disabled`. Phase 0 determines whether a config dump
  actually arrives on Osmose.
- **The Osmose is "heartless"** — it never answers the `ccEditor` (CC 116) → `ccEditorReply`
  (CC 118) handshake, so pachde-CHEM skips the heartbeat for it. Don't build liveness on it.
- **Never echo CC 117 back to the Osmose.** It is the DSP ping; the Osmose auto-disables
  `haken local control` when it sees CC 117 arrive on Port 2. Any future thru/router path must
  filter it, along with all of channels 15 and 16.
- **Do not plan to enumerate the 2048-preset browser live.** Firmware 2.0 moved presets to the
  Osmose mainboard, out of Haken protocol reach; pachde-CHEM warns a full scan *"can take nearly
  an hour on Osmose."* Preset names come from a local database instead.
- **Use USB for the Osmose.** Its MPE+ stream is far too dense for a 31250-baud DIN link. GPIO
  serial MIDI is for other gear and for the `din mode = 2/5 dsp in` alternate path.

---

## Approach

**Stack: Python 3 + FastAPI + uvicorn, vanilla JS/Canvas frontend over WebSocket, Chromium kiosk.**

This mirrors the proven `patchbay_v2/` shape (driver package / web layer / WebSocket telemetry)
while replacing thread-and-queue broadcast with a single asyncio loop that owns MIDI I/O, touch
coalescing, and WS fan-out. It also means **a 1280×400 browser window on the Mac is a pixel-exact
preview of the panel** — a real dev loop with no deployment step. Bonus: the surface is reachable
from a phone or tablet on the same network.

Honest costs, accepted: Chromium adds ~2–4 frames (33–66 ms) of touch-to-MIDI latency — invisible
for macro sweeps and filter morphs, and this surface triggers no notes. Kiosk startup is ~15–25 s
and ~350 MB RSS versus ~3 s / ~60 MB for a Qt eglfs app. If it ever needs to feel like an
appliance on power-up, PySide6 + QML on eglfs is the escape hatch, and the driver layer is
designed to be reusable under it unchanged.

### The central design idea: the parameter map is data, not code

`osmose_ui/params/osmose.yaml` is the single source of truth. One entry per control:

```yaml
- id: macro_1
  label: Macro 1          # overridden per-preset when a name DB is available
  page: macros
  widget: fader
  tier: A                 # A=documented, B=probe-gated, C=unreachable
  midi: { transport: haken, channel: 1, kind: cc, cc: 12 }
  range: [0, 127]
  default: 64

- id: comp_opt
  label: Output stage
  page: comp
  widget: segmented
  tier: B
  midi: { transport: haken, channel: 16, kind: poke, stream: 20, poke_id: 16 }
  options: [compressor, drive]
```

Adding or relabelling a parameter is a YAML edit — no Python, no JS. The backend builds its
dispatch table from it and the frontend renders pages from the same schema served over
`/api/schema`. `tier: B` entries render only when Phase 0 confirmed them, driven by a
`probe_results.yaml` the prober writes. This is the main lever on the stated "ease of
modification" requirement.

### Module layout

```
synthpi-osmose/
├── README.md, CLAUDE.md, pyproject.toml, requirements.txt
├── docs/
│   ├── OSMOSE_MIDI_PROTOCOL.md      # our verified map (Phase 0 output)
│   ├── DEFERRED.md                  # designed-but-not-built features
│   └── superpowers/specs/2026-07-27-osmose-touch-ui-design.md
├── osmose_ui/
│   ├── app.py                       # FastAPI: routes, /ws, lifespan
│   ├── settings.py
│   ├── midi/
│   │   ├── ports.py                 # open-by-NAME, hotplug poll, reconnect
│   │   ├── backend_usb.py           # mido + python-rtmidi
│   │   ├── backend_serial.py        # pyserial @38400 + mido.Parser
│   │   ├── router.py                # transport-agnostic send/recv
│   │   └── haken.py                 # ch16 codec: ccStream/sData/poke/ccTask
│   ├── device/
│   │   ├── osmose.py                # high-level driver: set_param(id, value)
│   │   └── state.py                 # authoritative model + change events
│   ├── params/osmose.yaml
│   ├── static/{app.js,widgets.js,style.css}
│   └── templates/index.html
├── scripts/
│   ├── sniff_midi.py                # decode both Osmose ports, incl. ch16 streams
│   ├── probe_params.py              # Tier-B prober
│   └── install_kiosk.sh
└── tests/
```

The key boundary: `device/osmose.py` knows Osmose semantics and nothing about HTTP;
`midi/router.py` knows transports and nothing about Osmose. Either can be tested alone,
and the driver survives a future toolkit swap.

### Layout (approved)

Macro ribbon always live across the top third; bottom two-thirds swaps by tab.
Budget for 1280×400: ~48 px header (preset name + tab strip + gear), ~170 px macro ribbon
(6 faders), ~180 px detail pane. Touch targets ≥ 60 px.

### MIDI transports

Both USB and GPIO serial expose the same interface from day one, selected by config.

- **USB**: `mido` + `python-rtmidi`. Match ports by **name**, never index — indices shift on
  re-enumeration. Osmose enumerates as two ports; "Osmose Haken" (Port 2) is the sound engine.
- **Serial**: `dtoverlay=midi-uart0` in `/boot/firmware/config.txt` installs a fake UART clock
  scaled by 38400/31250, so **opening at 38400 puts exactly 31250 on the wire**. Also needs
  `enable_uart=1`, serial console off, and `dtoverlay=disable-bt` on the Pi 4 (Bluetooth owns
  `ttyAMA0`; always use PL011, never the mini-UART). Then `pyserial` + `mido.Parser` — ~30 lines,
  in-process, no `ttymidi` daemon. Circuit: H11L1 opto in (not 6N138 — out of spec at 3.3 V),
  CA-033 33 Ω/10 Ω output stage, TRS Type A.
- **Hotplug**: RtMidi has no notification API; poll `get_ports()` at 1–2 Hz and diff.

### Touch handling rules (non-negotiable for a good feel)

Pointer Events with `setPointerCapture()`, `touch-action: none`, one `<canvas>` driven by one
`requestAnimationFrame` loop, no per-`pointermove` DOM work. **Coalesce to one MIDI message per
parameter per frame** — raw pointermove is 60–120/s per finger and will flood the Osmose.

---

## Build sequence

**Step 0 — Repo scaffold (do this first).** `synthpi-osmose/` is an empty directory with no git,
which is why the Ultraplan cloud hand-off could not launch. Initialize a **local-only** repo —
no GitHub remote, by your decision — and make one initial commit containing:

- `README.md` — project overview, hardware target, run instructions
- `.gitignore` — Python/venv/`.worktrees/`
- `CLAUDE.md` — the verified Haken protocol facts, so future sessions don't re-research them
- `docs/superpowers/specs/archive/2026-07-27-osmose-touch-ui-design.md` — this design doc, in-repo
- `docs/OSMOSE_MIDI_PROTOCOL.md` — the CC map and ch16 stream/poke addressing read out of
  `HakenMidi.h`, clearly marked **unverified on Osmose hardware pending Phase 0**
- `docs/DEFERRED.md` — the five designed-but-not-built features
- Package skeleton: `osmose_ui/{midi,device,params,static,templates}/`, `scripts/`,
  `tests/` with placeholder `__init__.py` files

Note: with no remote, a retried Ultraplan hand-off may still fail if the cloud agent needs to
push a branch. If it does, the fallback is to iterate on the plan in this session.

Thereafter: work in a git worktree per phase; commit each logical change; update `CLAUDE.md`
as facts land.

**Phase 0 — Protocol truth (Mac + Osmose over USB).** Highest-value work, and it gates Tier B.
- `scripts/sniff_midi.py`: open both Osmose ports, decode and log everything, with a
  ch16 decoder for `ccStream`/`sData` pairs and `ccTask`.
- `scripts/probe_params.py`: send each Tier-B candidate, record what returns.
- Answer, on hardware: exact port names; does `ch16 CC109=16` (`configToMidi`) dump anything on
  Osmose; do CC 90/91/92 work; do stream-20 pokes for `idCompOpt`/`ReciType`/`idBendRange`/
  `Pedal1`/`Pedal2` take effect; does CC 117 appear; does `idCfgOut` survive.
- Also run `evtest` on the Waveshare panel and measure raw drag latency **before** blaming any
  toolkit. Some Goodix-controller Waveshare panels ship firmware-level 5-stage moving-average
  smoothing that adds ~300 ms of drag lag — a kernel-level defect no GUI framework can fix.
- Output: `docs/OSMOSE_MIDI_PROTOCOL.md` + `probe_results.yaml`.

**Phase 1 — MIDI layer + device driver, headless.** Port manager, both transports, the YAML map,
`osmose.py`. Verified by changing a macro from a CLI and hearing it.

**Phase 2 — App shell + macro ribbon.** FastAPI, `/api/schema`, `/ws`, canvas fader widget,
macros page rendering from YAML at 1280×400 in a Mac browser window.

**Phase 3 — v1 pages.** Global FX (7 algorithms with correct per-algorithm parameter labels),
EQ, pregain/postgain, comp mix. **This completes the agreed v1 scope.**

**Phase 4 — Pi deployment.** systemd unit for uvicorn, Chromium kiosk autostart under labwc
(`--kiosk --ozone-platform=wayland --noerrdialogs --disable-infobars --no-first-run
--password-store=basic`), boot-to-surface verification. `scripts/install_kiosk.sh`.

**Phase 5 — GPIO serial MIDI bring-up.** Wire the opto/output stage, apply the overlay, verify
31250 on the wire, exercise the serial backend end to end.

**Deferred — recorded in `docs/DEFERRED.md`, designed but not built.** Per your instruction these
are documented now so they can be picked up at will:
1. **Preset / playlist recall** — `CC 0` + PC on ch1 to Port 2. Playlists (banks 0–29) are the
   ergonomic target since you control their contents. Needs a local name DB; note the off-by-one
   trap (device UI displays banks/programs 1–128, the wire is 0–127).
2. **MIDI clock master + tap tempo** — the Osmose cannot send its own clock but can receive it
   (`ext clock source`). Since the arpeggiator has no CCs at all, being its clock source is the
   only real handle this UI has on the Playing menu.
3. **Tier-B pages** (comp/drive amounts, output-stage switch, voice bend range, assign slots),
   gated on Phase 0 results.
4. **Info tab** — a read-only view of Tier-C parameters (arpeggiator, sensitivity, pressure glide)
   explaining they are device-only, with layout adjusted to surface whichever turn out to matter.
5. **MIDI thru / router mode** — must filter CC 117 and channels 15–16.

---

## Verification

- **Phase 0**: `python3 scripts/sniff_midi.py` shows decoded traffic from both Osmose ports;
  `probe_params.py` produces a `probe_results.yaml` with a pass/fail per Tier-B candidate.
- **Unit**: `pytest tests/` — YAML schema validation, the ch16 `sData` codec round-trips
  `(id, value)` pairs, the macro LSB bank-select encoding (CC 86 vs CC 97) picks the right bank,
  the router dispatches to the right transport. No hardware needed.
- **Integration, no hardware**: run against a `mido` virtual port and assert the exact byte
  sequences leaving the app.
- **On hardware, Mac**: `uvicorn osmose_ui.app:app --reload`, browser window sized to 1280×400,
  drag each macro fader and confirm the Osmose's sound changes. Confirm the message rate stays at
  one per parameter per frame with the sniffer running in parallel.
- **On hardware, Pi**: `systemctl status`, reboot, confirm boot-to-surface; verify touch tracks
  correctly across the full rotated 1280×400 area (display rotation and touch rotation are
  separate settings and are easy to get inconsistent).
- **Latency sanity**: measure finger-down to MIDI byte with the sniffer timestamping. Expect
  ~35–70 ms. If it is materially worse, run `evtest` before suspecting Chromium.
