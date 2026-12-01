################################################################################
# current_preset.py — who the loaded preset is.
#
# ─── `None` MEANS "THIS DID NOT SAY", AND "" MEANS "THERE IS NONE" ──────────
#
# A dump is a PARTIAL STATEMENT, and this model is where that doctrine reaches
# the surface. A preset change sends a ~20-message announcement carrying the
# name and a TRUNCATED tag line, and only then the ~650-message configuration
# carrying the author, the macro labels and the matrix. Both are `PresetIdentity`
# events; the announcement simply leaves fields as `None`.
#
# So `set_identity` distinguishes "the author is empty" from "this burst did not
# mention the author". Collapse the two and the credit is wiped off the panel
# for the second between the bursts — a blank where the right answer was
# already showing, which is worse than the delay it was meant to fix.
#
# ─── NAME AND INFO NOTIFY SEPARATELY, AND IT IS THE SAME SPLIT AS `Stale` ───
#
# The name arrives in the announcement; the credit and the tags arrive with the
# config. They hide behind different staleness facets for exactly that reason,
# and one signal for both would rebuild twelve tag chips every time an
# announcement landed — once per preset change, per preset change.
#
# ─── THE ADDRESS IS PUSHED IN, NOT LOOKED UP ────────────────────────────────
#
# A dump reports what is loaded and never where it came from, so an address is
# something the DATABASE supplies against the name — and no model may reach a
# store: `wiring.py` is the one file that knows both sides. That is what keeps
# this object testable by setting a property and reading a signal, with no
# engine, no instrument and no store anywhere.
#
# It also has to be able to say NO. A preset learned from a dump but never
# scanned has no slot, so there is nowhere to reload it from, and `canRestore`
# is False rather than a button that fails when it is pressed. Reporting a
# guessed slot would be worse still: this bank has actually had an off-by-one in
# preset addressing, and a wrong number here is exactly what somebody would
# consult while diagnosing it.
#
# ─── THE MATRIX GEOMETRY IS PUBLISHED, NOT MIRRORED ─────────────────────────
#
# Packing stays in Python — it is testable without a GUI and at 9.42 ms on the
# Pi it must stay off the tap path — but the numbers it packs AGAINST are
# layout, and layout has one home. v1 keeps `ROW_HEIGHT`, `CAPTION_HEIGHT`,
# `BLOCK_GAP` and `COLUMNS` in Python as constants MIRRORING QML values, kept in
# step by source-text regexes in a test. That is a good test of a bad
# arrangement: the packing is only as good as its idea of how tall a row is, and
# getting it wrong clips the last line of every column away with no error and no
# warning. Here QML reads the packer's own numbers and there is nothing to keep
# in step. (The regexes go with v1's PatchDetail, at B5.)
################################################################################

from PySide6.QtCore import Property, QObject, Signal, Slot

from ...core import matrix_view
from ...core import tags as preset_tags


def transpose_label(semitones: int) -> str:
    """`CurrentPreset.transposeLabel`'s wording, testable without Qt."""
    if not semitones:
        return ""
    sign = "+" if semitones > 0 else "\u2212"
    size = abs(semitones)
    return (f"{sign}{size // 12} OCT" if size % 12 == 0
            else f"{sign}{size} ST")

class CurrentPreset(QObject):
    """The loaded preset's identity, address, badge and patch.

    Registered as `CurrentPreset` under `import Osmose`. Wired by `wiring.py`
    from `PresetIdentity`, `Ribbon`, `PatchDetail` and `SliderMacro`, and from
    the matching fields of `EngineSnapshot`.
    """

    #: How many tag chips the preset panel can show — one row of twelve.
    #:
    #: ONE NUMBER, and QML binds to it. v1 declares it here AND as
    #: `readonly property int slots: 12` in Main.qml, matched by a test that
    #: compares source text — because QML clips silently and Python pads
    #: silently, so a mismatch shows up as neither.
    TAG_SLOTS = 12

    #: What an unplaced, unknown preset's address looks like. Every field
    #: present, so a binding never reads `undefined` on a preset the database
    #: has never heard of.
    NO_ADDRESS = {"known": False, "placed": False, "bank": -1, "program": -1,
                  "favourite": False, "category": "", "categoryName": ""}

    nameChanged = Signal()
    infoChanged = Signal()
    addressChanged = Signal()
    ribbonChanged = Signal()
    patchChanged = Signal()
    sliderChanged = Signal()
    settingChanged = Signal()
    applyNoteChanged = Signal()
    #: Save the loaded preset's present state under this name. Connected to
    #: `engine.save_setting` by the wiring — the model cannot reach an engine.
    settingSaveRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._name = ""
        self._author = ""
        self._tags: tuple[str, ...] = ()
        self._address = dict(self.NO_ADDRESS)
        self._ribbon: list[dict] = []
        self._patch: dict = {}
        self._slider_macro = ""
        self._setting = ""
        self._apply_note = ""

    # ── Identity ─────────────────────────────────────────────────────────

    @Property(str, notify=nameChanged)
    def name(self) -> str:
        return self._name

    @Property(str, notify=infoChanged)
    def author(self) -> str:
        return self._author

    @Property(list, notify=infoChanged)
    def tagChips(self) -> list[dict]:
        """The loaded preset's tags, expanded and ordered for the panel.

        Category first, because it is what the preset IS; the rest follow in
        the order the device listed them. The panel fits `TAG_SLOTS` and presets
        carry up to thirteen, so the overflow is real and is SAID — an empty
        code marks the chip that says it, and it is drawn in neutral ink
        because it stands for no one tag.

        A code the library cannot expand is KEPT. `BF`, `OG` and `SC` are all in
        the real library, and a panel that drops what it does not understand is
        confidently incomplete.
        """
        def described(code: str) -> dict:
            return {"code": code, "name": preset_tags.expand(code),
                    "group": preset_tags.GROUP_OF.get(code, "")}

        tags = list(self._tags)
        first = [t for t in tags if preset_tags.GROUP_OF.get(t) == "Category"]
        ordered = first + [t for t in tags if t not in first]

        if len(ordered) > self.TAG_SLOTS:
            shown = [described(t) for t in ordered[:self.TAG_SLOTS - 1]]
            hidden = len(ordered) - self.TAG_SLOTS + 1
            return shown + [{"code": "", "group": "", "name": f"+{hidden} more"}]
        return [described(t) for t in ordered]

    @Property(list, notify=infoChanged)
    def tagGroups(self) -> list[dict]:
        """The same tags gathered into Haken's five groups, for the detail.

        Matrix and Setting appear here and nowhere else — "what is this patch
        made of" is the one question they answer, and it would be noise at chip
        size.
        """
        return preset_tags.grouped(self._tags)

    @Property(int, constant=True)
    def tagSlots(self) -> int:
        return self.TAG_SLOTS

    def set_identity(self, name: str | None = None, author: str | None = None,
                     tags: tuple[str, ...] | None = None) -> None:
        """Apply what one burst said. `None` on a field means IT DID NOT SAY.

        See the header. This is the whole of how an announcement and the config
        behind it compose into one picture rather than fighting over it.
        """
        moved_name = name is not None and name != self._name
        moved_info = ((author is not None and author != self._author)
                      or (tags is not None and tuple(tags) != self._tags))
        if not moved_name and not moved_info:
            return

        # Fields first, then signals — same reason as `Stale.set_facets`: a
        # handler for `nameChanged` that reads `tagChips` must see the state
        # that caused the emission.
        if name is not None:
            self._name = name
        if author is not None:
            self._author = author
        if tags is not None:
            self._tags = tuple(tags)

        if moved_name:
            # Another preset: the setting and its note were about the last one.
            self._set_setting("", "")
            self.nameChanged.emit()
        if moved_info:
            self.infoChanged.emit()

    # ── Where it lives ───────────────────────────────────────────────────

    @Property("QVariant", notify=addressChanged)
    def address(self) -> dict:
        """Where the loaded preset lives, and whether we know at all.

        `known` is whether the database has a row for this name; `placed` is
        whether that row carries a slot. Both are reported rather than folded
        together, because they are different answers: "never seen" and "seen,
        never scanned" lead to different things a person can do next.
        """
        return dict(self._address)

    @Property(bool, notify=addressChanged)
    def canRestore(self) -> bool:
        """Whether there is a slot to reload the loaded preset FROM."""
        return bool(self._address["placed"])

    def set_address(self, **fields) -> None:
        """The whole address at once. Anything left out reverts to NO_ADDRESS.

        Deliberately NOT a partial merge, where `set_identity` is one. An
        address describes one preset completely, and the failure to avoid is
        the PREVIOUS preset's slot standing beside this one's name — which is
        what a merge produces the moment a field goes unmentioned. `set_identity`
        merges because a dump genuinely arrives in two parts; an address is
        computed in one place from one row and never arrives in halves.
        """
        unknown = set(fields) - set(self.NO_ADDRESS)
        if unknown:
            raise KeyError(f"no such address field: {sorted(unknown)}")
        merged = {**self.NO_ADDRESS, **fields}
        if merged != self._address:
            self._address = merged
            self.addressChanged.emit()

    # ── The badge ────────────────────────────────────────────────────────

    @Property(list, notify=ribbonChanged)
    def ribbon(self) -> list[dict]:
        """The loaded patch as sixty-one stripes — see `core/ribbon.py`.

        SEPARATE FROM `patch`, and on the critical path where that deliberately
        is not: the badge is drawn directly above the preset's name and has to
        be right in the frame the name appears in.
        """
        return list(self._ribbon)

    def set_ribbon(self, stripes) -> None:
        """Guarded by the caller on the dump having carried the CONFIGURATION,
        and never on whether it found any cells — a preset whose matrix is
        genuinely empty must clear the badge, or it wears the previous preset's
        insignia for as long as it is loaded."""
        drawn = [{"column": s.column, "section": s.section, "lit": s.lit,
                  "sources": s.sources, "muted": s.muted} for s in stripes]
        if drawn != self._ribbon:
            self._ribbon = drawn
            self.ribbonChanged.emit()

    # ── The patch detail, and the geometry it is packed against ──────────

    @Property("QVariant", notify=patchChanged)
    def patch(self) -> dict:
        """The last dump's own account of itself — see `core/state.py`."""
        return dict(self._patch)

    def set_patch(self, patch: dict) -> None:
        if patch != self._patch:
            self._patch = dict(patch)
            self.patchChanged.emit()

    @Property(str, notify=patchChanged)
    def transposeLabel(self) -> str:
        """The preset's transposition, for the two badges that state it —
        "" when it has none or the patch has not said. Whole octaves read as
        octaves (`-1 OCT`), anything else in semitones (`+4 ST`); the minus
        is U+2212, the sign and not a hyphen."""
        return transpose_label(self._patch.get("transpose", 0))

    @Property("QVariant", constant=True)
    def matrixView(self) -> dict:
        """The packer's own numbers, so QML does not keep a second copy."""
        return {"columns": matrix_view.COLUMNS,
                "rowHeight": matrix_view.ROW_HEIGHT,
                "captionHeight": matrix_view.CAPTION_HEIGHT,
                "blockGap": matrix_view.BLOCK_GAP,
                "band": matrix_view.COLUMN_HEIGHT}

    # ── The mod slider ───────────────────────────────────────────────────

    @Property(str, notify=sliderChanged)
    def sliderMacro(self) -> str:
        """Parameter id of the macro the mod slider drives, or "".

        Worth showing because it is the one macro that moves without anybody
        touching the panel. Read out of the matrix rather than chosen — the
        slider is permanently linked to pedal input 2.
        """
        return self._slider_macro

    def set_slider_macro(self, param_id: str | None) -> None:
        value = param_id or ""
        if value != self._slider_macro:
            self._slider_macro = value
            self.sliderChanged.emit()

    # ── The saved setting ────────────────────────────────────────────────

    @Property(str, notify=settingChanged)
    def setting(self) -> str:
        """The saved setting the loaded preset wears, or "" for none."""
        return self._setting

    @Property(str, notify=applyNoteChanged)
    def applyNote(self) -> str:
        """Why the last apply stopped, or why the last save was refused."""
        return self._apply_note

    def set_setting_apply(self, state: str, name: str = "",
                          note: str = "") -> None:
        """One `SettingApply`: only a FINISHED apply names the setting, and
        only an aborted one carries a note."""
        if state == "done":
            self._set_setting(name, "")
        elif state == "aborted":
            self._set_setting("", note)
        else:
            self._set_setting("", "")

    def set_applied_setting(self, name: str) -> None:
        """A setting was just SAVED from this state, so it is the one worn."""
        self._set_setting(name, "")

    def set_apply_note(self, note: str) -> None:
        self._set_setting(self._setting, note)

    def clear_setting(self) -> None:
        self._set_setting("", "")

    def _set_setting(self, name: str, note: str) -> None:
        moved_setting = name != self._setting
        moved_note = note != self._apply_note
        self._setting, self._apply_note = name, note
        if moved_setting:
            self.settingChanged.emit()
        if moved_note:
            self.applyNoteChanged.emit()

    @Slot(str)
    def saveSetting(self, name: str) -> None:
        """ASKED FOR, never done here — and it answers nothing to QML. A
        refusal comes back as `applyNote`, which the panel already draws."""
        self.settingSaveRequested.emit(name)
