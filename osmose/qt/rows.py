################################################################################
# rows.py — what a control is CALLED, what colour it is, and whether it applies.
#
# One pure function of (parameter map, values, labels, slider macro) to the row
# a control renders from. No Qt in this file, and no state of its own: it is
# arithmetic over the map, so it can be tested by calling it.
#
# ─── WHY IT IS ITS OWN FILE ──────────────────────────────────────────────────
#
# Two callers need it, and they must not disagree. `Params.pageModel` builds the
# v2 surface's rows; `BridgeAdapter._describe` builds v1's, which the A8 shell
# still drives until B7. A second copy of the label priority would drift within
# a fortnight — and drift here means the two surfaces show a DIFFERENT NAME for
# the same dial, which is precisely what the Stage B screenshot gate compares.
# The gate would report it as a rendering difference and send somebody into the
# QML.
#
# ─── THE THREE DERIVATIONS, AND WHY NONE OF THEM IS THE MAP'S OWN ANSWER ────
#
# **The label** has four sources in strict priority: what the PRESET called it,
# then what this FX ALGORITHM calls this dial, then the output stage's
# alternative, then the map's generic label. The middle two exist because CC
# 20–23, 95 and 96 are POSITIONAL — the same dial is "diffuse" for a reverb and
# "depth" for a mod delay — so "Dial 1" is accurate and useless, and because CC
# 90 is "Threshold" or "Drive" depending on the output stage.
#
# **The category** is what the control MEANS, which is what picks its hue. For
# an FX dial that changes with the algorithm, for the same reason its label
# does. For a MACRO it is read from the name the preset gave it — and only then:
# the map's own macro labels are roman numerals, which say nothing to group by,
# so a macro with no device-supplied name stays `macro` coral and nothing looks
# broken when there is nothing to know.
#
# **`unused`** is a dial this algorithm has not got, or a control the current
# output stage does not use. v1 dimmed them in place; the surface leaves them
# out of the row — a row of live controls should not contain furniture, and an
# empty square still asks to be read and still invites a finger. The FLAG stays
# here because the model is what filters, and it has to be able to tell.
################################################################################

from dataclasses import asdict, dataclass, field

from ..core import macro_meaning
from ..params.loader import Param, ParamMap

#: The FX page's colour when nothing has said otherwise.
DEFAULT_TINT = "#7786BD"


@dataclass(frozen=True)
class Row:
    """One control, as the surface needs it. Field names are the QML role names.

    A dataclass and not a dict, so that a typo in a role name is an
    `AttributeError` here rather than a `undefined` in a delegate.
    """

    id: str
    label: str
    widget: str
    lo: int
    hi: int
    value: int
    centred: bool
    provisional: bool
    unused: bool
    display: dict | None
    category: str
    linked: bool
    #: 7 or 14 — the parameter's DECLARED resolution, straight off `Param.bits`.
    #: STRUCTURAL: it never changes for a parameter, which is why it is a plain
    #: field carried in the initial data rather than something the delegate
    #: derives. A role a delegate is never told to re-read is a value the model
    #: has right and the drawing never asks for again.
    bits: int = 7
    options: list[dict] = field(default_factory=list)
    #: Where a double-tap puts the control: the parameter's DECLARED default,
    #: off `Param.default`. Structural, like `bits`. -1 is "none known", and
    #: a control holding it ignores the double-tap.
    home: int = -1

    def with_value(self, value: int) -> Row:
        """The same row holding a different number.

        Hand-written rather than `dataclasses.replace`, which walks the fields
        with `getattr` and cost 0.21 s of a 1.1 s profile on the Pi — a fifth of
        the whole seed, to change one integer. `test_rows.py` asserts this
        copies every field, so the shortcut cannot silently drop one.
        """
        return Row(self.id, self.label, self.widget, self.lo, self.hi, value,
                   self.centred, self.provisional, self.unused, self.display,
                   self.category, self.linked, self.bits, self.options,
                   self.home)


class Deriver:
    """The map, plus whatever the instrument has said about it so far.

    Held rather than passed as five arguments to every call, because every
    derivation needs most of them and the alternative is a signature nobody
    reads. It is still stateless in the sense that matters: it computes, it
    never notifies, and it owns nothing that outlives a repaint.
    """

    def __init__(self, param_map: ParamMap):
        self._map = param_map
        self.values: dict[str, int] = {p.id: p.default for p in param_map.params}
        self.labels: dict[str, str] = {}
        #: What each control held as the loaded preset LOADED; a parameter
        #: missing from it has no home, and a double tap on it does nothing.
        self.homes: dict[str, int] = {}
        self.slider_macro: str = ""

    # ── The FX algorithm, which renames and disables its neighbours ──────

    def selected_option(self, param_id: str) -> str | None:
        """Which option id a segmented control is currently on, or None.

        `None` is a REAL ANSWER and not a failure — the instrument holds
        something no option names. `Option.selects` is the one rule and
        `ScaleSelect` uses the same one, so the conditionals below and the
        pixels on the panel cannot come to disagree about which option a
        device value means.
        """
        try:
            param = self._map.by_id(param_id)
        except KeyError:
            return None
        current = self.values.get(param_id)
        for option in param.options:
            if option.selects(current):
                return option.id
        return None

    def condition_holds(self, condition) -> bool:
        return (condition is not None
                and self.selected_option(condition.when) == condition.is_)

    def fx_dials(self) -> tuple[str, ...]:
        current = self.values.get("fx_algorithm")
        for algorithm in self._map.fx_algorithms:
            if algorithm.reci_type == current:
                return algorithm.dials
        return ()

    def algorithm_tint(self) -> str:
        """The colour of the FX algorithm loaded.

        The FX page borrows it for its backgrounds and labels, so the page looks
        different depending on what effect is in it — which is a page identity
        that costs no pixels and no words.
        """
        current = self.values.get("fx_algorithm")
        for algorithm in self._map.fx_algorithms:
            if algorithm.reci_type == current:
                return algorithm.tint
        return DEFAULT_TINT

    def option_tint(self, option_id: str) -> str:
        for algorithm in self._map.fx_algorithms:
            if algorithm.id == option_id:
                return algorithm.tint
        return ""

    # ── The three derivations ────────────────────────────────────────────

    def dial_label(self, param: Param) -> str | None:
        if param.dial is None:
            return None
        dials = self.fx_dials()
        return dials[param.dial - 1] if param.dial <= len(dials) else None

    def dial_category(self, param: Param) -> str | None:
        if param.dial is None:
            return None
        current = self.values.get("fx_algorithm")
        for algorithm in self._map.fx_algorithms:
            if algorithm.reci_type == current:
                cats = algorithm.dial_categories
                return cats[param.dial - 1] if param.dial <= len(cats) else None
        return None

    def macro_category(self, param: Param) -> str | None:
        if param.category != "macro":
            return None
        label = self.labels.get(param.id)
        return macro_meaning.category_for(label) if label else None

    def label_for(self, param: Param) -> str:
        return (self.labels.get(param.id)
                or self.dial_label(param)
                or (param.alt_label.label
                    if self.condition_holds(param.alt_label) else None)
                or param.label)

    def is_unused(self, param: Param) -> bool:
        return bool((param.dial is not None and param.dial > len(self.fx_dials()))
                    or self.condition_holds(param.unused_when))

    # ── The row ──────────────────────────────────────────────────────────

    def row(self, param: Param) -> Row:
        return Row(
            id=param.id,
            label=self.label_for(param),
            widget=param.widget,
            lo=param.lo,
            hi=param.hi,
            value=self.values[param.id],
            centred=param.centred,
            provisional=param.provisional,
            unused=self.is_unused(param),
            display=param.display.to_dict() if param.display else None,
            category=(self.dial_category(param)
                      or self.macro_category(param)
                      or param.category),
            linked=param.id == self.slider_macro,
            bits=param.bits,
            home=self.homes.get(param.id, -1),
            # `matches` crosses to QML because the DELEGATE has to answer the
            # same question this file does — which option a device value is
            # sitting on — and a rule the model applied and the drawing did not
            # would put the caliper somewhere the label priority disagrees with.
            options=[{"id": o.id, "label": o.label, "value": o.value,
                      "matches": list(o.matches),
                      "tint": self.option_tint(o.id)} for o in param.options],
        )

    def rows(self, params) -> list[Row]:
        return [self.row(p) for p in params]

    def describe(self, params) -> list[dict]:
        """The same rows as plain dicts, for v1's QML. Deleted at B7.

        `asdict` rather than `__dict__`, which is shallow: `options` would then
        be the SAME list the next call hands out, and a QML consumer that sorted
        it in place would sort it for everybody.
        """
        return [asdict(row) for row in self.rows(params)]

    # ── What depends on what ─────────────────────────────────────────────

    def influencers(self) -> set[str]:
        """Parameters whose value renames or disables OTHER parameters.

        Computed once so `setValue` does not walk the map on every drag frame —
        a drag emits at frame rate, and a linear scan of thirty-five parameters
        per frame is the kind of cost that only shows up on the Pi.
        """
        found = {"fx_algorithm"}
        for param in self._map.params:
            for condition in (param.alt_label, param.unused_when):
                if condition is not None:
                    found.add(condition.when)
        return found
