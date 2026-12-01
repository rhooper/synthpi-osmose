################################################################################
# wiring.py — the one file that knows both the engine's events and the models'
# setters.
#
# ─── WHY IT IS ONE FILE ──────────────────────────────────────────────────────
#
# A model that subscribed to the bus itself would have to import `osmose.core`,
# and then every model would be testable only with an engine standing behind it.
# As it is, `Device` is five properties and a dict; you set it and read a signal.
# And the core stays a package that has never heard of Qt: `test_layering.py`
# fails the build if anything under `core/` so much as names PySide6.
#
# The cost is that this file has to be complete. An event with no line here is
# a surface that silently stops updating — which is why `_HANDLERS` is a dict
# keyed by exact type and `test_wiring.py` asserts that every event class
# `core.events` declares is either handled or on `IGNORED` with a reason.
# Forgetting is the failure mode this whole design is trying to remove.
#
# ─── IT GROWS PER STAGE, AND SAYS WHICH ─────────────────────────────────────
#
# B1 wires `Device` and `Transport`, because those are what the header reads.
# `IGNORED` names everything else with the milestone that claims it, so the
# difference between "not wired yet" and "deliberately carries no surface
# state" is written down rather than inferred from an absence.
################################################################################

import time

from ..core import events as ev
from ..core import ribbon
from ..core import tags as preset_tags
from ..core.engine import Engine
from ..log import logger
from .registry import Singletons

log = logger("ui")

#: Events with no line in `_HANDLERS`, and why. Each entry is either a
#: milestone that will claim it or a reason it never will.
IGNORED: dict[type, str] = {
    ev.SyncExpired: "B6 — the surface has nothing to show for it yet. The "
                    "engine has already logged it and the reading indicator "
                    "moves through SyncState, so nothing is lost meanwhile.",
    ev.DspLoad: "the header's 2px load bar it fed was removed 2026-08-06 at "
                "the owner's request — display only. The decode and the "
                "event stay: CC 114 DSP-usage-out is part of the documented "
                "protocol surface (docs/OSMOSE_MIDI_PROTOCOL.md § The DSP "
                "load) with an independent reader in probe_favourite.py's "
                "differ, so nothing here should re-grow a UI without reason.",
}


class Wiring:
    """Subscribes to one engine, drives one set of models. Nothing else.

    Holds a reference to the engine only so that the surface can talk BACK —
    `ViewState.browsing` feeds `engine.set_browsing`, which is the core's idle
    poll precondition. That direction matters as much as the other: browsing
    touches nothing on the panel, so the idle timer counts it as idle and polls,
    and a dump takes ~1.4 s — regularly still on the wire when the recall goes
    out, describing the preset you just LEFT.
    """

    #: One frame, in milliseconds. See `_on_recall_requested` for why a recall
    #: waits for one — it is not a performance hack.
    RECALL_DEFER_MS = 16

    def __init__(self, engine: Engine, models: Singletons, *,
                proxied: bool = False):
        self._engine = engine
        self._models = models
        #: ONE pending recall, whichever kind: a preset's address, or a saved
        #: setting's id. A later tap in the same frame replaces an earlier one,
        #: so two taps are never two recalls.
        self._pending_recall: tuple[int, int] | int | None = None
        #: `offline` — the control socket's third mode. See `set_frozen`.
        self._frozen = False
        #: A preset change has been announced and its patch has not arrived
        #: yet. See `_on_identity`: the name comes ~1.4 s before the matrix
        #: does, so where to open the grid's window cannot be decided until the
        #: configuration burst lands.
        self._matrix_reopen = False

        engine.events.subscribe(self.dispatch)
        # THE MIDI RING, HANDED OVER RATHER THAN EVENTED. It is not state the
        # engine publishes — it is a buffer the transports fill from their own
        # threads, and the INFO view's WIRE pane reads it directly on the tick.
        # `None` when the shell built none (`--ring-mb 0`), which the pane
        # draws as its own notice rather than as an empty wire.
        #
        # `proxied` RIDES ALONG rather than living on the engine or the
        # ring: it is a fact about THIS PROCESS's transport configuration
        # (`--proxy`/`--proxy-socket`, `build_shell`'s own arguments), not
        # about the ring object itself, which cannot tell a proxied session
        # apart from a genuinely quiet local one — both hand it zero
        # messages forever. `build_shell` is where that fact already lives
        # (`resolve_proxy`'s own output), so it is threaded through here
        # rather than reconstructed.
        models.wire.attach(engine.ring, proxied=proxied)
        # THE SPECTROGRAM SCREENSAVER PIECE reads the same ring through its
        # OWN small model — not `Wire`, which already owns one cursor and one
        # set of filter chips for the WIRE pane; see `Spectrogram`'s own
        # header for why sharing would mean the two fight over what "the
        # next unread record" is. `proxied` is not threaded here: the piece
        # is silenced by `Spectrogram.available` alone (see
        # `Screensaver.qml`'s `silent()`), and a proxied session's ring is
        # `available` exactly like a genuinely quiet local one — the same
        # "real object, permanently empty" state `Wire.proxied` exists to
        # describe in words this piece has no caption to draw.
        models.spectrogram.attach(engine.ring)
        models.view.browsingChanged.connect(engine.set_browsing)
        models.params.valueRequested.connect(engine.set_value)
        models.library.recallRequested.connect(self._on_recall_requested)
        models.library.favouriteRequested.connect(engine.set_favourite)
        models.library.browseRequested.connect(self._on_browse_requested)
        # SAVED SETTINGS. Recall and save are the engine's, since they send or
        # read live state (and a recall waits one frame, like a preset's); rename and delete are the OWNER'S DATA in the store
        # and nothing on the wire, so the wiring does those itself and then
        # re-reads — nothing publishes `LibraryChanged` for them.
        models.library.settingRecallRequested.connect(
            self._on_setting_recall_requested)
        models.library.settingRenameRequested.connect(self._on_setting_rename)
        models.library.settingDeleteRequested.connect(self._on_setting_delete)
        models.current.settingSaveRequested.connect(self._on_setting_save)
        models.device.rereadRequested.connect(engine.resync)
        # THE WRITES INTO THE PATCH, and they go the same way every other
        # command does — model signal, wiring, engine — so the recall gate is
        # consulted in the one place it lives and nothing bypasses the router.
        # There were three of these on 2026-08-03, where for the whole of the
        # editor's life there had been one: the mute was the only form MEASURED
        # on this instrument until `probe_matrix_write.py` ran `nudge` and then
        # `commit`, and neither the value nor the step is drawn from the header
        # alone any more.
        models.matrix.muteRequested.connect(engine.set_cell_mute)
        models.matrix.valueRequested.connect(engine.set_cell_value)
        models.matrix.stepRequested.connect(engine.nudge_cell)
        models.matrix.verifyRequested.connect(engine.verify_patch)
        # ...AND THE ONE READ THE MATRIX CAN ASK FOR — the grid's FORMULA
        # button, the MODULES drill-in and the FORMULAS view's browse all ask
        # through this one signal, the identical `ccFormSel` cursor mechanism.
        models.matrix.formulaRequested.connect(engine.request_formula)
        # ...AND, SINCE 2026-08-06, THE ONE FORMULA WRITE — the FORMULAS
        # view's field editor, Part B of the formula editor design. The same
        # doctrine as the patch writes above: model signal, wiring, engine —
        # so the recall gate, the held-block address check and the editable-id
        # refusal are all consulted where they live.
        models.matrix.formulaWriteRequested.connect(engine.write_formula)
        # ...AND THE CONFIG EDITOR'S OWN WRITE, 2026-08-09 — same doctrine,
        # one stream over, WITH ONE DIFFERENCE THAT IS THE POINT: the engine
        # end of this connection is gated on `config_fields.
        # CONFIG_WRITES_VERIFIED`, which is False because no stream-20 poke
        # to the editor's 24 ids has ever been verified on hardware. Until
        # `probe_config_params.py` runs clean on the Pi, everything crossing
        # this wire ends in a refused `ConfigWrite`, never a MIDI message.
        models.matrix.configWriteRequested.connect(engine.write_config_field)
        # THE STASH. `push` needs a wall-clock stamp for the eye and the engine
        # runs on an INJECTED monotonic clock, so the stamp is made here rather
        # than in the core — the same separation the flare's `at` keeps, from
        # the other side. It is display only and reaches no arithmetic.
        models.stash.pushRequested.connect(
            lambda: engine.stash_push(time.strftime("%H:%M:%S")))
        models.stash.loadRequested.connect(
            lambda index: engine.stash_apply(index, take=False))
        models.stash.popRequested.connect(
            lambda index: engine.stash_apply(index, take=True))
        models.stash.dropRequested.connect(engine.stash_drop)
        models.device.scanRequested.connect(engine.begin_scan)
        models.device.scanCancelled.connect(engine.cancel_scan)
        models.transport.tempoRequested.connect(engine.set_tempo)
        models.transport.runningRequested.connect(engine.set_clock_running)
        models.transport.tapRequested.connect(engine.tap)
        # THE LOOPER (§3's first rung, §4's stacking). Same doctrine as the
        # clock master three lines up — a request, never an action taken
        # here. `toggleTakeRequested` is stacking's own command: it
        # ADDS/REMOVES a take from the playing set rather than replacing a
        # single selection, unlike `playRequested`/`selectRequested`.
        models.looper.recordToggleRequested.connect(engine.looper_record_toggle)
        models.looper.playRequested.connect(engine.looper_play)
        models.looper.stopRequested.connect(engine.looper_stop)
        models.looper.selectRequested.connect(engine.looper_select)
        models.looper.toggleTakeRequested.connect(engine.looper_toggle_take)

        self.adopt(engine.snapshot())

    # ── `offline`: the surface stops being written to ────────────────────

    def set_frozen(self, frozen: bool) -> None:
        """Stop applying what the engine says, or start again.

        THE THIRD MODE, AND IT IS ONE LINE ON TOP OF THE SECOND. `yield`
        stops us SENDING (`Engine.set_outbound_paused`); `offline` stops us
        LISTENING too, in the only sense the surface has — the engine goes on
        collecting dumps and decoding the keyboard, and none of it reaches a
        model. The panel holds the picture it had.

        IT IS THE WIRING AND NOT THE ENGINE, deliberately. Freezing the engine
        would stop the collector, arm every backstop against a conversation
        nobody is having, and lose the dumps a remote client is presumably
        watching on the WIRE pane. Freezing the TRANSLATION stops exactly the
        thing the mode is about, which is the picture.

        UNFREEZING RE-ADOPTS rather than waiting for the next event. Whatever
        happened during the freeze was dropped, so a surface that simply
        resumed would keep showing the frozen picture until the idle poll
        brought a dump up to ten seconds later — which is a panel that looks
        broken for exactly as long as it takes somebody to stop watching.
        `adopt` is what a surface built mid-session already does.
        """
        frozen = bool(frozen)
        if frozen == self._frozen:
            return
        self._frozen = frozen
        log.info("surface %s", "FROZEN — remote control is offline"
                 if frozen else "live again; repainting from the engine")
        if not frozen:
            self.adopt(self._engine.snapshot())

    @property
    def frozen(self) -> bool:
        return self._frozen

    # ── The initial paint ────────────────────────────────────────────────

    def adopt(self, snapshot: ev.EngineSnapshot) -> None:
        """Take the engine's state as it stands, without waiting for events.

        A surface built after the engine started cannot replay what it missed,
        and an event bus should not have to promise that it could. It also lets
        `render_ui.py` construct a surface at a chosen state with no instrument
        anywhere.
        """
        device, transport = self._models.device, self._models.transport
        params, current = self._models.params, self._models.current
        device.set_seen(snapshot.connected, snapshot.port_name)
        device.set_identity(snapshot.identity)
        device.set_syncing(snapshot.reading)
        device.set_scan(**self._scan_fields(snapshot.scan))
        transport.set_clock(snapshot.clock.bpm, snapshot.clock.running,
                            snapshot.clock.beat)
        self._models.looper.set_state(snapshot.looper)
        # LABELS BEFORE VALUES. A macro's hue is read from the name the preset
        # gave it, so applying labels resyncs every page; doing it after the
        # values would emit a second, wider `dataChanged` over rows that had
        # just settled.
        params.apply_labels(dict(snapshot.labels))
        params.set_slider_macro(snapshot.slider_macro)
        params.apply({param_id: reading.value
                      for param_id, reading in snapshot.values.items()})

        current.set_identity(name=snapshot.preset_name, author=snapshot.author,
                             tags=snapshot.tags)
        # THROUGH `Params`, NOT STRAIGHT OFF THE SNAPSHOT. The two take
        # different things and both accept an int without complaint:
        # `Params.set_slider_macro` wants the macro NUMBER and spells the id
        # itself, `CurrentPreset.set_slider_macro` wants the ID. Handed the
        # number, `CurrentPreset` stored `"3"` where the live path
        # (`_on_slider`, below) stores `"macro_3"` — so the same instrument in
        # the same state described itself two ways depending on whether the
        # surface had been built before or after the dump arrived. Latent until
        # B5, because nothing drew it.
        current.set_slider_macro(params.slider_param_id)
        current.set_ribbon(ribbon.stripes(snapshot.ribbon))
        # ...and the editor's own view of the same cells, then `reopen()` —
        # which is right here and nowhere else in `adopt`: a surface built
        # against an engine that is already running has no preset change to
        # follow, so this IS the preset change as far as the window is
        # concerned. Without it the window sits at column 0 and the grid opens
        # empty on a preset that is fully patched.
        self._models.matrix.set_cells(snapshot.ribbon)
        # The engine's snapshot IS the loaded preset as the surface first
        # meets it, so it is also the RESET baseline — the orange changed-mark
        # diffs against this, never against the idle poll (which reports the
        # edits themselves and so would mark nothing for ever).
        self._models.matrix.set_baseline(snapshot.ribbon)
        self._models.matrix.reopen()
        # ...and whatever formula this session has already read. AFTER
        # `reopen()`, which drops the selection: the readout says which formula
        # it describes and the drawing compares, so the order cannot make it
        # wrong — but a surface rebuilt mid-session should show what the engine
        # holds rather than an empty block it would have to ask for again.
        self._models.matrix.set_formula(
            snapshot.formula.state, snapshot.formula.selector,
            dict(snapshot.formula.macros), snapshot.formula.ids,
            snapshot.formula.note, dict(snapshot.formula.config))
        # ...and the CONFIG editor's raw block, off the same patch dict
        # `set_patch` above already took — `_on_patch`'s own pairing,
        # restated here so a surface built mid-session edits against the
        # block the band is drawing.
        self._models.matrix.set_config(
            snapshot.patch.get("matrixConfig", {}))
        current.set_patch(snapshot.patch)
        # A surface built mid-performance has heard no KeyboardState at all,
        # and `render_ui.py` constructs one with no instrument anywhere —
        # `EngineSnapshot.keyboard` exists for exactly this consumer.
        self._models.voices.set_voices(snapshot.keyboard)
        self._reload_library()
        self._locate(snapshot.preset_name)
        # AFTER the identity, never before. `Stale` is one emission per recall
        # computed from what the seed managed to answer, so applying it first
        # would be overwritten by the very fields it is describing.
        self._models.stale.set_facets(dict(snapshot.stale))

    # ── The one entry point ──────────────────────────────────────────────

    def dispatch(self, event: ev.Event) -> None:
        """Everything the core has to say arrives here.

        A dict dispatch on the EXACT type rather than an `isinstance` ladder:
        every event is a frozen dataclass and an exact type is exactly what is
        meant. An ordered ladder would silently make a future subclass answer to
        its base, which is how a partial statement becomes a whole one.

        FROZEN MEANS DROPPED, NOT QUEUED. `offline` says the panel is holding
        the picture it had, and a queue drained on release would replay a
        minute of stale states over the surface one frame apart. `set_frozen`
        re-adopts the engine's snapshot instead, which is the one true
        statement about now.
        """
        if self._frozen:
            return
        handler = self._HANDLERS.get(type(event))
        if handler is not None:
            handler(self, event)
        elif type(event) not in IGNORED:
            # LOUD. An event nobody handles is a surface that has quietly
            # stopped updating, and the only tell would be a panel that looks
            # right and is out of date.
            log.warning("no wiring for %s — the surface will not show it",
                        type(event).__name__)

    def _on_device(self, event: ev.DeviceStatus) -> None:
        self._models.device.set_seen(event.connected, event.port_name)

    def _on_device_identity(self, event: ev.DeviceIdentity) -> None:
        # Only the engine's sticky per-connection copy speaks here — never a
        # dump directly — which is what keeps the device menu's line from
        # blanking on every volunteered collection. See `ev.DeviceIdentity`.
        self._models.device.set_identity(event.stated)

    def _on_sync(self, event: ev.SyncState) -> None:
        self._models.device.set_syncing(event.reading)

    def _on_scan(self, event: ev.ScanProgress) -> None:
        self._models.device.set_scan(**self._scan_fields(event))

    def _on_clock(self, event: ev.ClockState) -> None:
        self._models.transport.set_clock(event.bpm, event.running, event.beat)

    def _on_looper(self, event: ev.LooperState) -> None:
        self._models.looper.set_state(event)

    def _on_values(self, event: ev.ValuesChanged) -> None:
        """What the instrument says the controls hold. Every ring CLOSES.

        `Reading` carries more than a number — see `core/state.py` — but the
        surface's ring is the whole of what it can show today, and a `Reading`
        crossing into a model would be the core leaking into it.
        """
        self._models.params.apply({param_id: reading.value
                                   for param_id, reading in event.values.items()})

    def _on_labels(self, event: ev.LabelsChanged) -> None:
        self._models.params.apply_labels(dict(event.labels))

    def _on_slider(self, event: ev.SliderMacro) -> None:
        """Two consumers, and they want different things from one number.

        `Params` wants it to draw the link ring on the macro it moves;
        `CurrentPreset` wants the parameter id as text, for the patch detail's
        line about what the slider drives. Neither derives it from the other.
        """
        self._models.params.set_slider_macro(event.macro)
        self._models.current.set_slider_macro(
            self._models.params.slider_param_id)

    def _on_stale(self, event: ev.Stale) -> None:
        self._models.stale.set_facets(event.facets)

    def _on_identity(self, event: ev.PresetIdentity) -> None:
        """Name, author and tags — any of which this burst may not have said.

        The address is recomputed HERE and only here, because the name is the
        only key a dump gives us to look one up by, and it has just changed.
        """
        # BEFORE the setter, because the setter is what makes them equal. This
        # is the one place that can tell a preset CHANGE from a re-read of the
        # one already loaded, and the matrix editor's window and selection turn
        # on exactly that distinction — see `Matrix.reopen`.
        moved = event.name is not None and event.name != self._models.current.name
        self._models.current.set_identity(name=event.name, author=event.author,
                                          tags=event.tags)
        if moved:
            # THE SELECTION GOES NOW AND THE WINDOW WAITS, and the split is the
            # whole of it. A preset change is TWO bursts — a ~20-message
            # announcement carrying the NAME and, ~1.4 s later, the ~650-message
            # configuration carrying the MATRIX — so this handler runs with the
            # OUTGOING preset's cells still in the model.
            #
            # An address that meant `Direct1 -> OscFilF1` in the preset you just
            # left means something else now, so the band must stop describing it
            # at once: that is the same argument `Bridge.stale` makes about
            # every other reading on the surface.
            #
            # But `busiest_column` computed here would be computed from the old
            # patch, and `set_cells` deliberately never moves the window — so
            # nothing would ever correct it and the grid would open on a column
            # range chosen for the wrong sound, every time, looking perfectly
            # plausible. The flag is what carries the intention across to the
            # burst that can act on it.
            self._models.matrix.clearSelection()
            # ...and the RESET baseline goes with it: it described the preset
            # just left, and between now and the new preset's first cells
            # there IS no stored state to diff against — the grid marks
            # nothing and RESET's caption says "stored state unknown", which
            # is the visible form of this gap.
            self._models.matrix.clear_baseline()
            self._matrix_reopen = True
        if event.name is not None:
            self._models.library.set_current(event.name)
            self._models.stash.set_current(event.name)
            self._locate(event.name)

    def _on_library(self, _event: ev.LibraryChanged) -> None:
        """Something the browser DISPLAYS is different; re-read it.

        The one place the library is read after the first paint, and it is
        deliberately not emitted for a fresh snapshot: the idle poll brings a
        dump every ten seconds whose values drift constantly, and rebuilding a
        several-hundred-item model for a difference nobody can see is how a
        surface comes to stutter for no reason.

        The ADDRESS is recomputed too, and that is a gap B3 left open by name.
        `address.favourite` is read out of the row, and a star toggled in the
        browser changes exactly that — so without this line the patch detail's
        star and the browser's would disagree until the next dump, which is up
        to ten seconds of two controls showing the same fact differently.
        """
        self._reload_library()
        self._locate(self._models.current.name)

    def _on_setting_apply(self, event: ev.SettingApply) -> None:
        """How far applying a saved setting has got — see `CurrentPreset`."""
        self._models.current.set_setting_apply(event.state, event.name,
                                               event.note)

    def _on_ribbon(self, event: ev.Ribbon) -> None:
        """One event, two readers, and they want the SAME cells.

        The badge is a picture of what the patch does; the editor is what the
        patch is. Both come off `Dump.cells` and neither derives from the
        other, which is the whole reason they cannot come to disagree.

        `Matrix.set_cells` deliberately does not move the window — this event
        arrives every ten seconds off the idle poll, and a model that re-opened
        on each one would yank the grid out from under a finger twice a minute.
        The window moves only when `_on_identity` asked for it, and only HERE,
        because this is the first moment the NEW preset's cells exist: the name
        arrives ~1.4 s earlier, in the announcement, with the outgoing preset's
        patch still in the model.
        """
        self._models.current.set_ribbon(ribbon.stripes(event.cells))
        self._models.matrix.set_cells(event.cells)
        if self._matrix_reopen:
            self._matrix_reopen = False
            # THE FIRST CELLS OF THE NEW PRESET ARE THE RESET BASELINE — BUT
            # ONLY IF THE ENGINE SAYS NOTHING HAS TOUCHED THEM YET. For a
            # recall of a known slot this Ribbon is usually the SEED — the
            # cached recall-answer snapshot, the exact state a recall of the
            # same preset puts back (measured) — and for an unknown slot or a
            # front-panel change it is usually the answering configuration,
            # which also refreshes that cache. "Usually", because this used
            # to adopt WHATEVER Ribbon arrived next unconditionally: if the
            # preset's own config is delayed or dropped (`_publish_ribbon`
            # skips a dump whose cells match what was last shown) and an edit
            # lands first, THAT edit is what a later Ribbon reports, and it
            # would be adopted as "the stored state" — the orange mark
            # vanishing with the edit still on screen, RESET believing there
            # is nothing to undo. `event.clean`
            # (`Conversation.clean_since_identity`, cleared by the same
            # `note_user_send()` every edit already calls) is what tells the
            # two apart; refusing to set the baseline leaves it exactly as
            # honest as the gap right after the name changed — "stored state
            # unknown" — rather than silently wrong.
            #
            # The window and selection move regardless: these ARE the new
            # preset's own cells either way, and reopening has nothing to do
            # with whether the baseline can be trusted.
            if event.clean:
                self._models.matrix.set_baseline(event.cells)
            self._models.matrix.reopen()

    def _on_patch(self, event: ev.PatchDetail) -> None:
        """Held for B5's modal to draw.

        Wired now rather than left in `IGNORED` because the alternative is a
        model property fed by nothing, which is one step short of the fault
        this milestone exists to close. Asserted at the pixels by
        `tests/test_modals.py` and `tests/test_matrix_editor.py`.
        """
        self._models.current.set_patch(event.patch)
        # ...and the CONFIG editor's raw half of the same statement: the
        # packed columns above are for reading, `matrixConfig` is the block
        # the field table edits against. One event, two models, so the band
        # and its editor can never describe two different dumps.
        self._models.matrix.set_config(event.patch.get("matrixConfig", {}))

    def _on_formula(self, event: ev.FormulaRead) -> None:
        """What one of the preset's formulas is, and which macros drive it.

        THE SELECTOR TRAVELS WITH IT and is the whole point: `ccFormSel` is a
        cursor, so a readout that took the block without the number would be
        describing whichever formula the device happened to be on. The model
        stores both and the drawing compares — see `Matrix.formula`.

        Straight through, like `PatchWrite`: the `note` is built where the
        fact is known, because the wording of a negative is the part that goes
        quietly wrong when it is composed at the far end from a state.
        """
        self._models.matrix.set_formula(event.state, event.selector,
                                        dict(event.macros), event.ids,
                                        event.note, dict(event.config))

    def _on_formula_write(self, event: ev.FormulaWrite) -> None:
        """What became of a formula write — `_on_patch_write`'s twin, for the
        FORMULAS view's own status line. Straight through, same reason: the
        engine builds the sentence because the engine knows whether the gate
        was shut, the block was missing, or the messages left."""
        self._models.matrix.report_formula_write(event.state, event.note)

    def _on_config_write(self, event: ev.ConfigWrite) -> None:
        """What became of a CONFIG write — `_on_formula_write`'s twin one
        stream over. Today the verdict is always `refused` (the
        `CONFIG_WRITES_VERIFIED` gate is shut, and stays shut until
        `probe_config_params.py` has run on real hardware), and routing the
        refusal is exactly the point: the editor's status line must say WHY
        a commit did nothing rather than doing nothing quietly."""
        self._models.matrix.report_config_write(event.state, event.note)

    def _on_keyboard(self, event: ev.KeyboardState) -> None:
        """What is under the hands, for the voice lane on the arp page.

        Already gated to once a tick, and only when something moved, by the
        engine (`Keyboard.take_change`) — so this is the one handler that can
        run at up to sixty a second while somebody plays, and the model's
        whole shape is about making that affordable: expression that moved is
        `dataChanged` on three roles, and only a note beginning or ending
        resets the rows. See `models/voices.py`.
        """
        self._models.voices.set_voices(event.voices, event.at)
        # ...and the screensavers' strikes, off the same event.
        self._models.note_echo.set_voices(event.voices, event.at)

    def _on_stash(self, event: ev.StashChanged) -> None:
        """The parked patches moved. The whole list, every time — it is at most
        `stash.CAPACITY` long."""
        self._models.stash.set_entries(event.entries)

    def _on_patch_write(self, event: ev.PatchWrite) -> None:
        """What became of an attempt to change one patch point.

        Straight through: the engine builds the sentence because the engine is
        where the fact is known — a refusal knows whether the gate was shut or
        the port was gone, and a verdict knows which cell disagreed. Composing
        it at this end from the state alone is how the wording of a negative
        goes quietly wrong.

        `pending` GOES WITH IT, and that is what makes an edit visible. The
        instrument acknowledges nothing, so between the tap and the readback
        the only account of what a cell now holds is what was asked for — the
        panel shipped drawing `Dump.cells` alone, and MUTE was correctly sent,
        correctly verified and never lit.
        """
        self._models.matrix.report_write(event.state, event.note, event.pending)

    # ── Back the other way: what a finger asked the core to do ───────────

    def _on_recall_requested(self, bank: int, program: int) -> None:
        """Held for ONE FRAME, and it is not a performance hack.

        Qt paints no frame until the JS call stack unwinds, so a recall issued
        inside the tap handler keeps the browser on screen through everything it
        sets off — and that work is almost entirely unwanted, because it rebuilds
        a several-hundred-row model for a view that is one line from being
        destroyed. Deferring does not make the work faster; **it makes it not
        happen**, since by the time this runs the page has changed and a
        torn-down list has no binding left to re-evaluate.

        Dispatched from the shell's own 16 ms tick rather than from a timer of
        its own — §6.4 permits exactly two QTimers in the application, and this
        borrows one.
        """
        self._pending_recall = (bank, program)
        # The engine drops its own setting name on every recall. A recall of
        # the preset already loaded moves no name for the panel to notice.
        self._models.current.clear_setting()

    def _on_setting_recall_requested(self, setting_id: int) -> None:
        """A setting's tap waits ONE FRAME for the same reason a preset's does
        — see `_on_recall_requested` — and shares its one slot, so a preset
        tapped after a setting in the same frame wins, and the reverse."""
        self._pending_recall = setting_id
        self._models.current.clear_setting()

    # ── Saved settings: the three requests the wiring answers itself ─────

    def _on_setting_save(self, name: str) -> None:
        """Save, and say why not. `Engine.save_setting` answers None for every
        refusal and logs which; a slot returns nothing to QML, so the panel
        hears it as `applyNote`. A blank name is the one reason the wiring can
        name without asking, and it is said as it is."""
        current = self._models.current
        if not (name or "").strip():
            current.set_apply_note("a setting needs a name")
            return
        saved = self._engine.save_setting(name)
        if saved is None:
            current.set_apply_note("not saved: the preset is still loading, "
                                   "or has no slot")
        else:
            current.set_applied_setting(saved.name)

    def _on_setting_rename(self, setting_id: int, name: str) -> None:
        library, current = self._models.library, self._models.current
        old = library.setting_name(setting_id)
        try:
            renamed = self._engine.store.rename_setting(setting_id, name)
        except Exception as error:  # noqa: BLE001 — as `_reload_library`
            log.error("could not rename setting %s: %s", setting_id, error)
            renamed = False
        if not renamed:
            current.set_apply_note("that name is taken, or empty")
            return
        self._reload_settings()
        if old and old == current.setting:
            current.set_applied_setting(library.setting_name(setting_id))

    def _on_setting_delete(self, setting_id: int) -> None:
        library, current = self._models.library, self._models.current
        old = library.setting_name(setting_id)
        try:
            self._engine.store.delete_setting(setting_id)
        except Exception as error:  # noqa: BLE001 — as `_reload_library`
            log.error("could not delete setting %s: %s", setting_id, error)
            return
        self._reload_settings()
        if old and old == current.setting:
            current.clear_setting()

    def _on_browse_requested(self) -> None:
        """A tag chip asked for the browser. The model decided WHETHER; this
        decides where that is, which is a page and therefore `ViewState`'s.

        AND IT SHUTS WHATEVER ASKED. The patch detail is nearly the whole panel
        and one of its tag names is a way into the browser, so a page change
        with the modal still up is navigation nobody can see — and the browser
        underneath would be modal-disabled into the bargain. Dismissing every
        modal rather than the detail by name: any future modal that offers a
        tag inherits this, and there is exactly one thing this can mean.
        """
        view = self._models.view
        view.dismissModals()
        view.go(view.browsePage)

    def on_frame(self) -> None:
        """Called after `engine.tick()`, once per frame. See `timers.py`.

        AFTER the engine, deliberately: `engine.recall()` has no `now` of its
        own — a tap does not come from a frame — so it uses the instant of the
        last tick, and dispatching here makes that instant this frame's rather
        than the previous one's.
        """
        pending, self._pending_recall = self._pending_recall, None
        if pending is None:
            return
        if isinstance(pending, tuple):
            self._engine.recall(*pending)
        else:
            self._engine.recall_setting(pending)

    # ── The one place a model's field comes from the store ───────────────

    def _reload_library(self) -> None:
        """Read the whole library, and the two counts SQLite works out.

        The only place `store.ordered()` is called. A store that will not open
        must never stop the panel working — the browser is simply empty until it
        does — so this is loud in the log and harmless on screen, because an
        empty library and a broken one look identical there.
        """
        library = self._models.library
        if not self._engine.store.trustworthy:
            library.set_rows([])
            library.setSettings([])
            return
        try:
            library.set_rows(self._engine.store.ordered())
            library.set_slots(
                unscanned=len(self._engine.store.unscanned_slots()),
                empty=len(self._engine.store.empty_slots()))
        # A LIBRARY THAT WILL NOT READ LEAVES AN EMPTY BROWSER, never a dead
        # panel. Broad because the store raises a family — SQLAlchemy's own
        # errors, `UntrustedDatabase`, and a locked file on an SD card.
        except Exception as error:  # noqa: BLE001
            log.error("could not read the preset library: %s", error)
            library.set_rows([])
        self._reload_settings()

    def _reload_settings(self) -> None:
        """The owner's saved settings, beside the library they hang from.

        Its own failure, so a settings table that will not read leaves the
        presets the browser already has rather than emptying them.
        """
        library = self._models.library
        if not self._engine.store.trustworthy:
            library.setSettings([])
            return
        try:
            library.setSettings(self._engine.store.all_settings())
        except Exception as error:  # noqa: BLE001 — as `_reload_library`
            log.error("could not read the saved settings: %s", error)
            library.setSettings([])

    def _locate(self, name: str) -> None:
        """Where does the preset called `name` live? Asked of the database.

        A dump reports what is loaded and NEVER where it came from, so the name
        is the only key there is — and this is the one lookup in the whole
        wiring, because a model that reached a store would need one standing
        behind it in every test.

        A store that has already said it cannot be trusted is not asked again:
        otherwise every preset change writes another copy of the same error
        into the session log. It answers NO ADDRESS rather than raising, which
        is the honest reading — an untrustworthy database knows nothing about
        where anything is.
        """
        current = self._models.current
        row = None
        if name and self._engine.store.trustworthy:
            try:
                row = self._engine.store.get(name)
            # ...and the same for one lookup: no address is a state the
            # patch detail already draws.
            except Exception as error:  # noqa: BLE001
                log.error("could not look up %r: %s", name, error)
        if row is None:
            current.set_address()
            return
        # THE DUMP'S TAGS WIN over the stored ones: they describe what is
        # loaded right now, where the row may predate an edit.
        category = preset_tags.category_of(
            [chip["code"] for chip in current.tagChips if chip["code"]]
            or row.tags)
        current.set_address(
            known=True, placed=row.placed,
            bank=row.bank if row.placed else -1,
            program=row.program if row.placed else -1,
            favourite=row.favourite, category=category,
            categoryName=preset_tags.expand(category) if category else "")

    @staticmethod
    def _scan_fields(event: ev.ScanProgress) -> dict:
        return {"running": event.running, "done": event.done,
                "total": event.total, "found": event.found, "eta": event.eta,
                "name": event.name, "mode": event.mode, "blocked": event.blocked}

    _HANDLERS = {
        ev.DeviceStatus: _on_device,
        ev.DeviceIdentity: _on_device_identity,
        ev.SyncState: _on_sync,
        ev.ScanProgress: _on_scan,
        ev.ClockState: _on_clock,
        ev.LooperState: _on_looper,
        ev.ValuesChanged: _on_values,
        ev.LabelsChanged: _on_labels,
        ev.SliderMacro: _on_slider,
        ev.Stale: _on_stale,
        ev.PresetIdentity: _on_identity,
        ev.Ribbon: _on_ribbon,
        ev.PatchDetail: _on_patch,
        ev.PatchWrite: _on_patch_write,
        ev.FormulaRead: _on_formula,
        ev.FormulaWrite: _on_formula_write,
        ev.ConfigWrite: _on_config_write,
        ev.KeyboardState: _on_keyboard,
        ev.LibraryChanged: _on_library,
        ev.StashChanged: _on_stash,
        ev.SettingApply: _on_setting_apply,
    }
