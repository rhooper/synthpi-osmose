################################################################################
# test_models.py — the five singletons, with no engine and no surface.
#
# THAT IS THE WHOLE POINT OF SPLITTING THEM OUT. v1's Bridge cannot be tested
# without an engine standing behind it, because it holds one; these are set and
# read. So every invariant that used to be "somewhere in a 1,100-line class" is
# a three-line test here, and the ones about NOTIFICATION — which nothing in v1
# asserted at all — are testable for the first time.
#
# The recurring shape is `emissions()`: a signal is not decoration, it is the
# only thing that makes a binding re-evaluate. A setter that changes a field and
# does not emit is a panel showing yesterday's number with nothing anywhere
# reporting it, and a setter that emits when nothing moved is a repaint of a
# several-hundred-item model for a difference nobody can see.
################################################################################

import pytest

from osmose.core.events import STALE_FACETS
from osmose.qt.models import Device, Params, Stale, Transport, Ui, ViewState
from osmose.qt.models.device import IDLE_STATES
from osmose.qt.models.viewstate import BROWSE_PAGE, INFO_VIEWS
from osmose.qt.registry import REGISTERED, Singletons, build

from .surface import app


@pytest.fixture(autouse=True)
def _application():
    """Qt wants one, even for objects that never reach a screen."""
    app()


def emissions(signal) -> list:
    """Collect everything a signal emits, for as long as the list is held."""
    seen: list = []
    signal.connect(lambda *args: seen.append(args))
    return seen


################################################################################
# Ui — the host's facts
################################################################################

def test_the_faces_are_what_python_resolved():
    ui = Ui("IBM Plex Sans Condensed", "IBM Plex Mono")
    assert ui.faceLabel == "IBM Plex Sans Condensed"
    assert ui.faceValue == "IBM Plex Mono"


def test_freezing_zeroes_every_duration_and_says_so_once():
    """Once, not three times: three emissions is three re-evaluations of every
    Behavior on the surface, for one event."""
    ui = Ui("a", "b")
    said = emissions(ui.easingChanged)
    ui.freezeAnimations()
    assert (ui.easeExternal, ui.easeTouch, ui.easeDim) == (0, 0, 0)
    assert len(said) == 1

    ui.freezeAnimations()
    assert len(said) == 1, "freezing an already-frozen Ui emitted again"


def test_the_python_spelling_is_not_reachable_from_qml():
    """`freeze_animations` must not be a Slot.

    Half the point of the camelCase/snake_case split is that QML can only reach
    what carries a `@Slot`. An alias would publish both names, which is what
    `freeze_animations = freezeAnimations` quietly does.
    """
    ui = Ui("a", "b")
    slots = {ui.metaObject().method(i).methodSignature().data().decode()
             for i in range(ui.metaObject().methodCount())}
    assert any(s.startswith("freezeAnimations") for s in slots)
    assert not any(s.startswith("freeze_animations") for s in slots)
    ui.freeze_animations()
    assert ui.easeTouch == 0


@pytest.mark.parametrize("degrees", [0, 90, 180, 270])
def test_every_rotation_the_panel_can_be_mounted_at(degrees):
    assert Ui("a", "b", rotation=degrees).uiRotation == degrees


def test_a_rotation_the_surface_cannot_be_read_at_is_refused():
    """A typo here is a panel at an angle nobody can read, drawn perfectly."""
    with pytest.raises(ValueError, match="45"):
        Ui("a", "b", rotation=45)


def test_the_build_version_is_constant():
    """`git describe` cannot change inside a running process — `--reload`
    re-execs. A constant Property is read once per binding instead of on every
    unrelated notification."""
    ui = Ui("a", "b")
    index = ui.metaObject().indexOfProperty("buildVersion")
    assert ui.metaObject().property(index).isConstant()
    assert ui.buildVersion


def test_cursor_managed_defaults_true_and_follows_the_flag():
    """`--cursor` is `keep_cursor` by the time it reaches here, negated.

    Default True (the touch-panel behaviour: something else — CursorPolicy,
    and every QML item that sets its own cursorShape — is expected to hide
    the pointer) so every existing caller that never heard of `--cursor`
    keeps behaving exactly as before."""
    assert Ui("a", "b").cursorManaged is True
    assert Ui("a", "b", cursor_managed=False).cursorManaged is False

    index = Ui("a", "b").metaObject().indexOfProperty("cursorManaged")
    assert Ui("a", "b").metaObject().property(index).isConstant()


def test_registry_build_threads_cursor_managed_through(param_map):
    """The one thing `build()` adds beyond constructing `Ui` directly:
    proof the keyword actually reaches it, not just that `Ui` accepts one."""
    assert build(param_map, face_label="a", face_value="b").ui.cursorManaged
    assert not build(param_map, face_label="a", face_value="b",
                     cursor_managed=False).ui.cursorManaged


def test_sparkline_url_names_the_file_the_generator_writes(tmp_path, monkeypatch):
    """`gen_sparklines.py`'s own convention: `{bank:02d}-{program:03d}.gif`.
    Padding matters at both ends — bank 3 and program 7 must not collapse
    into a name a two-digit bank or three-digit program also answers to."""
    from osmose.qt.models import ui as ui_model

    monkeypatch.setattr(ui_model, "SPARKLINE_DIR", tmp_path)
    (tmp_path / "03-007.gif").write_bytes(b"not a real gif, existence is enough")

    ui = Ui("a", "b")
    assert ui.sparklineUrl(3, 7) == (tmp_path / "03-007.gif").as_uri()


def test_sparkline_url_is_empty_for_a_file_that_does_not_exist(tmp_path, monkeypatch):
    """The four permanently-uncaptured presets (see TODO.md), and every
    preset the corpus sweep has not reached yet — both look identical from
    here: no file, so "". `PresetBrowser.qml` never sets `AnimatedImage.
    source` to anything else, which is what keeps a missing preview from
    ever becoming a Qt warning (and so a FAULT flash) instead of silence."""
    from osmose.qt.models import ui as ui_model

    monkeypatch.setattr(ui_model, "SPARKLINE_DIR", tmp_path)
    assert Ui("a", "b").sparklineUrl(31, 15) == ""


def test_sparkline_url_is_reachable_from_qml():
    """The counterpart to `test_the_python_spelling_is_not_reachable_from_
    qml` above: this one DOES need a `@Slot`, since a delegate calls it by
    name every time a cell is hovered."""
    ui = Ui("a", "b")
    slots = {ui.metaObject().method(i).methodSignature().data().decode()
             for i in range(ui.metaObject().methodCount())}
    assert any(s.startswith("sparklineUrl") for s in slots)


################################################################################
# ViewState — where you are, and what is on top
################################################################################

PAGES = ("macros", "fx", "presets", "arp")


def test_it_starts_on_the_first_page_the_map_declares():
    assert ViewState(PAGES).page == "macros"


def test_going_somewhere_that_does_not_exist_is_refused_and_logged(caplog):
    """A tab that does nothing is indistinguishable on glass from one whose
    finger target is in the wrong place, which this project has had."""
    view = ViewState(PAGES)
    assert view.go("nowhere") is False
    assert view.page == "macros"
    assert "nowhere" in caplog.text


def test_browsing_is_a_page_and_says_so_when_it_changes():
    """`browsingChanged` is what feeds `engine.set_browsing`, which holds the
    idle poll off — so it has to fire on the way IN and on the way out."""
    view = ViewState(PAGES)
    said = emissions(view.browsingChanged)
    assert not view.browsing

    view.go(BROWSE_PAGE)
    assert view.browsing
    assert said == [(True,)]

    view.go("fx")
    assert not view.browsing
    assert said == [(True,), (False,)]


def test_moving_between_two_ordinary_pages_says_nothing_about_browsing():
    view = ViewState(PAGES)
    said = emissions(view.browsingChanged)
    view.go("fx")
    view.go("arp")
    assert said == []


def test_dismissing_the_browser_goes_to_a_page_that_is_not_it():
    view = ViewState(PAGES)
    view.go(BROWSE_PAGE)
    view.dismissBrowser()
    assert view.page == "macros"
    assert not view.browsing


def test_dismissing_the_browser_when_it_is_the_only_page_says_so(caplog):
    view = ViewState((BROWSE_PAGE,))
    view.dismissBrowser()
    assert "nowhere to go" in caplog.text


def test_any_modal_makes_the_surface_modal():
    view = ViewState(PAGES)
    for flag in ("scanOpen", "infoOpen"):
        assert not view.modal
        setattr(view, flag, True)
        assert view.modal, f"{flag} did not make the surface modal"
        setattr(view, flag, False)
    assert not view.modal


def test_modal_is_announced_when_the_SUM_moves_not_per_flag():
    """Two modals up and one shut is still modal, and must not say otherwise.

    A spurious `modalChanged` re-enables everything under the modal for a frame
    — and `enabled: false` is the only thing that actually stops a TapHandler,
    so that frame is one in which `InfoView`'s CLOSE button is again sitting
    live over the PRESETS tab.
    """
    view = ViewState(PAGES)
    said = emissions(view.modalChanged)
    view.infoOpen = True
    view.scanOpen = True
    assert len(said) == 1
    view.infoOpen = False
    assert view.modal
    assert len(said) == 1
    view.scanOpen = False
    assert len(said) == 2


def test_the_state_is_written_before_the_signal_goes_out():
    """A handler reading `modal` during its own notification must see the
    state that CAUSED it. Otherwise correctness rests on Qt painting no frame
    until the stack unwinds, which is a fact about the renderer."""
    view = ViewState(PAGES)
    seen = []
    view.modalChanged.connect(lambda: seen.append(view.modal))
    view.infoOpen = True
    assert seen == [True]


def test_dismissing_every_modal_is_one_notification():
    view = ViewState(PAGES)
    view.infoOpen = True
    view.scanOpen = True
    said = emissions(view.modalChanged)
    view.dismissModals()
    assert not view.modal
    assert len(said) == 1


def test_the_info_view_resets_on_OPEN_not_on_close():
    """The curated tab is the one worth landing on. A screen that reopens
    wherever you left it makes what you see depend on what you last did rather
    than on what you just tapped."""
    view = ViewState(PAGES)
    view.infoOpen = True
    view.infoView = "patch"
    view.infoOpen = False
    assert view.infoView == "patch", "it reset on close, so the close is lossy"
    view.infoOpen = True
    assert view.infoView == "diagnostics"


def test_an_info_view_that_does_not_exist_is_refused(caplog):
    view = ViewState(PAGES)
    view.infoView = "spectrogram"
    assert view.infoView == "diagnostics"
    assert "spectrogram" in caplog.text


################################################################################
# DEVICE and InfoView — `DeviceView` (what this session is talking to) was a
# SECOND, independent full-screen destination from 2026-08-06 (split out of
# one shared `GlobalView` with an internal DEVICE/DIAGNOSTICS toggle) until
# 2026-08-07, when the owner asked for it folded in as a THIRD tab of
# `InfoView` instead ("move Device button to a tab in INFO and rename INFO
# to SYSTEM"). `deviceOpen`, the flag that used to open it, is GONE — see
# `viewstate.INFO_VIEWS`'s own docstring for the retirement. `infoOpen`
# still carries the reset-on-open discipline `detailOpen` used to.
################################################################################

def test_device_is_an_ordinary_INFO_VIEWS_member_not_a_second_screen():
    """DEVICE folded INTO `infoView`'s own tab set 2026-08-07, retiring the
    separate `deviceOpen` flag `DeviceView` used to need: opening the
    DEVICE tab is `infoOpen = True; infoView = "device"`, exactly like
    DIAGNOSTICS or PATCH, with no second property to coordinate and no
    second screen for it to belong to."""
    view = ViewState(PAGES)
    assert "device" in INFO_VIEWS
    view.infoOpen = True
    view.infoView = "device"
    assert view.infoOpen and view.infoView == "device"
    assert view.modal, "the DEVICE tab does not make the surface modal"


def test_a_global_pane_that_does_not_exist_is_refused(caplog):
    view = ViewState(PAGES)
    view.infoView = "settings"
    assert view.infoView == "diagnostics"
    assert "settings" in caplog.text


def test_setting_the_info_view_ALWAYS_resets_detailPane_to_LOG():
    """DIAGNOSTICS is where the LOG/WIRE toggle is drawn, so this is the
    property whose setter has to guard against landing on WIRE by accident —
    exactly the FAULT-flash scenario `viewstate.py`'s own comment states."""
    view = ViewState(PAGES)
    view.detailPane = "wire"
    assert view.detailPane == "wire"
    # Setting infoView to the SAME value it already holds must still reset
    # detailPane — the FAULT flash can retarget DIAGNOSTICS while already
    # there with WIRE up, and arriving at MIDI traffic answers nothing.
    view.infoView = "diagnostics"
    assert view.detailPane == "log"

    view.detailPane = "wire"
    view.infoView = "diagnostics"
    assert view.detailPane == "log", (
        "infoView='diagnostics' set again, unchanged, did not reset "
        "detailPane back to LOG")


def test_dismissModals_closes_infoOpen_too():
    view = ViewState(PAGES)
    view.infoOpen = True
    view.scanOpen = True
    view.dismissModals()
    assert not view.infoOpen
    assert not view.modal


def test_the_saved_setting_modals_count_as_modal_and_are_dismissed():
    """SAVE and a setting's RENAME/DELETE disable the surface the way every
    other modal does, so both count in `modal` — and `dismissModals`, which
    the press sweep and a tag's browse both lean on, shuts them too.
    `settingActions` is an id; -1 is shut and anything below is -1."""
    view = ViewState(PAGES)
    assert view.settingActions == -1 and not view.saveSettingOpen
    said = emissions(view.modalChanged)
    view.saveSettingOpen = True
    assert view.modal and len(said) == 1
    view.saveSettingOpen = False
    view.settingActions = 7
    assert view.modal and view.settingActions == 7
    view.saveSettingOpen = True
    view.dismissModals()
    assert not view.modal
    assert view.settingActions == -1 and not view.saveSettingOpen
    view.settingActions = -5
    assert view.settingActions == -1 and not view.modal


################################################################################
# Device — presence, busy, and the scan
################################################################################

def test_presence_and_the_port_arrive_together():
    """A surface that learned the port one notification after learning the
    device was there would show "connected" beside a blank port for a frame —
    in the device menu, which is where somebody looks when they are already
    unsure whether the cable is in."""
    device = Device()
    seen, ports = emissions(device.seenChanged), emissions(device.portChanged)
    device.set_seen(True, "Osmose Port 2")
    assert device.seen and device.portName == "Osmose Port 2"
    assert len(seen) == 1 and len(ports) == 1


def test_saying_the_same_thing_twice_notifies_once():
    device = Device()
    device.set_seen(True, "wire")
    seen = emissions(device.seenChanged)
    device.set_seen(True, "wire")
    assert seen == []


def test_the_identity_notifies_on_change_and_only_then():
    """The device menu's INSTRUMENT line binds to this. The idle poll makes
    the engine hear the same identity every ten seconds; it publishes only on
    change, and this model holds the same line so a restated answer cannot
    repaint the menu."""
    device = Device()
    said = emissions(device.identityChanged)
    device.set_identity("firmware 10.52, Osmose")
    assert device.identity == "firmware 10.52, Osmose"
    device.set_identity("firmware 10.52, Osmose")
    assert len(said) == 1
    device.set_identity("")                        # a replug — genuinely news
    assert device.identity == ""
    assert len(said) == 2


def test_the_scan_fields_arrive_in_one_notification():
    """Eight signals would be eight chances to paint a frame in which `done`
    had moved and `name` had not."""
    device = Device()
    said = emissions(device.scanChanged)
    device.set_scan(running=True, done=137, total=412, name="abyss lands")
    assert (device.scanRunning, device.scanDone, device.scanTotal) == (True, 137, 412)
    assert device.scanName == "abyss lands"
    assert len(said) == 1


def test_a_scan_field_that_does_not_exist_is_an_error_not_a_silence():
    """A typo'd keyword in `set_scan` would otherwise be a progress readout
    that never moves, which is exactly what a slow scan looks like."""
    with pytest.raises(KeyError, match="donw"):
        Device().set_scan(donw=3)


@pytest.mark.parametrize("state", IDLE_STATES)
def test_every_idle_state_the_panel_can_be_in(state):
    device = Device()
    device.set_idle_state(state)
    assert device.idleState == state


def test_an_idle_state_that_is_not_one_of_the_three_is_refused():
    """One string rather than two booleans, because a pair of flags is a pair
    that can both be true — a screensaver running over a panel that also
    believes it is awake."""
    with pytest.raises(ValueError, match="dimmed"):
        Device().set_idle_state("dimmed")


################################################################################
# Transport — the clock master
################################################################################

def test_the_beat_has_its_own_signal():
    """The header flashes on `onBeatChanged` alone. Sharing a notify with the
    tempo means a flash on every tempo change as well, which is a lamp claiming
    a pulse went out when none did."""
    transport = Transport()
    beats, tempo = emissions(transport.beatChanged), emissions(transport.tempoChanged)
    transport.set_clock(120.0, False, 1)
    assert transport.beat == 1
    assert len(beats) == 1 and len(tempo) == 0


def test_tempo_and_running_move_together():
    """There is no tempo message in MIDI — tempo IS the rate of the pulse
    train — so setting one starts the other, and the panel must not show the
    old number against the new state for a frame."""
    transport = Transport()
    said = emissions(transport.tempoChanged)
    transport.set_clock(128.0, True, 0)
    assert (transport.bpm, transport.running) == (128.0, True)
    assert len(said) == 1


def test_running_is_true_by_the_time_the_beat_is_announced():
    """The header reads `running` from its beat handler, to decide whether to
    flash at all. Written before either signal, so it cannot read the state
    from before the beat that caused it."""
    transport = Transport()
    seen = []
    transport.beatChanged.connect(lambda: seen.append(transport.running))
    transport.set_clock(120.0, True, 1)
    assert seen == [True]


def test_a_repeated_clock_state_says_nothing():
    transport = Transport()
    transport.set_clock(120.0, True, 4)
    said = emissions(transport.beatChanged) + emissions(transport.tempoChanged)
    transport.set_clock(120.0, True, 4)
    assert said == []


################################################################################
# Params — the B1 slice
################################################################################

def test_the_tabs_are_the_maps_own_order(param_map):
    params = Params(param_map)
    assert [t["id"] for t in params.tabs] == [p.id for p in param_map.tab_pages]


def test_the_tabs_are_constant(param_map):
    """v1 declares `tabsChanged` and never emits it — the signal exists only
    because PySide2 rejects `constant=True` on a decorator Property. Qt 6 takes
    it, so QML evaluates the binding once rather than on every notification."""
    params = Params(param_map)
    index = params.metaObject().indexOfProperty("tabs")
    assert params.metaObject().property(index).isConstant()


def test_the_macro_count_is_the_persistent_pages_size(param_map):
    """It is the macro rule the whole surface is built against: the preset
    panel ends at it and the tab strip begins at it."""
    page = param_map.persistent_page
    assert Params(param_map).macroCount == len(param_map.for_page(page.id))


def test_the_page_ids_are_not_a_second_view_for_qml(param_map):
    """`page_ids` is what `ViewState` validates against, and it is a plain
    Python property on purpose: QML has `tabs` and does not need a second list
    of the same thing to drift from it."""
    params = Params(param_map)
    assert "page_ids" not in {
        params.metaObject().property(i).name()
        for i in range(params.metaObject().propertyCount())}
    assert params.page_ids == tuple(t["id"] for t in params.tabs)


################################################################################
# Stale — the five facets, and the reason they are typed
#
# v1 carries them as ONE `QVariant` map behind one signal, which is what made
# atomicity free: every facet moves in one assignment, so no binding can see
# three of five updated. Typed properties give that up unless the setter is
# careful, and these are the tests that say it is — `set_facets` writes every
# backing field FIRST and only then emits, so a handler reading `values` during
# `nameChanged` sees the state that caused it rather than the one before it.
#
# The other half is that a facet is only worth having if something DRAWS it.
# That is not assertable here — `test_stale_render.py` is where it is asserted,
# by rendering — and it is the reason `labels` survived four milestones being
# computed, stored, notified on and rendered nowhere.
################################################################################

def test_every_facet_the_core_declares_has_a_property():
    """One list. A facet the core emits and the model has no property for is a
    facet the panel cannot hide, reported by nothing."""
    stale = Stale()
    published = {stale.metaObject().property(i).name()
                 for i in range(stale.metaObject().propertyCount())}
    assert set(STALE_FACETS) <= published


def test_nothing_is_stale_to_begin_with():
    """A surface built before any recall is showing the map's own defaults,
    which are not WRONG — they are simply not a preset. Hiding them would come
    up blank on a panel nobody had touched yet."""
    stale = Stale()
    assert not any(getattr(stale, facet) for facet in STALE_FACETS)


def test_a_facet_notifies_only_its_own_signal():
    """Five notifications, not one. The whole reason to split v1's dict is that
    the badge does not repaint when the macro labels change."""
    stale = Stale()
    said = {facet: emissions(getattr(stale, f"{facet}Changed"))
            for facet in STALE_FACETS}
    stale.set_facets({"ribbon": True})
    assert len(said["ribbon"]) == 1
    assert [f for f in STALE_FACETS if said[f]] == ["ribbon"]


def test_every_field_is_written_before_anything_is_emitted():
    """THE ONE INVARIANT THAT CANNOT BE ADDED LATER. A handler for the first
    signal that reads the fourth facet must see the state that caused the
    emission, not a half-applied one — and with five separate signals the only
    thing that guarantees it is the order inside the setter.

    v1 got this free by holding one dict. Here it is a decision, so it is a
    test: this reads EVERY facet from inside the FIRST notification."""
    stale = Stale()
    seen: list[dict] = []
    for facet in STALE_FACETS:
        getattr(stale, f"{facet}Changed").connect(
            lambda: seen.append({f: getattr(stale, f) for f in STALE_FACETS}))
    stale.set_facets({facet: True for facet in STALE_FACETS})
    assert seen, "nothing was emitted at all"
    assert all(all(snapshot.values()) for snapshot in seen)


def test_a_facet_that_did_not_move_says_nothing():
    """A spurious emission re-evaluates every binding that reads it, and on the
    values facet that is every control on the page."""
    stale = Stale()
    stale.set_facets({"values": True})
    said = emissions(stale.valuesChanged)
    stale.set_facets({"values": True})
    assert said == []


def test_facets_left_out_are_left_ALONE():
    """`Stale` is one emission per recall carrying what the seed could not
    answer, but a partial statement must not read as a denial of the rest:
    `set_facets({'values': True})` says nothing whatever about the ribbon."""
    stale = Stale()
    stale.set_facets({"ribbon": True})
    stale.set_facets({"values": True})
    assert stale.ribbon and stale.values


def test_a_facet_the_core_does_not_have_is_refused():
    """Loudly. A typo in a facet name is otherwise a panel that never hides
    anything, with nothing anywhere reporting it — which is exactly how
    `labels` went four milestones without a renderer."""
    stale = Stale()
    with pytest.raises(KeyError):
        stale.set_facets({"labelz": True})


def test_clearing_is_what_a_dump_arriving_does():
    stale = Stale()
    stale.set_facets({facet: True for facet in STALE_FACETS})
    stale.set_facets({facet: False for facet in STALE_FACETS})
    assert not any(getattr(stale, facet) for facet in STALE_FACETS)


################################################################################
# The registry
################################################################################

def test_every_model_the_dataclass_holds_is_registered(param_map):
    """A model added to `Singletons` and forgotten in `REGISTERED` is a name
    QML cannot resolve — reported as `undefined`, one line per binding."""
    built = build(param_map, face_label="a", face_value="b")
    assert set(built.as_dict()) == {name for name, _ in REGISTERED}
    assert len(built.as_dict()) == len(Singletons.__dataclass_fields__)


def test_the_view_and_the_params_agree_about_what_pages_exist(param_map):
    """One source. A tab the strip can draw and a destination `go()` refuses
    are two lists that have come apart."""
    built = build(param_map, face_label="a", face_value="b")
    assert built.view.pages == [t["id"] for t in built.params.tabs]
    for page_id in built.view.pages:
        assert built.view.hasPage(page_id)


################################################################################
# PageModel — the object that makes `Bridge.revision` unnecessary
#
# v1's `paramsFor()` is a Slot, and a Slot cannot notify, so `revision` exists
# purely to give QML something to re-read — and every path that changes a value
# or a label has to remember to bump it. One forgot, and the slider link learned
# from a dump sat invisible until an unrelated change forced a rebind.
#
# A stable model has nothing to bump. What it must do instead is emit the RIGHT
# roles over the RIGHT rows, and that is what these assert.
################################################################################


from osmose.qt.models.params import PageModel  # noqa: E402


def changes(model):
    """Every `dataChanged` a model emits, as (first, last, roles)."""
    seen = []
    model.dataChanged.connect(
        lambda first, last, roles: seen.append((first.row(), last.row(),
                                                set(roles))))
    return seen


def structure(model):
    """Every insert and remove, as ('+'|'-', row)."""
    seen = []
    model.rowsInserted.connect(lambda _p, first, last: seen.append(("+", first)))
    model.rowsRemoved.connect(lambda _p, first, last: seen.append(("-", first)))
    return seen


def role_of(model, name: str) -> int:
    for role, spelling in PageModel.ROLES.items():
        if spelling == name.encode():
            return role
    raise KeyError(name)


def read(model, row: int, name: str):
    return model.data(model.index(row, 0), role_of(model, name))


@pytest.fixture
def params(param_map):
    return Params(param_map)


def test_a_page_model_is_the_same_object_every_time(params):
    """STABLE IS THE POINT. A `Repeater`'s `model:` binding is evaluated once;
    if the object changed, every delegate on the page would be destroyed and
    rebuilt on whatever caused it."""
    assert params.pageModel("fx") is params.pageModel("fx")


def test_a_page_that_does_not_exist_is_none_rather_than_a_crash(params):
    assert params.pageModel("nowhere") is None


def test_the_roles_are_the_control_contract(params):
    """These names ARE §8.4's contract; the three QML forms declare exactly
    them, and `test_controls.py` asserts that from the source."""
    names = {bytes(v).decode() for v in params.pageModel("fx").roleNames().values()}
    assert names == {"paramId", "label", "widget", "lo", "hi", "value",
                     "centred", "provisional", "unused", "display", "category",
                     "linked", "options", "answered", "bits", "home"}


def test_the_macro_page_has_a_model_even_though_it_has_no_tab(params):
    """It is the always-visible bay, drawn by `MacroBay`. A model per TAB would
    leave the one row that is on screen whatever page you are on with none."""
    assert params.pageModel(params.macroPage) is not None
    assert params.macroPage not in [t["id"] for t in params.tabs]


def test_a_value_change_repaints_one_delegate(params):
    """`dataChanged(row, row, [Value])`, not `valuesReset`. A drag emits at
    frame rate, and re-evaluating a whole page per frame is how a surface comes
    to stutter for no reason."""
    model = params.pageModel(params.macroPage)
    said = changes(model)
    first = read(model, 0, "paramId")

    params.setValue(first, 99)
    assert said == [(0, 0, {PageModel.Value})]
    assert read(model, 0, "value") == 99


def test_a_value_that_did_not_move_says_nothing(params):
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    params.setValue(first, 99)
    said = changes(model)
    params.setValue(first, 99)
    assert said == []


def test_a_value_out_of_range_is_clamped_not_refused(params):
    """ABOVE the parameter's own `hi`, which is 16256 for a macro since
    2026-08-03 — 9999 is comfortably INSIDE that and no longer tests
    anything."""
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    ceiling = read(model, 0, "hi")
    params.setValue(first, ceiling + 5000)
    assert read(model, 0, "value") == ceiling
    params.setValue(first, -1)
    assert read(model, 0, "value") == read(model, 0, "lo")


def test_a_finger_asks_the_engine_through_a_signal(params):
    """The model cannot reach the engine, and that is what makes every
    invariant here a unit test rather than an integration one."""
    asked = emissions(params.valueRequested)
    model = params.pageModel(params.macroPage)
    params.setValue(read(model, 0, "paramId"), 42)
    assert asked == [(read(model, 0, "paramId"), 42)]


def test_a_value_the_instrument_reported_does_not_ask_for_itself(params):
    """`apply` is the instrument talking. Echoing it back would be a loop."""
    asked = emissions(params.valueRequested)
    model = params.pageModel(params.macroPage)
    params.apply({read(model, 0, "paramId"): 42})
    assert asked == []
    assert read(model, 0, "value") == 42


################################################################################
# The answered ring
################################################################################

def test_a_reading_starts_unanswered(params):
    """Nothing has been said about it yet, so nothing may claim it was."""
    model = params.pageModel(params.macroPage)
    assert read(model, 0, "answered") is False


def test_a_dump_closes_the_ring_and_a_finger_opens_it(params):
    """A closed ring means the instrument said so; an open one means we did."""
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")

    params.apply({first: 40})
    assert read(model, 0, "answered") is True

    params.setValue(first, 41)
    assert read(model, 0, "answered") is False


def test_a_dump_closes_the_ring_on_a_value_it_did_not_change(params):
    """A value the device CONFIRMED unchanged is just as confirmed as one it
    corrected. Left open, the reading would say the dump had not answered for
    it — which is the opposite of what happened."""
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    params.setValue(first, 41)
    assert read(model, 0, "answered") is False

    params.apply({first: 41})
    assert read(model, 0, "answered") is True


def test_the_ring_is_its_own_role_so_it_repaints_alone(params):
    """A dump that confirms a value we already had moves the ring and nothing
    else — so a delegate re-reads one role rather than its whole row."""
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    params.setValue(first, 40)
    said = changes(model)
    params.apply({first: 40})
    assert said == [(0, 0, {PageModel.Answered})]


def test_a_gesture_that_lands_where_it_started_leaves_the_ring_CLOSED(params):
    """Nothing went on the wire, so the device's confirmation still stands.

    This is the difference between "the ring opens when you touch it" and "the
    ring opens when we have told the instrument something it has not echoed".
    The second is the true statement, and it is the one worth making: a ring
    that flickered open on every aborted drag would be reporting the finger
    rather than the instrument.
    """
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    params.apply({first: 40})
    asked = emissions(params.valueRequested)

    params.setValue(first, 40)
    assert read(model, 0, "answered") is True
    assert asked == [], "nothing moved, so nothing should have been sent"


def test_the_asked_count_is_the_headers_summary(params):
    """`4 ASKED` means four readings on this instrument are ours. At zero the
    clause is not drawn, which is the settled state and the quietest."""
    model = params.pageModel(params.macroPage)
    everything = {read(model, r, "paramId"): read(model, r, "value")
                  for r in range(model.rowCount())}
    before = params.askedCount

    params.apply(everything)
    assert params.askedCount == before - len(everything)

    params.setValue(read(model, 0, "paramId"), 7)
    assert params.askedCount == before - len(everything) + 1


def test_the_asked_count_says_when_it_moves(params):
    said = emissions(params.askedChanged)
    model = params.pageModel(params.macroPage)
    params.apply({read(model, 0, "paramId"): 40})
    assert len(said) == 1


################################################################################
# Labels, hue and the slider link
################################################################################

def test_a_preset_name_renames_a_macro_and_recolours_it(params):
    """A macro's family is read from the name the preset gave it, so a label
    change moves the hue as well — which is why it resyncs rather than touching
    one role."""
    model = params.pageModel(params.macroPage)
    first = read(model, 0, "paramId")
    before = read(model, 0, "category")

    params.apply_labels({first: "cutoff"})
    assert read(model, 0, "label") == "cutoff"
    assert read(model, 0, "category") == "filter"
    assert before != "filter", "the fixture cannot show the recolour"


def test_a_macro_with_no_name_stays_coral(params):
    """Nothing looks broken when there is nothing to know. The map's own macro
    labels are roman numerals, which say nothing to group by."""
    model = params.pageModel(params.macroPage)
    assert read(model, 0, "category") == "macro"


def test_the_slider_link_shows_up_without_anything_being_bumped(params):
    """The v1 path that forgot. `linked` is a role; `resync` emits it."""
    model = params.pageModel(params.macroPage)
    assert read(model, 0, "linked") is False
    params.set_slider_macro(1)
    assert read(model, 0, "linked") is True
    params.set_slider_macro(None)
    assert read(model, 0, "linked") is False


################################################################################
# The influencer: an algorithm with fewer dials
################################################################################

def algorithms(param_map):
    return {a.id: a for a in param_map.fx_algorithms}


def test_an_algorithm_with_fewer_dials_takes_them_out_of_the_row(params, param_map):
    """A row of live controls should not contain furniture. An empty square
    still asks to be read and still invites a finger."""
    model = params.pageModel("fx")
    by_dials = sorted(param_map.fx_algorithms, key=lambda a: len(a.dials))
    fewest, most = by_dials[0], by_dials[-1]
    assert len(fewest.dials) < len(most.dials), "the map cannot show this"

    params.apply({"fx_algorithm": most.reci_type})
    wide = model.rowCount()

    moves = structure(model)
    params.apply({"fx_algorithm": fewest.reci_type})
    assert model.rowCount() < wide
    assert moves, "the row shrank with no insert or remove — a reset, or nothing"
    assert all(kind == "-" for kind, _ in moves)


def test_the_dials_come_back(params, param_map):
    model = params.pageModel("fx")
    by_dials = sorted(param_map.fx_algorithms, key=lambda a: len(a.dials))
    fewest, most = by_dials[0], by_dials[-1]

    params.apply({"fx_algorithm": fewest.reci_type})
    narrow = model.ids()
    moves = structure(model)
    params.apply({"fx_algorithm": most.reci_type})
    assert set(narrow) < set(model.ids())
    assert all(kind == "+" for kind, _ in moves)


def test_a_positional_dial_is_renamed_by_the_algorithm(params, param_map):
    """CC 20-23 are POSITIONAL: the same dial is "diffuse" for a reverb and
    "depth" for a mod delay. "Dial 1" is accurate and useless."""
    model = params.pageModel("fx")
    names = set()
    for algorithm in param_map.fx_algorithms:
        if not algorithm.dials:
            continue
        params.apply({"fx_algorithm": algorithm.reci_type})
        row = model.row_for(next(p.id for p in param_map.for_page("fx")
                                if p.dial == 1))
        if row >= 0:
            names.add(read(model, row, "label"))
    assert len(names) > 1, "dial 1 is called the same thing under every algorithm"


def test_the_algorithm_tint_changes_and_says_so(params, param_map):
    said = emissions(params.tintChanged)
    tints = set()
    for algorithm in param_map.fx_algorithms:
        params.apply({"fx_algorithm": algorithm.reci_type})
        tints.add(params.algorithmTint)
    assert len(tints) > 1
    assert said


def test_a_page_the_influencer_does_not_touch_is_left_alone(params, param_map):
    """The FX algorithm renames FX dials. It has no business repainting EQ."""
    eq = params.pageModel("eq")
    said = changes(eq)
    structural = structure(eq)
    for algorithm in param_map.fx_algorithms[:2]:
        params.apply({"fx_algorithm": algorithm.reci_type})
    assert not structural
    assert not said, f"the EQ page repainted for an FX change: {said}"


################################################################################
# The detail models — the same pages, keeping what the row throws away
#
# The control row and the patch detail want OPPOSITE things from one page. A
# dial the loaded algorithm has not got is furniture on the row and a fact on
# the detail, so the row filters it out and the detail names it and strikes it
# through. That is one flag, and these are the tests that say the flag is real
# and that both models hear everything.
################################################################################

def _fx_page(param_map) -> str:
    """The page the FX dials live on — the only one whose width can change."""
    for page in param_map.pages:
        if any(p.dial is not None for p in param_map.for_page(page.id)):
            return page.id
    raise AssertionError("no page carries a dial")


def _algorithms(param_map):
    by_dials = sorted(param_map.fx_algorithms, key=lambda a: len(a.dials))
    return by_dials[0], by_dials[-1]


def test_the_detail_is_a_different_model_from_the_row(param_map):
    """Handing the detail the row's model would silently drop exactly the rows
    the detail exists to name, and nothing would say so."""
    params = Params(param_map)
    for page in param_map.pages:
        assert params.detailModel(page.id) is not None
        assert params.detailModel(page.id) is not params.pageModel(page.id)
        assert params.detailModel(page.id) is params.detailModel(page.id)


def test_a_page_nobody_declares_has_no_detail_either(param_map):
    assert Params(param_map).detailModel("not-a-page") is None


def test_the_detail_KEEPS_the_controls_the_row_filters_out(param_map):
    """The whole reason the second model exists. Narrow the FX algorithm to the
    one with fewest dials: the row loses them, the detail keeps every one."""
    fewest, most = _algorithms(param_map)
    page = _fx_page(param_map)
    params = Params(param_map)

    params.apply({"fx_algorithm": most.reci_type})
    wide = len(params.pageModel(page).ids())
    params.apply({"fx_algorithm": fewest.reci_type})
    narrow = len(params.pageModel(page).ids())

    assert narrow < wide, "the fixture cannot see the difference"
    detail = params.detailModel(page)
    assert len(detail.ids()) == len(param_map.for_page(page))
    assert detail.rowCount() > narrow


def test_the_detail_never_inserts_or_removes_a_row(param_map):
    """Its width is the page's declared width, whatever the device says. A
    detail column that grew and shrank would reflow under a reader's eye."""
    fewest, most = _algorithms(param_map)
    page = _fx_page(param_map)
    params = Params(param_map)
    detail = params.detailModel(page)

    seen = []
    for algorithm in (most, fewest, most):
        params.apply({"fx_algorithm": algorithm.reci_type})
        seen.append(detail.ids())
    assert seen[0] == seen[1] == seen[2]


def test_the_detail_says_WHICH_rows_are_unused(param_map):
    """Keeping the row is only half of it — it has to be marked, or the detail
    reports a dial this algorithm has not got as one it has."""
    fewest, most = _algorithms(param_map)
    page = _fx_page(param_map)
    params = Params(param_map)
    detail = params.detailModel(page)

    def unused() -> set:
        return {detail.data(detail.index(i, 0), PageModel.ParamId)
                for i in range(detail.rowCount())
                if detail.data(detail.index(i, 0), PageModel.Unused)}

    params.apply({"fx_algorithm": most.reci_type})
    assert unused() < set(detail.ids())
    params.apply({"fx_algorithm": fewest.reci_type})
    assert unused(), "no dial is marked unused on the narrowest algorithm"
    assert unused() == set(detail.ids()) - set(params.pageModel(page).ids())


def test_a_value_reaches_the_detail_as_well_as_the_row(param_map):
    """A dump arriving while the modal is open must move the number ON it.
    Telling only the row leaves the detail showing what it opened with."""
    page = _fx_page(param_map)
    params = Params(param_map)
    detail = params.detailModel(page)
    param_id = detail.ids()[0]
    before = detail.data(detail.index(0, 0), PageModel.Value)

    params.apply({param_id: before + 1})
    assert detail.data(detail.index(0, 0), PageModel.Value) == before + 1
    assert params.pageModel(page).data(
        params.pageModel(page).index(0, 0), PageModel.Value) == before + 1


def test_a_macro_label_reaches_the_detail(param_map):
    """The macro names are the detail's first column, and they arrive from the
    preset rather than from the map."""
    params = Params(param_map)
    page = params.macroPage
    detail = params.detailModel(page)
    param_id = detail.ids()[0]

    params.apply_labels({param_id: "cutoff"})
    assert detail.data(detail.index(0, 0), PageModel.Label) == "cutoff"


def test_the_slider_link_reaches_the_detail(param_map):
    """v1's `set_slider_macro` forgot to notify and the patch detail opened
    saying the slider drives "nothing" while the model knew which macro it
    drove. There is nothing to forget here — `linked` is a role."""
    params = Params(param_map)
    detail = params.detailModel(params.macroPage)
    params.set_slider_macro(1)
    linked = [detail.data(detail.index(i, 0), PageModel.ParamId)
              for i in range(detail.rowCount())
              if detail.data(detail.index(i, 0), PageModel.Linked)]
    assert linked == ["macro_1"]


def test_the_asked_count_is_not_doubled_by_the_second_model(param_map):
    """Every parameter now has two models and both are told about the ring, so
    a count over both would report `4 ASKED` as 8 — in the header, for ever."""
    params = Params(param_map)
    everything = len([p for p in param_map.params])
    assert params.askedCount == everything

    page = _fx_page(param_map)
    param_id = params.detailModel(page).ids()[0]
    params.apply({param_id: params.value(param_id)})
    assert params.askedCount == everything - 1
