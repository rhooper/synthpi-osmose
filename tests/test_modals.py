################################################################################
# test_modals.py — B5'S GATE: with a modal up, the sweep reaches NOTHING.
#
# ─── COVERING IS NOT DISABLING, AND THE DIFFERENCE HAS SHIPPED A BUG ───────
#
# `Modal.qml` swallows mouse events with a full-surface `MouseArea`, which looks
# like it settles the question and does not. A `TapHandler` on an item below
# gets its OWN delivery pass, and no overlay interrupts it — so v1's patch
# detail, whose CLOSE button sits exactly over the PRESETS tab, CHANGED PAGE as
# it dismissed. `enabled: false` is the only thing that stops a pointer handler.
# Qt Quick Controls' `Popup { modal: true }` has the identical hole, which is
# one of the two reasons this project does not use Controls.
#
# So the assertion cannot be "is there an overlay". It has to be: walk the live
# tree for everything that takes a tap, and require that with a modal open the
# only reachable targets are INSIDE it.
#
# ─── AND IT HAS TO BE A SWEEP ──────────────────────────────────────────────
#
# A test naming the targets it expects goes stale the moment somebody adds the
# next one, and this is precisely the failure where the new control is the one
# that leaks. `tap_targets()` walks the tree; a target added anywhere on the
# surface is covered by this without anyone remembering to add a case.
#
# The limitation, stated because every sweep in this project has one: A SWEEP
# ONLY COVERS WHAT THE FIXTURE POPULATES. `Surface` seeds a device and a library
# for exactly that reason — without them the header is inert, the browser has no
# rows and no menus, and this would pass against a surface with almost nothing
# on it.
################################################################################

import pytest
from PySide6.QtCore import Qt

from osmose.qt import probe

from .surface import (
    Surface,
    descend,
    describe,
    run_for,
    tap_targets,
)


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    yield built
    built.close()


@pytest.fixture
def surface_with_cursor(param_map, tmp_path):
    """Same, but as `--cursor` builds it — see the cursor section below."""
    built = Surface(param_map, tmp_path, keep_cursor=True)
    yield built
    built.close()


def under(item, target) -> bool:
    """Is `target` inside `item`'s subtree? The question the gate turns on."""
    walk = target
    while walk is not None:
        if walk is item:
            return True
        walk = walk.parentItem()
    return False


def reachable(surface):
    """Every item that would answer a finger RIGHT NOW.

    `tap_targets()` filters on VISIBILITY and not on `enabled`, which is right
    for the press sweep it was written for — there the question is "does this
    control react", and a disabled one is a separate failure. Here the question
    is the opposite one, so this adds the second half.

    **`isEnabled()`, never `property("enabled")`.** `enabled` is INHERITED down
    the item tree: `AppShell` sets it False on the header, and every tab inside
    still reports its OWN value as True. So the property says "I was not
    individually disabled" where the method says "a finger cannot reach me",
    and only the second is the question. Reading the property here reported
    twelve live targets under an open modal that a finger could not touch.
    """
    return [(item, handler) for item, handler in tap_targets(surface.window)
            if item.isEnabled()]


################################################################################
# The gate
################################################################################

@pytest.mark.parametrize("flag,value,name", [
    ("scanOpen", True, "scanModal"),
    # The patch detail is the one that actually proved this necessary: its
    # CLOSE button sits exactly over the PRESETS tab, so on v1 dismissing it
    # also changed page. Covering is not disabling.
    ("infoOpen", True, "infoView"),
    # Saved settings, 2026-11-23: SAVE from the panel's +, and one
    # setting's RENAME/DELETE — an id, the fixture's seeded setting.
    ("saveSettingOpen", True, "saveSettingModal"),
    ("settingActions", 1, "settingActionsModal")])
def test_a_modal_leaves_NOTHING_beneath_it_reachable(surface, flag, value,
                                                     name):
    """B5's gate, and the reason `AppShell` sets `enabled` rather than trusting
    the overlay to cover things."""
    before = reachable(surface)
    assert before, "nothing on the surface takes a tap — the fixture is dead"

    setattr(surface.models.view, flag, value)
    run_for(0.08)
    assert surface.models.view.modal, f"{flag} did not make the surface modal"

    panel = probe.named(surface.window, name)
    leaked = [item for item, _handler in reachable(surface)
              if not under(panel, item)]
    assert not leaked, (
        "%d target(s) are still live under an open %s:\n  %s"
        % (len(leaked), name, "\n  ".join(describe(i) for i in leaked)))


def test_the_device_tab_is_reachable_inside_infoView(surface):
    """The other half, and it is not a formality: `enabled: false` applied one
    level too high disables the modal along with everything else, which passes
    the test above perfectly and leaves a screen you cannot dismiss.

    `InfoView` is NOT a `Modal`, but the hazard is the SAME shape: it fills
    the surface, and whatever gates the rest of the surface must not also
    gate it — the identical proof `DeviceView` used to need for itself, before
    its content folded into this screen's own DEVICE tab (2026-08-07).
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)
    panel = probe.named(surface.window, "infoView")
    inside = [item for item, _h in reachable(surface) if under(panel, item)]
    assert len(inside) >= 3, (
        f"only {len(inside)} targets inside InfoView's DEVICE tab; expected "
        f"at least the three actions — RE-READ, SCAN and CLOSE")


def test_the_info_view_itself_is_reachable(surface):
    """`InfoView`'s own DIAGNOSTICS-tab half of the identical hazard the
    DEVICE-tab test above proves, for the screen the FAULT flash/REMOTE
    badge/SYSTEM button open."""
    surface.models.view.infoOpen = True
    run_for(0.08)
    panel = probe.named(surface.window, "infoView")
    inside = [item for item, _h in reachable(surface) if under(panel, item)]
    assert len(inside) >= 3, (
        f"only {len(inside)} targets inside InfoView; expected at least "
        f"the tabs, RE-READ and CLOSE")


################################################################################
# The cursor — "--cursor doesn't fix modals", reported testing on the Mac
################################################################################

def _dimmer(panel):
    """The modal's own full-surface swallow `MouseArea` — see `Modal.qml`."""
    found = descend(panel, lambda item: item.objectName() == "modalDim")
    assert len(found) == 1, (
        f"expected exactly one 'modalDim' under this modal; found {len(found)}")
    return found[0]


def test_a_modal_blanks_the_cursor_by_default(surface):
    """The behaviour every panel except `--cursor` wants: touching a modal
    never leaves a mouse arrow parked on it.

    `scanModal`, not the old `deviceModal` — DEVICE's own content moved into
    `DeviceView` 2026-08-06 and then into `InfoView`'s own DEVICE tab
    2026-08-07, neither of which is drawn through `Modal.qml` at all (see
    `test_the_device_tab_is_reachable_inside_infoView`'s own note) and so
    has no `modalDim` of its own to assert against. `scanModal` is still a
    real `Modal` instance and proves the identical mechanism.
    """
    surface.models.view.scanOpen = True
    run_for(0.08)
    panel = probe.named(surface.window, "scanModal")
    assert _dimmer(panel).property("cursorShape") == Qt.BlankCursor


def test_a_modal_leaves_the_cursor_ALONE_under_dash_dash_cursor(
        surface_with_cursor):
    """The bug: `--cursor` (`keep_cursor=True`) skips building `CursorPolicy`
    entirely, but `Modal.qml`'s own `MouseArea` set `Qt.BlankCursor`
    unconditionally — a decision QML made for itself, never routed through
    the Python object `--cursor` silences. `Ui.cursorManaged` is the fix:
    threaded from `keep_cursor` through `registry.build`, read directly in
    the QML. Without it this modal shows a blank cursor regardless of the
    flag, which is exactly what was reported testing on the Mac with a real
    mouse."""
    surface_with_cursor.models.view.scanOpen = True
    run_for(0.08)
    panel = probe.named(surface_with_cursor.window, "scanModal")
    assert _dimmer(panel).property("cursorShape") == Qt.ArrowCursor


################################################################################
# The screensaver row (2026-08-03): six pieces, triggered by hand
################################################################################

def _piece_button(surface, label):
    """The saver button whose face reads `label` — found by what is DRAWN,
    so a test cannot pass against a button whose caption moved."""
    for button in probe.find_all(surface.window, "saverPiece"):
        texts = descend(button, lambda c: "Text" in c.metaObject().className())
        if any(t.property("text") == label for t in texts):
            return button
    raise AssertionError(f"no saver button labelled {label!r} in the menu")


def test_the_menu_offers_every_piece_the_saver_has_at_finger_size(surface):
    """The buttons are a Repeater over `Screensaver.names` — the QML's own
    list, so this is a JOIN assertion and not a count: the menu can never
    offer a piece the Loader has not got, and a seventh piece grows a seventh
    button without anyone remembering to add it."""
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)

    saver = probe.named(surface.window, "screensaver")
    names = saver.property("names")
    names = list(names.toVariant() if hasattr(names, "toVariant") else names)
    buttons = probe.find_all(surface.window, "saverPiece")
    assert len(buttons) == len(names), (
        f"{len(buttons)} buttons for {len(names)} pieces — the menu and the "
        f"Loader disagree about what exists")

    for name in names:
        button = _piece_button(surface, name.upper())
        assert min(button.width(), button.height()) >= 28, (
            f"the {name} button is under the 28px finger minimum: "
            f"{describe(button)}")
        assert button.isEnabled(), (
            f"the {name} button refuses the finger with the fixture's patch "
            f"seeded — nothing here is silent")


def test_a_silent_spectrogram_DISABLES_only_its_OWN_button(surface):
    """No midi ring at all (`--ring-mb 0`), 2026-08-09 — and it must silence
    exactly one button and no other. (Until 2026-09-25 the 3D pieces had
    their own cause, an empty patch, which this had to leave alone.)"""
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)
    button = _piece_button(surface, "SPECTROGRAM")
    assert button.isEnabled(), "the fixture's ring is real; nothing is silent"

    surface.models.spectrogram.attach(None)   # simulates --ring-mb 0
    run_for(0.05)
    assert not button.isEnabled(), (
        "the spectrogram button still answers a finger with no ring at "
        "all — the tap would buy a whole dwell of deliberate nothing")
    others = [b for b in probe.find_all(surface.window, "saverPiece")
              if b is not button]
    assert all(b.isEnabled() for b in others), \
        "an unavailable ring disabled more than the one piece it silences"


def test_the_screensaver_caption_NAMES_the_piece_that_is_ACTUALLY_silent(surface):
    """The caption is composed from LIVE causes, not a single fixed sentence:
    that a reason is computed correctly is not proof it ever reaches a pixel.
    One cause is live today (the 3D pieces' empty-patch cause went with them,
    2026-09-25); the composition is what lets a second join it.
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)
    caption = probe.named(surface.window, "saverCaption")
    assert not caption.isVisible(), \
        "nothing is silent, and the caption is showing text anyway"

    surface.models.matrix.set_cells({})
    run_for(0.05)
    assert not caption.isVisible(), (
        "an empty patch silences nothing since the 3D pieces went — the "
        "caption is blaming a piece that is not there")

    surface.models.spectrogram.attach(None)   # simulates --ring-mb 0
    run_for(0.05)
    assert caption.isVisible()
    assert "spectrogram has no midi ring" in caption.property("text")


def _device_tab_open(surface) -> bool:
    """Is `InfoView` up on its DEVICE tab — the screensaver picker's own
    screen since 2026-08-07, and the two-property idiom (`infoOpen` AND
    `infoView`) that replaced the single `deviceOpen` flag `DeviceView`
    used to carry. Bundled here so every picker-return assertion below
    asks the SAME question rather than restating the pair by hand."""
    return surface.models.view.infoOpen and surface.models.view.infoView == "device"


def _waking_touch(surface, item):
    """One touch gesture at `item`'s centre — press, then release.

    A REAL TOUCH, NOT A MOUSE CLICK, and the difference is the whole test.
    `QTest.mousePress` at a new position synthesises a MouseMove first —
    measured: [MouseMove, Press] — and a bare move wakes WITHOUT being
    swallowed (there is no gesture to swallow, and consuming one would
    strand whatever was tracking it), so the press then arrives awake and
    is delivered. That is correct desktop behaviour and it is not the
    panel's: glass opens a gesture with TouchBegin and no move precedes
    it, which is the exact case the swallow exists for.
    """
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtTest import QTest

    at = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    finger = QPoint(int(at.x()), int(at.y()))
    touch = QTest.createTouchDevice()
    QTest.touchEvent(surface.window, touch).press(1, finger, surface.window) \
        .commit()
    run_for(0.02)
    QTest.touchEvent(surface.window, touch).release(1, finger, surface.window) \
        .commit()
    run_for(0.05)


def test_a_saver_button_GENUINELY_starts_the_saver_and_a_touch_wake_RETURNS_to_the_picker(surface):
    """The EFFECT, end to end through the real policy — a reachability sweep
    asks whether a control answers, never what the answer was, and RESTORE
    answered every finger for months by raising a TypeError.

    Four claims in one journey, because they are one mechanism:

      * the tap starts the SCREENSAVER on the piece it names, through
        `IdlePolicy.sleep_now` — a state the policy DERIVED, not one the
        button forced, so the poll cannot overwrite it a second later;
      * the menu is shut on the way, so the wake lands on the panel and not
        on a modal somebody opened ten minutes ago;
      * the next touch WAKES — and because THIS saver was picked by hand,
        the picker comes back, so the next piece is one tap away;
      * and the reopened menu does not re-arm the sleep: only a finger on a
        piece calls `sleep_now`, so the panel stays awake with the menu up.

    The touch aims at a PIECE BUTTON on purpose: while the saver is up the
    menu is closed and the button is not there, so a swallowed touch does
    nothing there — and a menu open afterwards is the policy's doing, not a
    delivery. (The swallow's own end-to-end proof lives in the timed-out
    test below, where no menu opens to mask a leak.)
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)

    button = _piece_button(surface, "CHLADNI")
    _waking_touch(surface, button)          # awake + menu up: a plain tap

    saver = probe.named(surface.window, "screensaver")
    assert surface.models.device.idleState == "saver", \
        "the tap did not put the panel to sleep"
    assert saver.property("active"), "the state moved and the saver did not"
    assert saver.property("index") == 2, \
        "the saver opened on a piece other than the one the button names"
    assert not surface.models.view.infoOpen, \
        "the menu is still open behind the screensaver"

    # The waking touch. Aimed where the button WAS — under the saver there
    # is nothing to deliver to, so what this touch does is entirely the
    # policy's answer: wake, swallow, and put the picker back.
    _waking_touch(surface, button)

    assert surface.models.device.idleState == "awake", \
        "a touch did not wake the manually started saver"
    assert not saver.property("active")
    assert _device_tab_open(surface), (
        "the waking touch did not return to the screensaver picker — a "
        "hand-started saver's touch wake is the one wake that must")

    # And it cannot loop: the reopened menu is not a trigger. Let the
    # one-second poll have another word and require the panel still awake.
    surface.shell.idle.pump()
    run_for(0.05)
    assert surface.models.device.idleState == "awake", \
        "reopening the picker re-armed the sleep"
    assert _device_tab_open(surface)
    surface.assert_quiet()


def test_a_TIMED_OUT_saver_wakes_to_the_surface_and_the_swallow_still_holds(surface):
    """A saver nobody picked wakes to the panel, as it always has — and this
    is where the swallow's end-to-end proof now lives: the touch aims at the
    TEMPO BUTTON, a target whose delivery has an unmistakable effect (it
    navigates to the arp page — `tempoTap` in `Header.qml`), so a leaked
    delivery and a wrongly-returned picker both fail the same assertion, each
    naming itself. It stands in for the WORDMARK, which served this role
    until 2026-08-06: the owner asked for the wordmark's own `TapHandler`
    removed, so a touch landing on it now has nothing to leak."""
    import time

    before_page = surface.models.view.page

    # The timeout's own road: backdate the machine and let the poll derive
    # `saver` — exactly what ten idle minutes do, with no hand anywhere.
    surface.shell.idle._machine.sleep(time.monotonic())
    surface.shell.idle.pump()
    run_for(0.05)
    assert surface.models.device.idleState == "saver"

    tempo = probe.named(surface.window, "tempoButton")
    _waking_touch(surface, tempo)

    assert surface.models.device.idleState == "awake", \
        "a touch did not wake the timed-out saver"
    assert surface.models.view.page == before_page, (
        "the page moved after a TIMED-OUT saver's touch wake — the waking "
        "touch leaked through the swallow and pressed the tempo button")
    assert not surface.models.view.infoOpen, (
        "the device menu is open after a TIMED-OUT saver's touch wake — "
        "the picker return fired for a saver nobody picked")
    surface.assert_quiet()


def test_a_PLAYING_wake_of_a_hand_started_saver_leaves_the_surface_clear(surface):
    """The distinction that decides whether this feature is pleasant or gets
    removed: waking a hand-started saver by PLAYING means somebody picked up
    the instrument, and a menu appearing over the surface because they played
    a chord is a fault. The panel wakes; nothing opens.

    The activity source is swapped for a counter the test can advance —
    the shell's real one is `Engine.keys_received`, and this is the same
    counter-moved path a decoded performance message drives.
    """
    played = [0]
    surface.shell.idle._activity_source = lambda: played[0]

    surface.models.device.sleepNow()        # the menu's route, via the signal
    run_for(0.05)
    assert surface.models.device.idleState == "saver"

    played[0] += 3                          # a chord, not a finger
    surface.shell.idle.pump()
    run_for(0.05)

    assert surface.models.device.idleState == "awake", \
        "playing did not wake the panel"
    assert not surface.models.view.infoOpen, (
        "a PLAYING wake reopened the screensaver picker — the menu must "
        "only return for a touch")
    surface.assert_quiet()


def test_the_patch_detail_answers_a_finger_everywhere_it_offers_one(surface):
    """Its own half of the gate, and a finger-size sweep over what it opens.

    A handful of named actions and the tag chips, and every one of them has
    to be reachable AND big enough. This is where a sweep earns its keep: the
    detail is the densest thing on the surface — thirty-odd rows in six
    columns at 20px each — and NONE of those rows is a target. Only the
    buttons and the chips are, so a control that drifted under the 28px
    minimum among them would be invisible to review.

    THE CHIPS ARE THE ONES TO WATCH. v1's escaped its press sweep for their
    whole existence because the fixture's preset carried no tags, so they
    rendered empty with their handlers off. `Surface` seeds five tag codes
    across four groups for exactly that reason.
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "patch"
    run_for(0.08)
    panel = probe.named(surface.window, "infoView")

    inside = [item for item, _h in reachable(surface) if under(panel, item)]
    named = {item.objectName() for item in inside}
    # RESET (`detailRestore`), VERIFY and HELP are NOT in this list any more:
    # they left this screen entirely 2026-08-06 for `MatrixPage.qml`, the
    # grid's own page — `test_matrix_editor.py`'s own
    # `test_VERIFY_and_HELP_live_on_the_hero_row_and_only_on_the_matrix_view`
    # and `test_NOTHING_on_the_matrix_editor_is_under_the_finger_minimum`
    # sweep that page. RE-READ is UNCONDITIONAL here now (see InfoView.qml
    # itself): with `points` gone from `INFO_VIEWS`, its old exclusion on
    # the matrix view can never fire.
    for wanted in ("detailClose", "detailReread",
                   "detailViewSegment", "detailTag"):
        assert wanted in named, (
            f"{wanted} takes no tap on an open patch detail; the page offers "
            f"{sorted(n for n in named if n)}")

    # ── THE FINGER MINIMUM, AND THE TWO KINDS THAT DO NOT MEET IT ────────
    #
    # 28px in the SMALLER dimension, which for a tag chip is its height and for
    # a view segment its width — measured both ways rather than assuming which.
    #
    # TWO KINDS ARE EXEMPT AND BOTH ARE INHERITED FROM v1, unchanged by the
    # port, which is the only reason they are exempt rather than fixed:
    #
    #   detailTag    22px tall (`root.chipHeight`), 106-219 wide. The columns
    #                are budgeted to the pixel — six spare in the preset
    #                panel's 190, and this page is denser still — so six more
    #                pixels a chip row is several rows off the bottom of the
    #                tag columns, silently, which is the failure mode this
    #                project has actually had.
    #   DetailBlock  17px. The section HEADING, which navigates to the page its
    #                readings live on. Its caption is the affordance and the
    #                row beneath it is 20px of unreachable text, so in practice
    #                the target reads taller than it measures.
    #
    # Both are real and both are worth fixing WITH the layout rather than in
    # passing, since changing either breaks the Stage B gate that says this
    # page draws identically to v1. Pinned by NAME and by COUNT so a new
    # undersized target still fails, and so fixing one of these fails too —
    # which is the point: an exemption that outlives its reason is a rule
    # nobody is enforcing.
    INHERITED_SMALL = {"detailTag", "DetailBlock"}
    small = [item for item in inside if min(item.width(), item.height()) < 28]
    unexpected = [describe(item) for item in small
                  if (item.objectName()
                      or item.metaObject().className().split("_")[0])
                  not in INHERITED_SMALL]
    assert not unexpected, (
        "%d NEW target(s) on the patch detail are under the 28px finger "
        "minimum:\n  %s" % (len(unexpected), "\n  ".join(unexpected)))
    assert small, (
        "nothing on the patch detail is under 28px any more — if the tag "
        "chips and the section headings were given the height they need, "
        "delete INHERITED_SMALL and assert the minimum outright")


def test_RESTORE_asks_for_a_recall_of_the_presets_own_slot_and_STAYS(surface):
    """It called a method that does not exist, from B5 until 2026-08-03.

    `AppShell.qml` read `Library.recall(bank, program)`. `Library` has
    `selectPreset` and has never had `recall`, so every press threw
    `TypeError: Property 'recall' of object Library is not a function` and
    abandoned the handler on its FIRST line — which is why the modal did not
    even shut, and why the fault looked identical from all three views: the
    footer is shared between them.

    NOTHING COULD SEE IT, and that is the part worth pinning. The reachability
    sweep above finds `detailRestore` in the tree and stops there; it asks
    whether a control ANSWERS a finger, never what the answer was. And the
    surface fixture set no address, so `canRestore` was false, the handler was
    `enabled: false`, and a sweep that walks for ENABLED handlers stepped over
    the one broken control on the page. Both ends are fixed: `tests/surface.py`
    supplies an address as `wiring._locate` does, and this asserts the effect
    rather than the affordance.

    THE BUTTON SAYS `RESET` AND LIVES ON THE MATRIX PAGE NOW (2026-08-03,
    "have restore stay on the matrix"; moved with the grid to `MatrixPage.qml`
    2026-08-06 — the SAME pin, carried forward) — the label and the address
    changed and the binding must not have, which is exactly what an effect
    test is for and a rename is exactly when it earns its keep. The page
    switch below is the move, made the way the panel makes it.

    AND IT NO LONGER SHUTS ANYTHING (2026-08-04, still true 2026-08-06 now
    that there is no modal to shut). "Stay on the matrix" was half done: the
    button was pinned there and then closed the modal, which is the same
    fault by a longer route. See the assertions.

    `assert_quiet` is not decoration here — it is what would have caught it on
    the day. A throwing binding is a warning and nothing else.
    """
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    surface.models.view.page = "points"
    run_for(0.08)

    assert surface.models.current.canRestore, (
        "the fixture supplies no slot, so RESTORE is disabled and this test "
        "would pass against a button nobody can press — see tests/surface.py")

    asked = []
    surface.models.library.recallRequested.connect(
        lambda bank, program: asked.append((bank, program)))

    # RESET lives on `MatrixPage.qml`, which is `MatrixWindow.qml`'s content
    # now (2026-08-07) — a different top-level window from `surface.window`,
    # see `ViewState.matrixWindowOpen`'s own docstring.
    button = probe.named(surface.matrix_window, "detailRestore")
    centre = button.mapToScene(button.boundingRect().center()).toPoint()
    QTest.mouseClick(surface.matrix_window, Qt.LeftButton, Qt.NoModifier,
                     QPoint(int(centre.x()), int(centre.y())))
    run_for(0.05)

    address = surface.models.current.address
    assert asked == [(address["bank"], address["program"])], (
        "RESTORE asked for %r, and the loaded preset is at bank %s program %s"
        % (asked, address["bank"], address["program"]))
    # AND IT STAYS ON THE MATRIX PAGE. This asserted the OPPOSITE until
    # 2026-08-04, back when RESET lived inside a modal that a stray second
    # line closed. There is no modal to close any more — MATRIX is a page —
    # so the proxy this used to need (did the modal stay open) is gone, and
    # the recall assertion above IS the completion check; this is just the
    # navigation half, that pressing RESET does not itself leave the page.
    assert surface.models.view.page == "points", (
        "RESET navigated the panel off the matrix page — it is pinned there "
        "and what it discards is only visible on it")
    surface.assert_quiet()


def test_a_tag_on_the_patch_detail_does_not_ALSO_recall_the_preset(surface):
    """`gesturePolicy` is why this is worth pinning.

    `WithinBounds` and `ReleaseWithinBounds` both take an EXCLUSIVE grab, and a
    handler that takes one makes the handler UNDERNEATH fire as well — measured
    on the browser, where tapping a preset's star also recalled it. The chips
    here sit over the tag column and under nothing, but the modal is over the
    whole surface, so a policy change on either would be silent.
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "patch"
    run_for(0.08)
    recalled = []
    surface.models.library.recallRequested.connect(
        lambda bank, program: recalled.append((bank, program)))

    chips = probe.find_all(surface.window, "detailTag")
    assert chips, "the fixture's preset carries no tags"
    handler = next(child for child in chips[0].children()
                   if "TapHandler" in child.metaObject().className())
    handler.tapped.emit(None, None)
    run_for(0.02)
    assert recalled == [], "tapping a tag recalled something"


def test_the_INFO_view_says_which_instrument_and_keeps_its_two_silences_apart(surface):
    """TODO item 6: the identity was measured, logged and invisible.

    Asserted at the DRAWN item — `detailInstrument`, the value Text itself —
    and not at the model, because a test that asserts about a model can never
    tell you the model is connected to anything. Three states, in the order a
    session meets them:

      * NO DUMP YET — "not yet stated". The panel's state for the first
        second and a half of every session, and a correct one rather than an
        error: the Osmose answers no discovery request, so there is nothing
        to ask and nothing to wait for.
      * A dump that STATED it — the committed capture, whose identity CCs
        say firmware 10.52, hardware 6 = Osmose.
      * A dump that DID NOT — "not stated in this capture". A collection the
        device volunteers opens ON the first `ccStream` and the identity CCs
        precede it, so a front-panel preset change decodes perfectly with no
        identity in it. That must not read as a value and must not read as
        "not yet stated" either: one silence is *nothing has arrived*, the
        other is *this capture did not carry it*.
    """
    import json as jsonlib
    from dataclasses import replace as dc_replace
    from pathlib import Path

    import mido

    from osmose.core.state import patch_from_dump
    from osmose.wire.dump import decode
    from osmose.wire.haken import CC

    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    run_for(0.08)

    line = probe.named(surface.window, "detailInstrument")
    assert line.isVisible(), "the INFO view is up and the line is not drawn"
    assert line.property("text") == "not yet stated", (
        "the fixture has seeded no dump, so the line must say the session "
        "has not been told yet — got %r" % line.property("text"))

    capture = (Path(__file__).parent / "fixtures"
               / "config-dump-alpha.json")
    dump = decode([mido.Message.from_bytes(b)
                   for b in jsonlib.loads(capture.read_text())])
    surface.models.current.set_patch(patch_from_dump(dump))
    run_for(0.05)
    assert line.property("text") == "firmware 10.52, Osmose", (
        "the committed capture states its identity and the drawn line does "
        "not — got %r" % line.property("text"))

    stripped = dc_replace(dump, ch16_cc={
        k: v for k, v in dump.ch16_cc.items()
        if k not in (int(CC.VERS_HI), int(CC.VERS_LO), int(CC.CVC_HIGH))})
    surface.models.current.set_patch(patch_from_dump(stripped))
    run_for(0.05)
    assert line.property("text") == "not stated in this capture", (
        "a read dump with no identity CCs is a different silence from no "
        "dump at all — got %r" % line.property("text"))
    surface.assert_quiet()


def test_the_device_menu_names_the_instrument_and_the_line_is_sticky(surface):
    """The OTHER home of the identity, making the OTHER claim.

    The INFO view above answers for a CAPTURE, so a dump without the identity
    CCs honestly reads "not stated in this capture" there. This menu answers
    for the SESSION — which firmware am I arguing with — and binds to
    `Device.identity`, the engine's per-connection copy, so nothing per-dump
    can blank it. Asserted at the DRAWN item, and the three states are the
    session's rather than the capture's:

      * connected, no dump yet — "not yet stated": ~1.5 s of every session,
        correct rather than an error, since the Osmose answers no discovery
        request and there is nothing to ask.
      * stated — the phrase the engine built from the dump.
      * no instrument at all — "—", the same absence PORT shows: an absent
        device has no firmware to be silent about.
    """
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)

    line = probe.named(surface.window, "menuIdentity")
    assert line.isVisible(), "the device menu is up and the line is not drawn"
    assert line.property("text") == "not yet stated", (
        "the fixture's device is seen with no dump heard, so the line must "
        "say the session has not been told — got %r" % line.property("text"))

    surface.models.device.set_identity("firmware 10.52, Osmose")
    run_for(0.05)
    assert line.property("text") == "firmware 10.52, Osmose", (
        "the session learned the identity and the drawn line does not say it "
        "— got %r" % line.property("text"))

    surface.models.device.set_identity("")
    surface.models.device.set_seen(False)
    run_for(0.05)
    assert line.property("text") == "—", (
        "with no instrument there is nothing to be 'not yet stated' ABOUT — "
        "got %r" % line.property("text"))
    surface.assert_quiet()


def test_everything_comes_back_when_the_modal_shuts(surface):
    """A gate that does not lift is a panel you have to restart."""
    before = len(reachable(surface))
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.08)
    surface.models.view.infoOpen = False
    run_for(0.08)
    assert len(reachable(surface)) == before
    surface.assert_quiet()


################################################################################
# One at a time
################################################################################

def test_handing_over_never_drops_the_gate(surface):
    """SCAN PRESETS closes the device menu and opens the scan panel. If the
    menu shut FIRST and the panel opened after, `modal` would be false for the
    frame in between and the whole surface live underneath — which is one tap
    landing somewhere nobody aimed."""
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "device"
    run_for(0.05)

    seen: list[bool] = []
    surface.models.view.modalChanged.connect(
        lambda: seen.append(surface.models.view.modal))

    # The order `AppShell` uses: open the next, then close this one.
    surface.models.view.scanOpen = True
    surface.models.view.infoOpen = False
    run_for(0.05)

    assert surface.models.view.modal, "the gate is down after the hand-over"
    assert False not in seen, (
        "`modal` dropped to False during the hand-over — the surface was live "
        "underneath for at least one notification")


def test_the_detail_DRAWS_the_rows_the_control_row_dropped(surface):
    """The binding `PatchDetail.qml` warns about in prose, asserted in pixels.

    Its own header says *"`Params.detailModel(page)`, never
    `Params.pageModel(page)`. They are two models of one page and they want
    opposite things"* — the row drops a control the loaded FX algorithm has not
    got, and the detail KEEPS it, drawn named and struck through, because on a
    readout that absence is a fact and one of the more useful ones.

    MEASURED 2026-08-03: all ten `Params.detailModel(` call sites in that file
    replaced with `Params.pageModel(` and **203 tests passed**. Two things were
    wrong at once and both were needed to make it visible.

    `test_models.py` asserts `detailModel` behaves — three tests, all sound —
    and a model test can never say the model is attached to anything. That is
    this project's oldest lesson and it has its own entry in CLAUDE.md.

    And the fixture could not have shown it anyway: `tests/surface.py` applied
    NO parameter value, so no FX algorithm was ever loaded, so nothing was ever
    dropped, so the two models were row-for-row identical on all nine pages and
    the substitution changed nothing to see. That is the SEVENTH place the
    fixture-leaves-the-subject-invisible pattern has appeared here. With
    `fx_algorithm: 4` seeded the FX page reads 6 rows against the detail's 8.

    THE COUNTS COME FROM THE MODELS AND ARE NOT WRITTEN DOWN. A literal 6 and 8
    would pin this preset's algorithm rather than the rule, and would have to be
    edited by whoever next changes the fixture — at which point the easy repair
    is to change the numbers and not to ask why they moved.
    """
    params = surface.models.params
    row_rows = params.pageModel("fx").rowCount()
    detail_rows = params.detailModel("fx").rowCount()
    assert detail_rows > row_rows, (
        f"the FX row model and the detail model agree at {row_rows} rows, so "
        f"binding the detail to the wrong one is undetectable. The fixture is "
        f"supposed to seed an algorithm that NARROWS the row — has "
        f"`fx_algorithm` moved, or stopped dropping anything?")

    surface.models.view.infoOpen = True
    surface.models.view.infoView = "patch"
    run_for(0.12)

    band = probe.named(surface.window, "detailBand")
    struck = [item for item in descend(band, lambda i: True)
              if item.property("dim") is True]
    assert len(struck) >= detail_rows - row_rows, (
        f"the patch detail draws {len(struck)} struck-through row(s) where the "
        f"FX algorithm leaves {detail_rows - row_rows} control(s) unused. It is "
        f"bound to `Params.pageModel` rather than `Params.detailModel`, so a "
        f"dial this sound has not got is silently absent instead of being "
        f"named and dashed — and nothing on screen distinguishes the two.")
    surface.assert_quiet()


def test_the_INFO_view_DRAWS_the_log_newest_first_from_a_real_record(surface):
    """The viewer over the ring, asserted at the PIXEL side of the join: a
    record logged now must appear in the live tree, above a record logged
    before it. A model test can never tell you the model is connected to
    anything — and this list is the one place a fault is READABLE on the
    appliance, which has no other channel.
    """
    from PySide6.QtCore import QPointF

    from osmose import log as applog

    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    run_for(0.08)

    log_list = probe.named(surface.window, "detailLogList")
    assert log_list.isVisible(), "the INFO view is up and the log pane is not"

    applog.logger("ui").info("viewer check: the older record")
    applog.logger("ui").info("viewer check: the newer record")
    surface.models.log.poll(0.0)
    run_for(0.08)

    def drawn(marker):
        rows = [item for item in descend(log_list, lambda c: True)
                if marker in str(item.property("text") or "")]
        assert rows, "%r never reached the drawn list" % marker
        return rows[0]

    older = drawn("the older record")
    newer = drawn("the newer record")
    assert (newer.mapToScene(QPointF(0, 0)).y()
            < older.mapToScene(QPointF(0, 0)).y()), \
        "newest first: the younger record must be drawn ABOVE the older one"
    # The stamp travels to the pixels too — time, level, tag on the line.
    assert "[ui]" in str(newer.property("text"))
    assert "INFO" in str(newer.property("text"))
    surface.models.view.dismissModals()
    surface.assert_quiet()


def test_the_widest_provenance_line_fits_its_pane_without_eliding(surface):
    """The log pane took the band's right, so the account lines are CLAMPED
    now — a Row lays out past its parent quite happily, and before the pane
    existed there was nothing for them to draw over. Eliding is the backstop,
    and for THE DUMP's line the backstop is not survivable: its last word is
    `complete`/`TRUNCATED`, the one word the INFO view exists to show. So the
    0.62 split is pinned at the widest known state, the committed capture."""
    import json as jsonlib
    from pathlib import Path

    import mido

    from osmose.core.state import patch_from_dump
    from osmose.wire.dump import decode

    capture = (Path(__file__).parent / "fixtures"
               / "config-dump-alpha.json")
    dump = decode([mido.Message.from_bytes(b)
                   for b in jsonlib.loads(capture.read_text())])
    surface.models.current.set_patch(patch_from_dump(dump))
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    run_for(0.08)

    band = probe.named(surface.window, "detailInfoBand")
    lines = [item for item in descend(band, lambda c: True)
             if "messages" in str(item.property("text") or "")
             and "streams" in str(item.property("text") or "")]
    assert lines, "THE DUMP's account line is not in the drawn tree"
    text = lines[0]
    assert text.property("implicitWidth") <= text.width() + 0.5, (
        "the dump line is being elided: it wants "
        f"{text.property('implicitWidth'):.0f}px and has {text.width():.0f} — "
        "and the word it loses first is complete/TRUNCATED")
    surface.models.view.dismissModals()
    surface.assert_quiet()


def test_the_INFO_view_carries_the_librarys_own_scan_state(surface):
    """Missing from this pane entirely until now — the only place any of
    `Library`'s own scan counts showed was `DeviceMenu`'s PRESETS row,
    behind the wordmark, two taps from here. Same wording, so the two
    never disagree about the same numbers in different words; asserted
    at the DRAWN text for `test_the_INFO_view_says_which_instrument...`'s
    own reason, not at the model."""
    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    run_for(0.08)

    def library_line():
        for item in descend(probe.named(surface.window, "detailInfoBand"),
                             lambda c: True):
            text = str(item.property("text") or "")
            if "known" in text and ("scanned" in text or "unscanned" in text):
                return item
        return None

    # The fixture's OWN default: a fresh, empty test database, so every one
    # of the real store's 640 slots (5 banks x 128) counts as unscanned
    # until `wiring.py`'s own `adopt()` says otherwise — `SAMPLE_LIBRARY`'s
    # 4 rows are a separate overlay and do not touch this count.
    line = library_line()
    assert line is not None, "the library's scan state is not drawn"
    assert line.property("text") == "4 known  ·  640 unscanned", (
        line.property("text"))
    alert_colour = str(line.property("color"))

    # Fully scanned — the same wording DeviceMenu's own PRESETS row uses
    # for the identical numbers, and the housekeeping colour returns.
    surface.models.library.set_slots(0, 3)
    run_for(0.02)
    line = library_line()
    assert line.property("text") == "4 known  ·  all scanned  ·  3 empty"
    assert str(line.property("color")) != alert_colour, (
        "a fully-scanned library must not still read as needing attention")

    surface.models.view.dismissModals()
    surface.assert_quiet()


def test_a_drawn_fault_line_does_not_look_like_a_routine_one(surface):
    """The viewer's whole job is triage at a glance, so a fault must be told
    apart from housekeeping by COLOUR and not by reading every line. Asserted
    as a difference between two live delegates rather than against a named
    hex, for the reason `_theme_call` exists in test_header: the palette is
    generated, and a hard-coded colour fails for reasons that have nothing to
    do with what is being tested."""
    from osmose import log as applog

    surface.models.view.infoOpen = True
    surface.models.view.infoView = "diagnostics"
    run_for(0.08)

    applog.logger("ui").info("colour check: routine")
    applog.logger("ui").error("colour check: the fault")
    surface.models.log.poll(0.0)
    run_for(0.08)

    log_list = probe.named(surface.window, "detailLogList")
    rows = {"routine": None, "the fault": None}
    for item in descend(log_list, lambda c: True):
        text = str(item.property("text") or "")
        for key in rows:
            if "colour check: " + key in text:
                rows[key] = item
    assert all(rows.values()), "both lines must be drawn to be compared"
    assert (str(rows["the fault"].property("color"))
            != str(rows["routine"].property("color"))), \
        "a fault line is drawn in the same ink as housekeeping"
    surface.models.view.dismissModals()
    surface.models.log.poll(9999.0)          # retire the flash the error armed
    surface.assert_quiet()
