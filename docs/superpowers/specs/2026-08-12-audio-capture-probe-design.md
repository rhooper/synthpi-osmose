# Audio capture probe — design, 2026-08-12

**Asked for by the owner**: "we could record the sound/shape of the note as
well as fetching the data. think about what we might want to play to
capture the shape(s) of the note for a oscilloscope or spectrum analyzer
view." A background investigation ran first (hardware reality, stimulus
design, storage tradeoffs, candidate approaches — see §7 for what it found
and what this design changed), then this was brainstormed to a concrete,
narrow first step, then **built and validated against real hardware in the
same session** — the parameters below aren't proposed, they're measured.

---

## 0. What the owner decided

| | |
|---|---|
| **Scope** | A standalone single-preset probe, matching this project's `probe_*.py` convention — NOT a database schema, NOT storage integration, NOT a full-library sweep. Prove the capability, listen to real output, before any of that gets designed. |
| **Machine** | The Pi, not the Mac — co-located with the MIDI capture tooling that already runs there. |
| **Interface** | A Focusrite Scarlett 2i4 USB, already connected to the Pi (found connected during this session, not newly acquired — see §1). |
| **Stimulus** | One static note (middle C, velocity 127) — explicitly NOT a gesture. Honestly labelled as "held-still timbre," not "the shape of the note" (see §7's own caveat about what a static note can and can't represent for an MPE instrument). |
| **Recording library** | `sounddevice` (PortAudio), not `arecord`/ALSA subprocess — the owner's call, against this design's own recommendation; validated working regardless (§2). |
| **Channels** | Stereo. |
| **Sample rate** | 96 kHz (the owner's call — a design draft proposed 44.1 kHz; changed after approval, before anything hardware-specific had been built). |
| **Preset selection** | The probe does NOT recall a preset itself — it plays its note against whatever is *currently loaded*, exactly as validated in this session (every test recalled via a separate step first). Matches `probe_standard_midi.py`'s own `cmd_notes()`, which is not preset-aware either; a script that also drives recalls is a different, bigger tool than "record what's already loaded." |

---

## 1. Hardware — resolved, not a blocker

The background investigation's headline finding was that no audio input
path was *documented* anywhere in this project — no ADC, no USB interface,
nothing in `docs/PI_SETUP.md` or `deploy/pi/install.sh`. That finding was
correct as a documentation fact and wrong as a hardware fact: a **Focusrite
Scarlett 2i4 USB** was already physically connected to the Pi and
recognized by ALSA at the OS level, found by simply asking:

```
$ ssh synthpi.local 'arecord -l'
card 4: USB [Scarlett 2i4 USB], device 0: USB Audio [USB Audio]
$ ssh synthpi.local 'lsusb | grep -i focusrite'
Bus 001 Device 005: ID 1235:8200 Focusrite-Novation Scarlett 2i4 USB
$ ssh synthpi.local 'arecord -D hw:4,0 --dump-hw-params -f S16_LE'
CHANNELS: 2
RATE: [44100 192000]
FORMAT: S32_LE  (native; S16_LE is NOT natively supported, plughw or
                  in-software conversion is needed if 16-bit is wanted)
```

Two channels, natively 32-bit, rate range covers 96 kHz comfortably. **The
input gain is a physical knob on the interface, not software-controlled**
— confirmed by `amixer -c 4 controls`, which returns only channel-map
metadata (`USB Internal Validity`, `Capture/Playback Channel Map`), no
volume or level element at all. This matters for tooling (§4): anything
that assumes an ALSA mixer control to read or set gain will find nothing
there, correctly.

**Not yet checked**: whether this interface is a permanent fixture of this
Pi's setup or was connected for this session's testing. If it's meant to
stay, it belongs in `docs/PI_SETUP.md`'s own hardware table alongside the
Board/Panel/Touch rows — not done as part of this design, flagged for the
owner.

---

## 2. Dependencies — validated by actually installing them

Neither `sounddevice` nor `numpy` existed in the Pi's deployed venv before
this session. Both installed cleanly via **piwheels** (precompiled arm64
wheels — no build-from-source, no compiler toolchain needed):

```
.venv/bin/python3 -m pip install sounddevice   # sounddevice-0.5.5, cffi, pycparser
.venv/bin/python3 -m pip install numpy         # numpy-2.5.2
```

`sounddevice` imports fine without any system library, but **fails at
first use** without `libportaudio2` — the actual PortAudio C library,
dynamically loaded via `cffi`, not bundled:

```
OSError: PortAudio library not found
```

Fixed with one line, confirmed working after:

```
sudo apt-get install -y libportaudio2
```

**This needs adding to `deploy/pi/install.sh`** before this probe survives
a fresh Pi image — not done as part of this design (the design doc records
what's needed; the plan is where it gets added). After that one apt
install, `sd.query_devices()` correctly lists the Scarlett as a 2-input
device and marks it the system default input.

The investigation's original caution here — "probe before trusting a new
dependency category on this board, the way Qt Quick 3D was probed" — was
the right instinct even though the specific worry (PortAudio wheel
incompatibility) didn't materialize. Confirmed, not assumed.

---

## 3. The per-slot flow (as validated, not yet as a script)

Everything below was run as ad-hoc scripts during this session — real,
working, but not yet the committed `probe_audio_capture.py` this design
is for. The plan turns this into that script.

1. Reuse `capture_raw.py`'s own `Link` class for the MIDI side — `recall`,
  `wait_until_finished`, `send`. Nothing new needed there; a probe against
  the *currently loaded* preset doesn't even need step 1's recall (see
  the deferred question in §6 about whether the final script should
  recall a specific bank/program or just use whatever's loaded).
2. Start `sd.rec(frames, samplerate=96000, channels=2, dtype='float32',
  device='Scarlett')` — matched by **name substring**, never a hardware
  index (`hw:4,0` shifts if the interface is unplugged/replugged into a
  different USB port; `device='Scarlett'` does not, matching this
  project's own `--port` convention elsewhere).
3. Sleep briefly (~0.3s) to let the stream actually start.
4. Send note-on (channel 1, note 60, velocity 127 — the SAME reasoning
  `probe_standard_midi.py`'s own `cmd_notes()` already documents for
  velocity 127: a quieter note risks reading as "the preset is silent"
  when the real problem is the wrong velocity).
5. Hold 2.0s (longer than `cmd_notes()`'s own 0.45s — this needs real
  steady-state to look at, not just an attack transient).
6. Send note-off.
7. Wait a 2.0s release tail (reverb/decay needs somewhere to go before
  the recording stops, or it gets truncated).
8. `sd.wait()`, then send `control_change 123` (all notes off) as
  housekeeping — matching `cmd_notes()`'s own "a probe that leaves a
  voice sounding is one somebody has to go and rescue."
9. Convert the float32 buffer to 16-bit PCM (`np.clip` to [-1, 1], scale,
  `.astype(np.int16)`) and write via the **stdlib `wave` module** — no
  `scipy` dependency needed for this.

**Measured result** (electric bass 1, 31:5, `mono_switch=1`): a 4.8s WAV
(0.3s settle + 2.0s hold + 2.0s release + 0.5s margin), peaks at **−20.6
dBFS L / −20.0 dBFS R**, zero clipped samples, confirmed audible and
correct by the owner ("worked fine").

---

## 4. Gain staging — the physical knob, watched live

Since the interface's gain is analog-only (§1), the only way to calibrate
it is to watch actual sample levels while turning the knob — no mixer
control to read or script. Two tools came out of getting this right, both
worth carrying into the final script's own `--help` or a sibling
diagnostic mode:

- **`alsamixer -c 4` does not work for this interface** — confirmed dead
  end, not assumed: `amixer -c 4 controls` (§1) shows no capture level or
  volume element at all, so alsamixer has nothing to display or adjust.
  Worth stating plainly so nobody tries it again for this exact hardware.
- **`arecord -D hw:4,0 -f S32_LE -c 2 -r 96000 -vv /dev/null`** — ALSA's
  own built-in verbose meter, a live ASCII bar. Works, zero custom code,
  but shows ONE combined bar, not per-channel.
- **A small custom live meter was the real answer** — `sounddevice` +
  `numpy`, reading blocks directly rather than going through any ALSA
  mixer abstraction (there being none to go through), printing separate
  L/R bars. Iterated twice on the owner's own feedback:
  - v1 computed the "rolling peak" from the SAME coarse block the display
    refreshed on (~150ms) — technically a sliding window, but visually
    looked stepped because the window's own resolution was as coarse as
    the display.
  - v2 decoupled the two: the audio **callback** appends a fine-grained
    (~20ms) peak sample to the rolling-window history directly, entirely
    independent of the display's own ~150ms refresh cadence. The window
    genuinely slides continuously; the display just samples it
    periodically for human readability. This is the shape worth keeping
    if a "watch levels" mode ever becomes part of the real script.

This tooling is diagnostic, not part of the probe's own normal run —
recorded here so the *reasoning* survives even though the specific
throwaway scripts don't (this project's own convention on stale
documents: the reasoning is what must survive, not necessarily the
file).

---

## 5. What a captured file looks like

- **Format**: WAV, 16-bit PCM, stereo, 96 kHz, written via the stdlib
  `wave` module.
- **Size**: ~1.8 MB for a 4.8s capture at these settings — informative for
  §6.3's eventual full-library storage-budget question, not decided here.
- **Content**: settle silence, attack, ~2s steady-state, release tail,
  trailing margin. Not trimmed or normalized — raw, exactly like this
  project's own MIDI raw-capture philosophy (`capture_raw.py`'s own
  docstring: "the reason to keep raw is not tidiness; it is that the
  decoder will be wrong again" — the same argument applies to a future
  waveform/spectrum *rendering* pass over this file).

---

## 6. What this design does NOT decide (deferred, on purpose)

Matching the brainstorming scope decision (§0): these are real open
questions the background investigation raised, correctly left open here
rather than guessed at before there's a second or third capture to compare
against.

1. **Mono vs stereo for a full sweep, and how much duration is enough.**
   This design proved stereo capture works technically; it did not
   re-litigate whether every one of 609 presets needs stereo, or whether
   2s hold / 2s release is right for every preset character (a pad's
   release could run well past 2s; this design's own test preset was a
   simple bass, not a worst case).
2. **A gesture stimulus**, beyond a static note. The background
   investigation's own concern — that a static note only shows a
   preset's "sitting still" timbre — is unresolved. Explicitly deferred,
   not dismissed.
3. **Storage**: no database column, no archive schema field, no decision
   between "keep raw audio in the DB like raw MIDI" vs "a derived
   thumbnail/spectrum summary only." The background investigation's own
   warning against summary-only storage (repeating the mistake this
   project already fixed once for MIDI, per `capture_raw.py`'s own
   docstring) still stands as the reasoning to carry forward when that
   question is actually decided.
4. **`deploy/pi/install.sh` additions** (`libportaudio2` at minimum) — a
   plan-level task, not decided here beyond "it's needed" (§2).

---

## 7. What the background investigation got right and wrong

Worth recording plainly, since both halves are real signal for how much to
trust an investigation like this one before hardware is actually touched:

- **Right**: the stimulus concern (§0, §6.2) — still open, still valid.
  The storage-format warning (§6.3) — still valid, and matches this
  project's own established philosophy elsewhere. The recommendation to
  probe a new dependency before trusting it (§2) — the specific worry
  (PortAudio wheels) didn't materialize, but the METHOD was right and is
  what actually surfaced the real blocker (`libportaudio2`, not a wheel
  problem at all).
- **Wrong**: "no audio input path exists" — true of the *documentation*,
  false of the *hardware*. The investigation could not have known this
  without asking the owner or checking the physical machine, and it said
  so plainly ("there is currently no documented audio input path... needs
  to be physically acquired") rather than asserting it as settled fact —
  which is exactly why asking the owner directly, one question at a time,
  caught it on the very first question of the brainstorm.
