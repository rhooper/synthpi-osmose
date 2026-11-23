################################################################################
# timing.py — every wall-clock constant in the system, and why it is that number.
#
# ONE GREP ANSWERS "WHAT WAITS ON THE INSTRUMENT, AND FOR HOW LONG". In v1 that
# question needs four files and some private knowledge: that `SETTLE`,
# `QUIET_BEFORE_ASK` and `TIMEOUT` in scanner.py are the same category of number
# as `SYNC_PATIENCE_S` in midi_link.py; that `MIN_APPLY_INTERVAL_MS` and
# `DROP_REPORT_MS` next door are milliseconds while `SYNC_PATIENCE_S` two lines
# below them is seconds; and that `QUIET_TICKS_TO_END_DUMP` in device/osmose.py
# is half a second wearing the units of a timer that no longer exists. Every one
# of those is a promise about how long the panel may be wrong for, and they were
# not comparable without reading all of them.
#
# EVERY NUMBER HERE IS CARRIED FROM v1, NOT CHOSEN. Each one names the file and
# line it came from, so a change to it is a decision about the instrument rather
# than a tidy-up. The two that were not in seconds record their conversion.
#
# SECONDS, ALWAYS, AND FLOAT. v1 mixes `_MS` integers with `_S` floats in the
# same paragraph and one of them is a tick count. `now` is a float of seconds
# everywhere in v2, so a constant that is not is a unit conversion waiting to be
# forgotten at a call site.
#
# NOTHING UNDER core/ CALLS time.monotonic(). `now` flows in from the Qt shell
# as an argument, which is what makes a twenty-minute scan testable in
# microseconds and an eight-second backstop testable without waiting eight
# seconds. `tests/test_scheduler.py::test_nothing_under_core_reads_the_clock`
# fails if that stops being true.
#
# THREE WALL-CLOCK CONSTANTS ARE DELIBERATELY NOT HERE:
#
#   wire/collector.py  QUIET_S = 0.5 — how long a silence ends a dump. It CANNOT
#       live here: wire/ is the bottom layer and may not import core/ (see
#       tests/test_layering.py), and pushing it down here would invert that.
#       It is v1's `QUIET_TICKS_TO_END_DUMP = 30` (device/osmose.py:45) times the
#       16 ms tick = 0.48 s, called half a second in the units v2 uses.
#   core/idle.py       DIM_AFTER_S, SAVER_AFTER_S, SAVER_OFFLINE_AFTER_S — three,
#       ten and five minutes. They belong here by the letter of the rule, but
#       they are the only numbers in the system that wait on a PERSON rather
#       than on the instrument, and they are constructor defaults on
#       `IdleMachine` rather than read at a call site. Re-homing them is a
#       one-line change to idle.py whenever somebody is in there anyway.
#   core/clock.py      TAP_RESET = 2.5 — how far apart two taps are two
#       intentions rather than one tempo. It is a property of the tap-tempo
#       gesture, not a schedule, and it is meaningless away from the code that
#       reads it.
################################################################################

# ── The two timers (spec §6.4) ────────────────────────────────────────────────
# Exactly two QTimers exist in the whole application, both in the Qt shell, and
# these are their intervals. Everything else in this file is a policy expressed
# in terms of TICK_S.

#: The tick. v1's `FLUSH_MS = 16` (midi_link.py:45): ~60 Hz, the window in which
#: parameter changes coalesce. It is also the resolution of everything the
#: scheduler does — a period is only noticed on a tick, and so is a deadline, so
#: no promise in this file is tighter than 16 ms and none needs to be.
TICK_S = 0.016

#: The clock pulse. v1's `CLOCK_MS = 2` with `Qt.PreciseTimer` (midi_link.py:49,
#: 167-170). It is SEPARATE from the tick because the invariant demands it: 24
#: PPQN at 240 BPM is a pulse every 10 ms and at 300 BPM every 8.3 ms, neither of
#: which a 16 ms cadence can deliver at all.
#:
#: AND BECAUSE IT IS SEPARATE, NOTHING GATING THE TICK APPLIES TO IT. That is how
#: v1 came to push 48 messages a second straight through every recall, and a scan
#: is 640 recalls back to back — the one thing this instrument does not survive.
#: The pulse is not a scheduler Task for exactly this reason: it must gate on the
#: recall gate and on SCANNING in its own right, and it DROPS what it misses
#: rather than paying back a debt of pulses the arp would hear as a stumble.
PULSE_S = 0.002

#: How often to look for the device appearing or going away. v1's
#: `SCAN_MS = 1000` (midi_link.py:46), driving `_on_scan` (midi_link.py:1103).
#: A poll because RtMidi has no hotplug notification of any kind; once a second
#: is ample, and enumerating ports is cheap. This one runs in BOTH modes: a cable
#: pulled mid-scan is precisely the case where the surface must notice.
#:
#: (Not in the spec's §6.3 list, which is an omission in the spec — §6.2 gives
#: `hotplug` a 1 s cadence in the table on the same page.)
HOTPLUG_PERIOD_S = 1.0

# ── The backstops ─────────────────────────────────────────────────────────────
# ANYTHING THAT WAITS ON THE INSTRUMENT NEEDS A WALL-CLOCK BACKSTOP. Both of
# these exist because the thing that normally ends the wait — a dump — may
# simply never arrive: unplugged, rebooted, or not answering. Neither is a
# timeout in the ordinary sense. Nobody should ever see one fire.

#: How long the reading indicator may stay lit with nothing arriving. v1's
#: `SYNC_PATIENCE_S = 8.0` (midi_link.py:73), carried exactly.
#:
#: A dump is ~1.4 s and a preset change is an announcement and then a config, so
#: three seconds is the honest worst case and this is roughly twice it. Without
#: it the flag is only ever cleared by a dump, so an instrument that goes quiet
#: mid-load leaves the panel claiming to be reading for the rest of the session —
#: and an indicator that lies once is not believed again.
SYNC_PATIENCE_S = 8.0

#: How long the surface stays silent after a recall if the device never reports
#: back. v1's `RECALL_SILENCE_S = 3.0` (device/osmose.py:67), carried exactly.
#:
#: NOTHING MAY BE TRANSMITTED IN THAT WINDOW. "It does not tolerate MIDI input
#: while a preset change is underway AT ALL. Either the preset doesn't change
#: (best case) or the Osmose goes insane and requires a reboot." The device
#: announces the load itself, which is what makes the window exactly as long as
#: it needs to be; this deadline is only so that a dump which never comes cannot
#: mute the surface for good.
RECALL_SILENCE_S = 3.0

# ── The storm (v1's dump rate limiter) ────────────────────────────────────────
# One device got stuck announcing itself and delivered 34 complete config dumps
# in 30 seconds, where the design intends three. Applying a dump re-reads the
# whole detail bay and re-animates every control, so at that rate the panel
# flickers continuously — and it was reported as a hardware fault.

#: The minimum gap between two APPLIED unsolicited dumps. v1's
#: `MIN_APPLY_INTERVAL_MS = 2000` (midi_link.py:60), in seconds.
#:
#: A dump is ~620 messages and takes ~1.4 s to arrive, so no healthy device can
#: beat this. Dropping the excess costs nothing: every dump carries the device's
#: entire state, so the next one that survives says whatever the dropped ones
#: would have. A dump this app ASKED for is exempt — the rate limit is about
#: what the device volunteers, not about what the user is waiting to see.
STORM_WINDOW_S = 2.0

#: How often to say out loud that dumps are being dropped. v1's
#: `DROP_REPORT_MS = 10000` (midi_link.py:61), in seconds. Aggregated rather than
#: per dump, because the symptom — every control twitching several times a
#: second — reads as broken hardware and has to be findable in the log.
STORM_REPORT_S = 10.0

# ── The scan ──────────────────────────────────────────────────────────────────
# A slot is: recall, let it load, wait for silence, ask, decode, checkpoint.
# 640 slots at ~2 s each is about twenty minutes, so every one of these numbers
# is multiplied by 640 before it is a duration anybody experiences.

#: How long to let a preset actually load before asking what is there. v1's
#: `SETTLE = 0.45` (core/scanner.py:39). Below about 0.35 s the device answers
#: with the OLD preset's name.
SCAN_SETTLE_S = 0.45

#: ...AND THE INSTRUMENT MUST HAVE STOPPED TALKING, which is a different
#: condition and the one that was missing. v1's `QUIET_BEFORE_ASK = 0.35`
#: (core/scanner.py:65).
#:
#: `collecting` answers "is a burst arriving", NOT "has the device finished".
#: With ConfigToMidi on, a preset load is TWO bursts — a ~20-message
#: announcement then the ~650-message config — with a gap between them, and a
#: collection closes after half a second of quiet. Ask in that gap and the second
#: burst lands in the collection just opened, answering for the preset BEFORE:
#: measured 2026-07-31, a rescan put the previous slot's preset into seven of
#: bank 30's first thirty-three. 0.35 s is longer than any gap WITHIN a burst and
#: shorter than the gap between slots, so it costs nothing on a device that is
#: keeping up.
SCAN_QUIET_S = 0.35

#: Give up on one slot rather than hang the whole run on one bad read. v1's
#: `TIMEOUT = 6.0` (core/scanner.py:41). It is used for two things there and
#: both are carried: the wait for the answering dump, and the backstop on the
#: silence test above — a device that chatters continuously would otherwise
#: never look quiet and the scan would stall on its first slot forever.
SCAN_SLOT_TIMEOUT_S = 6.0

# ── The idle poll, in two tiers ───────────────────────────────────────────────
# ONLY A PRESET LOAD TRIGGERS A DUMP. Front-panel edits to the FX dials, EQ and
# the rest are not announced — measured, not assumed — so following them needs
# polling. A dump is ~620 messages, so it only happens once the panel has been
# left alone: re-reading mid-drag would fight the very value being dragged.
#
# v1's ONE `IDLE_POLL_PERIOD_S = 10.0` is now two numbers, because a value is
# cheap and everything else is not:
#
#   sweep   25 x driver.read(param), one per tick    50 messages over ~400 ms
#   dump    ccTask configToMidi, as before           ~605 messages, ~1.4 s
#
# They are two constants and two tasks rather than one that alternates: they ask
# different questions of different sizes and are believed to different degrees,
# so the cheap one must be retunable or suspendable without touching the tier
# everything else still depends on. What keeps them ONE POLICY is that they
# share a `when` predicate — NORMAL, IDLE, not browsing, not collecting, not
# scan-locked, IDLE_POLL_AFTER_S of quiet — every clause of which applies to a
# read exactly as it does to a dump.

#: How long since the last touch counts as idle. v1's `IDLE_AFTER_MS = 3000`
#: (midi_link.py:48). SHARED BY BOTH TIERS below — it is the one number that
#: says "the panel has been left alone", and the reason it is shared is that
#: re-reading mid-drag fights the value being dragged whichever mechanism does
#: the reading.
IDLE_POLL_AFTER_S = 3.0

#: How often to sweep the CC-addressable values. v1's `IDLE_POLL_MS = 10000`
#: (midi_link.py:47), CARRIED TO THE SWEEP RATHER THAN TO THE DUMP.
#:
#: 10 s is the cadence the panel's responsiveness was tuned at, and after
#: 2026-07-31 the sweep is what provides it: a channel-2 delta of 64 is a no-op
#: and the device echoes the parameter's absolute value back on channel 1, so
#: 25 of the surface's 35 parameters cost two messages each instead of a
#: ~605-message dump. The sweep is PACED, one read per tick, so a whole sweep is
#: ~400 ms inside this period — and the rate at which the device starts dropping
#: echoes is one of the things that has NOT been measured, so a burst would make
#: an unknown load-bearing for no gain.
#:
#: v1 counts both of these on a 1 Hz timer and requires
#: `_idle_ms >= IDLE_AFTER_MS + IDLE_POLL_MS` before the FIRST poll
#: (midi_link.py:1047-1051), so the first one actually lands 13 s after the last
#: touch and every one after it 10 s apart. v2 states the two numbers separately
#: — a period whose `when` predicate includes "idle for at least
#: IDLE_POLL_AFTER_S" — so the first one lands between 3 s and 13 s after the
#: last touch instead of at exactly 13. Nothing waits on a background poll, so
#: the difference is invisible; it is written down because it IS a difference.
IDLE_SWEEP_PERIOD_S = 10.0

#: How often to ask for a whole configuration dump once nothing is happening.
#:
#: THE DUMP TIER IS RETAINED RATHER THAN TOLERATED. The sweep cannot reach the
#: ten stream-20 pokes — FX algorithm, output stage, bend range, both pedals,
#: transpose, glide interval, voice priority and the two preserve flags — and
#: those have no channel-1 form at all; nor can it reach the preset name, the
#: macro labels, the control text, the tags, the ribbon or a single patch point.
#: A front-panel edit to any of those is visible ONLY in a dump. It is also the
#: authority the sweep is laid over: what was proven on 2026-07-31 is narrower
#: than what is now built on it — one unit, one firmware, one day, 25 values at
#: rest — so a read that turns out unreliable must cost a stale value for one
#: dump period and never a surface that cannot see the instrument.
#:
#: 120 s IS A STARTING NUMBER, not a measurement, and it lives here beside the
#: others so it can be moved on evidence. The only constraint the design imposes
#: is that it be much rarer than the sweep, since that is the entire economy:
#: at 10 s the dump tier alone was ~605 messages every ten seconds forever.
IDLE_DUMP_PERIOD_S = 120.0

#: How long an unanswered echo stays outstanding before it is dropped.
#:
#: A read gets a deadline like everything else — an echo that never arrives must
#: not leave an entry outstanding for the session, which is the stale-SCAN_LOCK
#: failure at a smaller scale. There is nothing to retry: the next sweep says
#: everything the lost one would have.
#:
#: NOT MEASURED, but bounded from both sides. The probe listened for 0.5 s and
#: every one of its 25 echoes came back inside that, so this is four times the
#: only figure there is; and it is far shorter than IDLE_SWEEP_PERIOD_S, so a
#: lost echo never holds its CC out of the NEXT sweep. It is also well under
#: SYNC_PATIENCE_S, which is the right ordering — a two-message exchange must
#: not be more patient than a ~620-message one.
READ_PATIENCE_S = 2.0

#: How long a matrix edit waits for another one before the patch is read back.
#:
#: A DEBOUNCE AND NOT A DELAY. Every edit re-arms it, so a run of taps — mute
#: this, step that, set the other — costs ONE ~605-message configuration at the
#: end rather than one apiece. That matters more here than anywhere else on the
#: surface: the matrix is the only thing this instrument will not acknowledge,
#: so the readback is the sole confirmation there is, and at ~1.4 s each an
#: eager one would spend most of a session reading.
#:
#: IT IS ALSO WHAT PROTECTS WHAT IS ON SCREEN. Between the send and the
#: readback the panel draws the edit optimistically, and an arriving dump
#: replaces that with the device's own word — so a readback fired while
#: somebody is still tapping would repeatedly yank the picture back to a
#: configuration taken before their last two taps. Waiting for the taps to stop
#: is what makes the correction legible when it comes.
#:
#: 10 s IS A JUDGEMENT, not a measurement, and it is deliberately shorter than
#: IDLE_DUMP_PERIOD_S: an edit is exactly the moment the expensive tier earns
#: its keep, so it must not wait out the ordinary two minutes.
PATCH_READBACK_S = 10.0

#: How long a formula READ may wait for the dump that describes it.
#:
#: SYNC_PATIENCE_S's NUMBER FOR SYNC_PATIENCE_S's REASON — a whole ~690-message
#: configuration is exactly the wait that constant bounds — and a SEPARATE
#: constant because this wait can outlive it. The sync wait ends on any dump
#: the conversation admits; this one ends only on a dump whose own `ccFormSel`
#: echo names the formula that was asked for, and the two are different
#: questions. A dump that arrives describing a DIFFERENT formula — a leftover
#: cursor, an announcement, somebody's front-panel change — clears the first
#: and must not clear the second.
#:
#: NOT MEASURED ON THE PANEL. `probe_formula.py` collected with a 14 s ceiling
#: and a 1 s quiet window, which bounds the probe's own patience and not the
#: instrument's latency; the ~1.4 s a dump takes here is the figure this is
#: five times over. It exists so that a formula that is never answered says so
#: rather than leaving READ FORMULA lit for the session — an indicator that
#: lies once is not believed again.
FORMULA_PATIENCE_S = 8.0

#: How long a SAVED SETTING's applier waits on the instrument, per wait: once
#: for the recall's configuration dump, and once for each formula it reads
#: before poking. SYNC_PATIENCE_S's number for SYNC_PATIENCE_S's reason — each
#: wait is one ~1.4 s configuration — and its own name because these waits
#: end on a dump the APPLIER recognises (the right preset, the right
#: `ccFormSel` echo), which is a narrower question than the one the sync wait
#: answers. Past it the applier ABORTS and says how far it got; it never asks
#: again, since what it was about to send is aimed at a moment that has gone.
SETTING_STEP_PATIENCE_S = SYNC_PATIENCE_S

#: How long after one automatic ring dump before another may be written.
#:
#: NOT CARRIED FROM v1 — there is no v1 for this. The MIDI ring is new on
#: 2026-08-03 and it is the one thing here that waits on a DISK rather than on
#: the instrument or a person, so the number is a judgement and says so.
#:
#: The three things that trigger a dump (see `Engine._alarm`) are backstops,
#: and a backstop that has fired once is likely to fire again immediately —
#: the recall gate expiring means the instrument is not answering, and the
#: NEXT recall will not be answered either. Without a cooldown, an Osmose that
#: had genuinely gone insane would produce one dump per recall, each up to the
#: whole 16 MB budget, onto an SD card. Two minutes is long enough that a
#: second dump describes a different event and short enough that two crashes
#: in one session are two files.
RING_DUMP_COOLDOWN_S = 120.0
