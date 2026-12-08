################################################################################
# events.py — what the engine says, and the bus it says it on.
#
# The core has never heard of the surface and never will. It takes commands and
# it emits these, and `osmose/qt/wiring.py` is the only file that knows both
# sides. That is what makes the surface replaceable: nothing below it can name
# it, so deleting it is a deletion rather than a migration.
#
# EVERY EVENT IS FROZEN. A subscriber that could mutate what it was handed would
# be mutating what every later subscriber sees, and the bus is synchronous — so
# the corruption would depend on subscription order, which is the kind of bug
# that is reproducible on one machine and nowhere else.
#
# ─── "Not stated" is a value ──────────────────────────────────────────────────
#
# `PresetIdentity` carries `name`, `author` and `tags` as OPTIONALS, where None
# means THIS DUMP DID NOT SAY. That is not tidiness: a preset change sends a
# ~20-message announcement carrying only the name and then the ~650-message
# config a second later, and an announcement that spoke for the author and the
# tags would blank both. The whole "a dump is a PARTIAL statement" doctrine
# (§4.4) reaches the surface through this one convention, so it is written into
# the type rather than left to each emitter.
#
# (An earlier draft of the architecture document's §7 listed
# `PresetIdentity(name, author, tags)` with three required fields. §7 carries the
# optionals now, and says why: three required fields cannot express an
# announcement, which is the commonest event on this bus. Noted here because the
# shape below reads as over-permissive until you know what it is for.)
#
# ─── The bus is SYNCHRONOUS, and deliberately ─────────────────────────────────
#
# A queue would introduce an ordering question that does not currently exist and
# cannot be answered without a second clock. The engine already runs on one
# thread inside one tick; a subscriber that does enough work to want a queue is
# a subscriber that has to be fixed.
################################################################################

from collections.abc import Callable
from dataclasses import dataclass, field

from ..log import logger
from ..wire.dump import Cell
from .keyboard import Voice
from .state import Reading

log = logger("ui")

#: The five facets the surface can hide independently. A recall replaces
#: everything at once and the device takes ~1.4 s to say what with, so what the
#: seed could not answer for must not be left on screen — on a control, what it
#: IS stays and what it HOLDS goes, which is why `values` is one facet and
#: `labels` another.
STALE_FACETS = ("name", "labels", "info", "values", "ribbon")


class Event:
    """Marker. Every event below is one, and nothing else is."""


# ── The instrument ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class DeviceStatus(Event):
    """Whether the Haken port is open, and which one it is.

    PORT PRESENCE, NOT TRAFFIC. The Osmose never answers the editor handshake
    that other EaganMatrix devices do, and its CC 117 ping only reaches us when
    `usb haken mode` is "2/3 note & matrix", which is not the factory default —
    so waiting for a ping would report "disconnected" for a working device.

    The name travels because "no device" and "connected to the wrong one of two
    identically-named Osmose ports" look the same from the outside.
    """

    connected: bool
    port_name: str = ""


@dataclass(frozen=True)
class DeviceIdentity(Event):
    """Which instrument this is — `"firmware 10.52, Osmose"`, or empty.

    A SESSION FACT, NOT A CAPTURE FACT, and the distinction is the whole
    reason this event exists beside the `identity` the patch dict already
    carries. The identity CCs precede the first `ccStream`, so a collection
    the device volunteers — every front-panel preset change — decodes
    perfectly WITHOUT them; a device-menu line reading "the latest dump"
    would therefore blank every time somebody touched the instrument's own
    panel. The engine's copy is sticky per connection (`Engine._note_identity`
    ignores a dump that did not say), so this fires when the session LEARNS
    something: once on the first stating dump, again only if the firmware
    actually changes under a live connection — the "re-run after a firmware
    update" trigger — and empty on a replug, because keeping it would let
    the menu name the firmware of an instrument that was unplugged.
    """

    stated: str = ""


@dataclass(frozen=True)
class DspLoad(Event):
    """What the EaganMatrix's three DSPs are carrying — dsp# -> 4% units.

    A SESSION FACT WITH THE IDENTITY'S SHAPE, and a narrower trigger: the
    trio (`ch16 cc114 ×3`) arrives only in the preamble that answers a recall
    WE sent — never with a front-panel change, never with an idle-poll answer,
    measured across the whole corpus. So the engine's copy is sticky per
    connection and this fires when a reading ARRIVES or the connection resets;
    a dump that did not say cannot blank it. Empty means NOT STATED, a
    different picture from a load of zero.

    ON `wiring.IGNORED` since 2026-08-06 — the header's 2px load bar this
    fed was removed at the owner's request, display only. This event and the
    engine's own decode are unchanged: CC 114 DSP-usage-out stays part of
    the documented protocol surface (`docs/OSMOSE_MIDI_PROTOCOL.md` § The
    DSP load) with an independent reader in `probe_favourite.py`'s differ.
    """

    loads: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class SyncState(Event):
    """Whether READING DEVICE is lit.

    It means *what you are looking at is NOT CURRENT YET*. Putting it out early
    is worse than never lighting it, and an indicator that lies once is not
    believed again — which is why every wait behind it has a wall-clock
    backstop.
    """

    reading: bool


@dataclass(frozen=True)
class SyncExpired(Event):
    """A wait ran out of patience. `reason` is the sentence for the log.

    Emitted for a retry as well as for giving up: both are news about an
    instrument that has not answered, and only the engine knows which.
    """

    reason: str
    retrying: bool = False


# ── What the surface draws ────────────────────────────────────────────────────

@dataclass(frozen=True)
class Stale(Event):
    """Which facets of the panel are known to be out of date.

    ONE EMISSION PER RECALL, computed from what the seed managed to answer.
    Marking everything stale first and letting the seed unmark as it goes emits
    twice, so a CACHED recall — the case with no window of wrongness at all —
    blinks its knobs out and back.
    """

    facets: dict[str, bool]


@dataclass(frozen=True)
class ValuesChanged(Event):
    """Parameter values that have MOVED, keyed by parameter id.

    Only the differences. The engine keeps its own picture of what the surface
    is showing and reports the change rather than the state, so a prediction the
    device then confirms costs one movement and not two — which is the whole
    reason the cached dump is worth having.
    """

    values: dict[str, Reading]


@dataclass(frozen=True)
class Homes(Event):
    """What each control held when the loaded preset LOADED, WHOLE.

    A replacement, not a merge: empty means nothing is known — the name has
    just changed and the new preset has not stated its values yet. It is what
    a double tap on a dial puts back. Preset-scoped parameters only; an
    instrument-wide one has no per-preset value to return to.
    """

    values: dict[str, int]


@dataclass(frozen=True)
class LabelsChanged(Event):
    """The per-preset control names, WHOLE. Replacement, not a merge.

    They arrive as one `s_ConText` stream and mean nothing apart from each
    other: a preset with three named macros must show the map's own labels for
    the other three rather than the last preset's.
    """

    labels: dict[str, str]


@dataclass(frozen=True)
class PresetIdentity(Event):
    """Who the loaded preset is. None on a field means THIS DID NOT SAY.

    See the header. An announcement is `PresetIdentity(name="jenny choir")` and
    nothing else; the config behind it a second later says all three.
    """

    name: str | None = None
    author: str | None = None
    tags: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SliderMacro(Event):
    """Which macro (1-6) the mod slider moves, or None for none.

    The slider is not separately assignable — it is permanently linked to pedal
    input 2 — so this is read out of the matrix rather than chosen.
    """

    macro: int | None


@dataclass(frozen=True)
class Ribbon(Event):
    """The patch badge: sixty-one stripes, one per matrix column.

    Guarded on `substantive` and NEVER on whether there are any cells. A preset
    whose matrix is genuinely EMPTY must clear the badge, or it wears the
    previous preset's insignia for as long as it is loaded.
    """

    cells: dict[tuple[int, int], Cell]
    #: Whether `cells` is the preset AS IT LOADS — nothing has been touched
    #: since its name last changed, by front panel or by our own recall
    #: alike. `Conversation.clean_since_identity`, which generalises
    #: `Wait.clean` past the one recall it is scoped to: a front-panel change
    #: and a seed's own prediction create no `Wait` at all, and `wiring.py`'s
    #: RESET baseline needs an answer for those too — see `_matrix_reopen`.
    #: Defaults True, which is what every event built before this field
    #: existed already meant.
    clean: bool = True


@dataclass(frozen=True)
class PatchDetail(Event):
    """The contents of the patch modal, already packed into columns.

    Built on a DEFERRED tick, never in the call stack of the tap that asked for
    it: `patch_from_dump` is 9.42 ms on the Pi and what it produces is a modal
    that is shut at that moment.
    """

    patch: dict


@dataclass(frozen=True)
class StashChanged(Event):
    """The parked-patch list moved: something was pushed, popped or dropped.

    THE WHOLE LIST EVERY TIME, like `PatchWrite.pending`, because a stash is
    small (12 at most) and a model that reconciled deltas would be reconciling
    a list it can simply be handed. Entries are `core.stash.Entry` and are
    frozen, so this carries no mutable state out of the engine.

    IT IS NOT PUBLISHED ON A PRESET CHANGE, and that is the owner's decision:
    the stash spans presets, one flat list, each entry labelled with the preset
    it came from. See `core/stash.py` for what that costs.
    """

    entries: tuple = ()


@dataclass(frozen=True)
class PatchWrite(Event):
    """What became of an attempt to change one patch point.

    THE ONLY FEEDBACK THERE IS, and the states are worded so that nothing on
    the panel can claim more than is known:

      sent        the three messages left. The Osmose acknowledges NOTHING —
                  no reply to `matSelPos`, measured — so this is the honest end
                  of an unverified write and "done" would be a claim nobody has.
      refused     nothing left. The recall gate was shut, or the port is gone.
                  NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY: the
                  instrument goes insane and needs a reboot, so a refusal here
                  is the gate working rather than a failure.
      verifying   a whole configuration was asked for, ~605 messages and ~1.4s.
      confirmed   ...and it came back saying what we wrote.
      disagreed   ...and it did not. Which is a FINDING and not an error: the
                  preserve flags mean a write can be accepted and then reverted,
                  and `set_cell_mute` has never been sent to this instrument.

    `note` is one sentence for the panel, built where the fact is known rather
    than composed from the state at the far end — the wording of a negative is
    the part that goes wrong quietly.

    ─── `pending` IS THE WHOLE OUTSTANDING SET, NEVER THE LAST WRITE ────────

    `(row, col, value, muted, dec_hi, dec_lo)` per point, sorted, for every
    edit sent and not yet answered by a dump. The surface lays it over what the
    device last said, so a tapped control moves at the moment it is tapped
    rather than ~1.4 s later — the fault the panel shipped with, where MUTE was
    correctly sent, correctly verified, and never lit.

    IT IS THE WHOLE SET BECAUSE A REPLACEMENT CANNOT LOSE ONE. An event
    carrying only the point just written would have the surface accumulating
    its own copy, and the two would then have to be expired in step — where the
    engine already holds the authoritative set for `_judge_the_patch` and this
    is simply that set, restated. `()` therefore means *nothing is outstanding*
    and is what a `confirmed`, a `disagreed` or a preset change publishes.

    IT IS AN EXPECTATION AND NEVER A READING. Nothing here reaches `_ribbon`,
    so the BADGE goes on showing what the device said — the ribbon is a claim
    about the stored preset and an unconfirmed edit is not one.
    """

    state: str
    note: str = ""
    pending: tuple = ()


@dataclass(frozen=True)
class FormulaRead(Event):
    """One of the preset's forty-four formulas, and which macros drive it.

    A cell says `formula E`; it does not say what E computes. Stream 19 does,
    and this instrument sends it only for the ONE formula `ccFormSel` selected
    — `docs/EAGANMATRIX_FORMULAS.md`, measured on hardware 2026-08-04.

    ─── IT CARRIES THE SELECTOR IT DESCRIBES, AND THAT IS THE WHOLE GUARD ────

    `ccFormSel` is a CURSOR the device holds, so "the last block that arrived"
    and "the block for the cell you are looking at" are different things and
    look identical on screen. `Bridge.stale`'s own failure, exactly: a readout
    left up describing whichever formula the cursor happened to be on. So this
    event never says *a formula*; it says WHICH, keyed the same way
    `Dump.formulas` is keyed, from the `ccFormSel` the DEVICE echoes rather
    than from what we asked for. A reader draws it only where the selector
    matches the cell it is drawing beside — `patch_points.formula_readout`
    is that comparison, in one place.

    `selector` 0 means THIS DESCRIBES NOTHING, and it is deliberately not a
    formula number: the ladder's q5 left selector 0 reading back as 1, so 0
    addresses nothing anybody can name and nothing here may depend on it.

      none        nothing is held. The resting state, and what a PRESET CHANGE
                  puts it back to — the cursor does not survive a recall
                  (measured), and a cell's letter means a different formula in
                  the next sound anyway.
      reading     a selector went out and the dump that answers it is awaited.
      read        a block arrived carrying that selector's own echo.
      refused     nothing left the port: no instrument, or a preset is loading.
      unanswered  the wall-clock backstop fired. An indicator that lies once is
                  not believed again, so this is a state and not a silence.

    `macros` is `{"X": n, "Y": n, "Z": n}` off ids 27/28/29 — the NUMBERS, as
    `dump.formula_macros` returns them; naming is a reading and belongs
    upstairs. An axis the block did not carry is ABSENT rather than zero,
    because 0 already means "no macro".

    `config` is `dump.formula_config(block)`, since 2026-08-06 — the operator
    (`idFormOp`), the blend state (`idBlend`) and W's own drive chain
    (`idSgW`/`idHeightW`/`idMultW`), plus each axis's own multiplier
    (`idMultX`/`Y`/`Z`) — the NUMBERS, same discipline as `macros`: an id the
    block did not carry is ABSENT rather than defaulted, because several of
    these ids are meaningfully 0 (`fAdd`, `wSgConstant`, `m0p001`).
    `patch_points.formula_readout` is where the numbers become words.
    """

    state: str = "none"
    selector: int = 0
    macros: dict[str, int] = field(default_factory=dict)
    #: How many of the 79 ids the block carried. A completeness figure, not a
    #: value — 79 is a whole formula and anything less is a partial capture.
    ids: int = 0
    note: str = ""
    config: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class FormulaWrite(Event):
    """What became of an attempt to change one formula id — the FORMULAS
    editor's own feedback, Part B of the 2026-08-06 formula editor design.

    `PatchWrite`'s wording discipline, restated for a write with even less
    feedback: a stream-19 poke moves exactly the id it names (measured
    2026-08-04) and this protocol acknowledges NOTHING, so

      sent      the two messages left. The honest end of an unverified
                write — "done" would be a claim nobody has, and unlike the
                matrix there is no debounced readback behind this one: a
                re-read is another ~690-message dump, asked for by a person.
      refused   nothing left. The gate was shut, the block for that formula
                is not held (the `ccFormSel` cursor cannot be TRUSTED to be
                anywhere in particular, so a poke without a matching read in
                hand would write into whichever formula the cursor happened
                to hold), or the id is outside the decoded, editable set.

    A RECALL IS THE ONLY UNDO, and the cursor does not survive one — the
    engine drops the held block whole after a recall that follows any write,
    so the panel cannot keep describing a formula the recall has already put
    back.

    `selector` and `poke_id` name what was (or was not) written; `note` is
    one sentence for the panel, built where the fact is known.
    """

    state: str = "refused"
    selector: int = 0
    poke_id: int = 0
    note: str = ""


@dataclass(frozen=True)
class ConfigWrite(Event):
    """What became of an attempt to change one stream-20 CONFIG id — the
    CONFIG editor's own feedback, `FormulaWrite`'s twin one stream over.

    THE FIRST REFUSAL IS THE GATE, and today it is the ONLY outcome:
    `config_fields.CONFIG_WRITES_VERIFIED` is False because no stream-20
    poke to any of the 24 editable ids has ever been verified on real
    hardware — `Engine.write_config_field` refuses everything before any
    other check while it stays that way, and
    `scripts/probe_config_params.py` run clean against the real
    instrument is what earns flipping it. The states are `FormulaWrite`'s
    exactly, and for the same reasons:

      sent      the two messages left. The honest end of an unverified
                write — this protocol acknowledges nothing.
      refused   nothing left: the gate is shut, the id is outside the 24,
                the value is off the wire, or the ordinary hardware gates
                (a scan, a recall underway, no instrument) said no.

    A RECALL IS THE EXPECTED UNDO — expected, not measured: whether a
    preset load restores these ids is exactly what the probe's own `undo`
    rung exists to answer, and this docstring gets to say "measured" only
    after it has run.

    `poke_id` and `value` name what was (or was not) written; `note` is one
    sentence for the panel, built where the fact is known.
    """

    state: str = "refused"
    poke_id: int = 0
    value: int = 0
    note: str = ""


@dataclass(frozen=True)
class SettingApply(Event):
    """How far recalling a SAVED SETTING has got — `core/setting_apply.py`.

      waiting   the preset was recalled; nothing is sent until ITS
                configuration dump has landed.
      applying  that dump landed and the differences are going out.
      done      every difference went; `name` is now the applied setting.
      aborted   it stopped and sends nothing more — a recall, a scan, a
                disconnect, a refusal, or a wait past its patience. `note`
                says which, and which phase it had reached, so the panel can
                say the setting was only partly applied.
    """

    state: str = "waiting"
    name: str = ""
    note: str = ""


@dataclass(frozen=True)
class KeyboardState(Event):
    """What is under the hands right now: every sounding note, lowest first.

    PUBLISHED AT MOST ONCE A TICK, AND ONLY WHEN IT MOVED. The MPE stream is
    ~100 messages a second while somebody plays, and this bus is synchronous —
    an event per message would fan a hundred a second straight into the panel's
    own event loop. The engine asks `Keyboard.take_change()`, so a preset dump's
    ~600 messages produce nothing at all and a still keyboard produces nothing
    for as long as it is still.

    EMPTY IS A STATEMENT. A recall lets go of everything before the device has
    said anything, so the tuple going empty is how the surface learns that what
    it was drawing belongs to the preset just left.
    """

    voices: tuple[Voice, ...] = ()

    #: The moment this state describes, on the ENGINE'S injected clock — the
    #: same one `Voice.started_at` is stamped from. It is here so that a
    #: reader can work out how OLD a voice is without inventing a clock of its
    #: own: `time.monotonic()` in a model would disagree with `started_at`
    #: under every test that drives the engine with a fake `now`, and would
    #: disagree by an unbounded amount rather than visibly.
    at: float = 0.0


# ── The library ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class LibraryChanged(Event):
    """Something the browser DISPLAYS is different; reload the model.

    Deliberately not emitted for a fresh snapshot. The idle poll brings a dump
    every ten seconds whose values drift constantly, and rebuilding a
    several-hundred-item model for a difference nobody can see is how a surface
    comes to stutter for no reason. See `store.RecordResult.changed` / `fresh`.
    """


@dataclass(frozen=True)
class ScanProgress(Event):
    """Where the panel's own preset scan has got to.

    Published once per SLOT and not once per tick: the ETA is recomputed from
    the clock every time, so republishing at frame rate made the remaining time
    tick down continuously while nothing had happened — a number that moves for
    its own sake reads as activity and is impossible to take in.

    `blocked` is why a scan REFUSED to start, and it is a field rather than a
    log line because a button that does nothing and says nothing is
    indistinguishable from a dead control.
    """

    running: bool = False
    done: int = 0
    total: int = 0
    found: int = 0
    eta: int = 0
    name: str = ""
    mode: str = ""
    blocked: str = ""


# ── The clock master ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class ClockState(Event):
    """Tempo, transport and the beat indicator.

    All three together, because setting a tempo now STARTS the clock — there is
    no tempo message in MIDI, tempo IS the rate of the pulse train — so the
    readout and the running state have to move in one publication or the panel
    can show the old number against the new state for a frame.
    """

    bpm: float = 120.0
    running: bool = False
    beat: int = 0


# ── The looper (first rung) ───────────────────────────────────────────────────

@dataclass(frozen=True)
class LooperState(Event):
    """The looper's transport, published whenever it moves.

    docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md §3 (record,
    play back) and §4 (stacking — implemented 2026-08-06). No clock, no
    decoded event model (§5) — both remain deferred. RAM only — `Engine`
    holds every take for the life of the session and nothing here is
    persisted, so a restart empties `take_count` back to zero.

    `playing` IS "IS ANYTHING IN THE PLAYING SET" — `bool(playing_takes)`,
    kept as its own field rather than derived by every reader, matching the
    shape every other boolean in this dataclass already has. `playing_takes`
    is the full set, 0-based, in ascending order; a surface that has not been
    taught about stacking can keep reading `playing` alone and see exactly
    the first rung's own behaviour.

    `position_s`/`duration_s` describe ONE take — `active_take`, the most
    recently touched one (by `looper_select` OR `looper_toggle_take`) — not
    the whole playing set: §6's placeholder transport shows one timeline, and
    a picture of several simultaneous positions is a UI question this rung
    does not attempt. While recording, both describe the recording itself.
    `onsets` is `looper.note_onsets()` for `active_take`, a display-only
    list — not a decoded event model, see that function's own docstring —
    for the placeholder UI named in the design's §6 rather than the timeline
    sketch itself.
    """

    recording: bool = False
    playing: bool = False
    #: Every take index currently in the playing set, ascending. `()` when
    #: nothing is playing — `playing` says the same thing as a plain bool,
    #: this says WHICH.
    playing_takes: tuple[int, ...] = ()
    take_count: int = 0
    #: Which take is armed, or most recently touched — 0-based, or None if no
    #: take has been made or none is selected. NOT the same question as
    #: `playing_takes`: a take can be selected without playing, and can play
    #: without being the one currently selected.
    active_take: int | None = None
    position_s: float = 0.0
    duration_s: float = 0.0
    onsets: tuple[tuple[int, float], ...] = ()


# ── The bus ───────────────────────────────────────────────────────────────────

Subscriber = Callable[[Event], None]


class EventBus:
    """Synchronous fan-out. No queue, no threads, no ordering question."""

    def __init__(self) -> None:
        self._subscribers: list[Subscriber] = []

    def subscribe(self, subscriber: Subscriber) -> None:
        self._subscribers.append(subscriber)

    def publish(self, event: Event) -> None:
        """Hand one event to every subscriber, in subscription order.

        A SUBSCRIBER THAT RAISES DOES NOT TAKE THE OTHERS WITH IT, for the same
        reason the scheduler catches: on this appliance the panel IS the X
        session, and one traceback out of one model must not stop the rest of
        the surface being told what happened. It is LOUD — the traceback goes to
        the log — because a subscriber that silently stops working is a panel
        that silently stops updating.
        """
        for subscriber in list(self._subscribers):
            try:
                subscriber(event)
            except Exception:
                log.exception("a subscriber raised on %s; the rest still hear it",
                              type(event).__name__)


# ── The initial paint ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class EngineSnapshot:
    """Everything a view built after the engine started needs to draw itself.

    It exists because "replay every event" is not something an event bus should
    have to promise, and because `render_ui.py` constructs a surface at a chosen
    state without driving the instrument at all.
    """

    connected: bool = False
    port_name: str = ""
    #: The SESSION'S identity, not the latest capture's — see `DeviceIdentity`.
    #: Empty until a dump has stated it, which is every session's first ~1.5 s.
    identity: str = ""
    #: The session's last DSP load report, dsp# -> 4% units — see `DspLoad`.
    #: Empty until a recall has been answered, which may be the whole session:
    #: only OUR recalls provoke the trio, so a player who only ever touches
    #: the instrument's own panel never supplies one.
    dsp_usage: dict[int, int] = field(default_factory=dict)
    reading: bool = False
    stale: dict[str, bool] = field(default_factory=dict)
    values: dict[str, Reading] = field(default_factory=dict)
    #: See `Homes`.
    homes: dict[str, int] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    preset_name: str = ""
    author: str = ""
    tags: tuple[str, ...] = ()
    slider_macro: int | None = None
    ribbon: dict = field(default_factory=dict)
    patch: dict = field(default_factory=dict)
    #: The formula block this session has read, if any. A surface built after
    #: a read must show it, and `render_ui.py` seeds one without an instrument
    #: anywhere — the same two consumers `keyboard` below exists for.
    formula: FormulaRead = FormulaRead()
    #: What is sounding. A view built mid-performance has heard no events at
    #: all, and `render_ui.py` constructs one without an instrument anywhere.
    keyboard: tuple[Voice, ...] = ()
    clock: ClockState = ClockState()
    scan: ScanProgress = ScanProgress()
    #: The looper's transport, RAM only — see `LooperState`. A surface built
    #: mid-session has heard no `LooperState` events at all, and this is what
    #: `render_ui.py` seeds a SEQ page from with no instrument anywhere.
    looper: LooperState = LooperState()
