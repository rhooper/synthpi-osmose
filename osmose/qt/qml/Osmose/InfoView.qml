// InfoView.qml — everything the panel knows: about the sound in the machine,
// about the last capture, AND about this session's own instrument. One
// full-screen destination, three tabs, labelled SYSTEM.
//
// The preset block on the macro row shows a name, an author and a handful of
// two-letter codes, because that is all that fits beside six knobs. This is
// where the rest of it goes, and it is deliberately DENSE: the panel is 1280 x
// 400 and there is no second screen to page to, so the way to show more is to
// column it, not to scroll it. Everything on a given tab is on screen at once.
//
// THREE TABS AS OF 2026-08-06's CONSOLIDATION, the owner's own words: "INFO
// will contain the tabs from PATCH and INFO, and the extra link from the
// osmose logo to the INFO tab contents can be removed." `PatchDetail.qml`
// used to hold PRESET/CONFIG behind a `patchButton` on the preset panel, and
// `Diagnostics.qml` (the old INFO band) sat inside `GlobalView`'s DIAGNOSTICS
// segment, reachable from the SAME full-screen surface as `DeviceMenu` via
// an internal DEVICE/DIAGNOSTICS toggle. Both doors were gone by the end of
// that day: this file became the one door left for "more about this sound
// or this session," reached from the wordmark's OWN sibling door
// (`DeviceView.qml`, DEVICE only, no path here) never being taken — the
// wordmark and the activity slot opened DEVICE; the FAULT flash, the REMOTE
// badge and the (still-named) INFO button opened THIS, and neither door led
// to the other.
//
// A FOURTH TAB, FORMULAS, JOINED THE SAME DAY — Part B of
// docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md, the
// standalone editor re-homed onto this door after being built against a
// `PatchDetail.qml` that had already retired by the time it landed (see
// that document's own §5.1).
//
// ...AND CONFIG AND FORMULAS BOTH LEFT AGAIN, THE SAME DAY, for
// `MatrixEditor.qml`'s own corner toggle — the grid's `points` page, not
// this one. Both had grown into occupants of the SAME kind of rectangle the
// grid already swaps for its picker, its help view and its (gated) MODULES
// prototype, and reading either one meant leaving the page that could WRITE
// to the instrument for a page that could not, then leaving again to get
// back. See `viewstate.INFO_VIEWS`'s own docstring and `Matrix.infoMode`'s
// for the fuller account of where they went and why. That left two tabs
// for the rest of that day:
//
//   DIAGNOSTICS   what did the last capture actually say — the provenance
//                 pane and the LOG/WIRE toggle, `Diagnostics.qml`'s own
//                 content, UNCHANGED by any of these moves: this file only
//                 decides where it is anchored, never what it reads or
//                 draws.
//   PRESET        the six curated columns below — what this sound DOES.
//
// A THIRD, DEVICE, JOINED 2026-08-07 — the owner's own instruction: "move
// Device button to a tab in INFO and rename INFO to SYSTEM." `DeviceView.
// qml` — `DeviceMenu`'s content, what this SESSION is talking to, until
// this point a THIRD independent full-screen destination reached from
// `activitySlot` with (deliberately, as of 2026-08-06) no path here at all
// — is GONE. `DeviceMenu` embeds below exactly as `Diagnostics`/the PRESET
// band do: unchanged content, only where it is drawn and the door it is
// reached through. `ViewState.deviceOpen`, the flag that used to open the
// old screen, is gone too — see `viewstate.INFO_VIEWS`'s own docstring for
// the fuller account of the retirement and why DEVICE reads as this
// screen's territory (the session, not the sound) rather than a fourth
// PRESET-shaped tab. `activitySlot` (`Header.qml`) and
// `MatrixWindowChrome.qml`'s own badge are the two doors that used to open
// `DeviceView`; both now open THIS screen on the DEVICE tab, the ordinary
// `infoOpen = true; infoView = "device"` idiom every other tab already
// used.
//
// THE LABEL IS SYSTEM NOW; THE FILE, THE PROPERTY NAMES AND THE `objectName`
// ARE NOT — the owner's instruction renamed what is READ, not what the code
// calls itself. `InfoView`, `infoOpen`, `infoView`, `INFO_VIEWS` all keep
// their names, the same restraint `Diagnostics.qml`'s own header takes for
// why `id: info` did not become `id: root` for its own, unrelated file
// split: renaming an identifier nobody outside this file sees is churn with
// no reader on the other end of it.
//
// PRESET's own six columns, deliberately not six equal ones. The tag columns
// carry names up to nineteen characters ("External Midi Clock") where the
// value columns carry a word and a number, so equal sixths would elide the
// left half of the page while leaving white space in the right.
//
//   PERFORMANCE   the six macros, named by the preset, with their values
//   CATEGORY/TYPE/CHARACTER      what the sound IS
//   MATRIX/SETTING               how it is BUILT
//   GLOBAL FX     the loaded algorithm and its dials
//   MASTER        the output stage as it is configured
//   the rest      EQ, bend and pedals, and what the dump alone knows
//
// Three sources meet here and PRESET is careful about which is which. The
// DEVICE supplies the name, author, tags and macro labels in every dump. The
// DATABASE supplies the slot, which a dump never can — the only ccBankH in a
// real capture is 126, the edit buffer — so an unscanned preset says so rather
// than showing a slot that was guessed. The PARAMETER MAP supplies the values,
// arriving already labelled for the current algorithm and output stage, which
// is why an FX dial reads "damping" here and not "Dial 5".
//
// ─── PRESET READS A DIFFERENT MODEL FROM THE CONTROL ROW, AND MUST ─────────
//
// `Params.detailModel(page)`, never `Params.pageModel(page)`. They are two
// views of one page and they want OPPOSITE things from it: a dial the loaded
// algorithm has not got is furniture on the row — an empty square that still
// asks to be read and still invites a finger — so the row leaves it out. Here
// it is a FACT, and one of the more useful ones on the tab, so it is named and
// struck through with a dash. Bound to the row's model this file would draw a
// column that silently shortens whenever the algorithm narrows, and the reader
// would have no way to tell a dial this sound has not got from one nobody
// thought to list. See `PageModel._drop_unused`.
//
// Nothing here is gated on a revision counter, and there is none to gate on.
// `Bridge.revision` exists purely to give these bindings something to depend
// on — with every path that changes a value obliged to remember to bump it. A
// model emits `dataChanged` and one row repaints.
//
// ─── EVERY ROW IS A DELEGATE OVER A MODEL, WHICH DECIDES ITS SHAPE ──────────
//
// `required property var model` and never `required property string label`: a
// `DetailRow` already HAS `label`, `value`, `tint` and `dim`, and a delegate
// that redeclares a base property gets two of them — the derived one shadows
// the base, so the delegate sets one and the drawing reads the other, with no
// warning. One `model` object carries every role and clashes with nothing.
//
// Filtering is `visible`, because a `Column` skips an invisible child entirely
// rather than spacing around it: a segmented control names the whole block
// beneath it — which reverb is loaded, whether the output stage is compressing
// or driving — so it is lifted out of the rows and set as a heading in its own
// right, by a second Repeater over the same model showing only what the first
// one hides.
//
// ── The whole geometry is inherited, on purpose ─────────────────────────────
//
// `content` below is 1264x384, EXACTLY the content area the old 1272x392
// `detailModal` gave `PatchDetail.qml` (1272 - 2*sideInset(4) wide, 392 -
// 2*inset(4) tall — and that panel itself sat 4px in from the 1280x400
// window on every side, `Modal.qml`'s own `edge`). `root`'s 8px margin on
// every side reproduces the SAME arithmetic without a `Modal` in the way:
// window edge (4) + panel inset (4) collapse into one 8px margin now that
// there is no panel, only a full-bleed chassis. That is why every number
// PRESET was already built against — the 6/6 padding, the 8/6 and 4/4 band
// margins below — needed NO change to move here: the content area they
// were measured against did not move. CONFIG's OWN numbers left WITH it,
// 2026-08-06 — `matrix_view.COLUMN_HEIGHT` budgets against `MatrixConfigBand.
// qml`'s rectangle now, a different one, and its own comment has that
// arithmetic.
//
// ── Everything here is a way IN ─────────────────────────────────────────────
// Every column on PRESET names something that exists elsewhere on the
// surface, and for a long while none of it was tappable: the page told you
// the compressor's threshold was 103 and left you to close it, remember that
// the output stage is on the Output tab, and find the knob. So each section
// now leads to the page its readings live on (`DetailBlock`), and each tag
// name to the browser narrowed to that tag. The screen closes as it goes — it
// covers the whole panel, and arriving somewhere with the view of it still
// shut is not arriving.
//
// What is NOT live, and why:
//   the MATRIX and SETTING tags   the browser has no filter menu for them, by
//                                 the same argument that puts them here — so a
//                                 filter set from one could not be seen or
//                                 removed. They are facts here, not links.
//   the DEVICE facts              matrix ids no control addresses. There is no
//                                 page for them to lead to.
//   the tag GROUP headings        the names beneath them are the targets; a
//                                 second target wrapped round the first would
//                                 be two handlers competing for one tap.
//
// ── And it is coloured by the same rules as everything else ─────────────────
// A heading carries the colour of the PAGE it leads to (`Theme.pageColour`), so
// two sections bound for the same page share a colour and that is the point. A
// macro's name carries its FAMILY colour (core/macro_meaning.py), the same one
// the knob on the macro row wears. The FX algorithm and its dial names carry
// the ALGORITHM's tint, exactly as the FX page's own labels do. And a tag name
// carries `Theme.tagColour`, as it does in all four other places a tag shows.
// Nothing here invents a colour; every one of them already meant something
// somewhere else.
//
// ── The grid is NOT here, and neither is CONFIG or FORMULAS any more ──────
// `points` (labelled MATRIX) left the old `PatchDetail` for its own page on
// the main tab strip, `MatrixPage.qml`, the SAME day's earlier promotion —
// it is the only view on this whole panel that can WRITE to the instrument.
// CONFIG (the id `matrix`, labelled CONFIG — do not confuse the two) and
// FORMULAS followed it there later, onto `MatrixEditor.qml`'s own corner
// toggle (see the file header for why). See `viewstate.INFO_VIEWS` and
// `Matrix.infoMode`.

import QtQuick 2.15
import Osmose 1.0

Item {
    id: root
    // NO `objectName` HERE — `AppShell.qml`'s own instantiation carries it
    // ("infoView"), the same convention `MatrixPage.qml` follows.

    // Handed down from AppShell to the embedded `DeviceMenu` below, exactly
    // as `DeviceView.qml` used to hand it down before this file absorbed
    // its content — see `DeviceMenu.qml`'s own header for why this is the
    // ITEM and not a list of names.
    property var saver: null

    // WI-FI's takeover of the DEVICE tab. Leaving the tab or SYSTEM closes it;
    // and while either is on screen, `Wifi` looks again every five seconds.
    property bool wifiOpen: false
    readonly property bool wifiWatched: ViewState.infoOpen && ViewState.infoView === "device"
    onWifiWatchedChanged: {
        Wifi.setWatching(wifiWatched)
        if (!wifiWatched)
            wifiOpen = false
    }
    Component.onCompleted: Wifi.setWatching(wifiWatched)

    signal dismissed()
    signal resynced()
    signal starred()
    signal restored()
    // Go to the page a section describes, and to the browser narrowed to one
    // tag. Both are answered by AppShell, which owns which page is up; this
    // item knows what each section IS and nothing about where the surface
    // currently stands.
    signal navigated(string page)
    signal browsed(string code)

    // ── The DEVICE tab's own actions ─────────────────────────────────────
    // Forwarded from the embedded `DeviceMenu` untouched — same names, same
    // arguments — the identical shape `DeviceView.qml` used to carry up to
    // `AppShell`, just prefixed `device*` so they read unambiguously beside
    // `resynced`/`dismissed` above, which answer for DIAGNOSTICS/PRESET
    // instead and behave differently (see `AppShell.qml`'s own handlers).
    // Reboot itself is GONE — see `AppShell.qml`'s own history note — so
    // there is no `deviceReboot` here to forward.
    signal deviceReread()
    signal deviceScan()
    signal deviceSaverPicked(int piece)

    Rectangle {
        anchors.fill: parent
        color: Theme.chassis
    }

    // The four page ids ARE stated, because they are a curation rather than a
    // fact about the map: EQ and the two pedal pages are here because a player
    // asks about them together, not because the YAML groups them.
    readonly property string fxPage: "fx"
    readonly property string masterPage: "output"
    readonly property string eqPage: "eq"
    // Bend range and the two pedal inputs read as one thing — what the body and
    // the feet do — however the tab strip divides them. TWO Repeaters in one
    // block rather than a `concat()`, which is the same picture: a Column
    // does not care how many Repeaters filled it.
    //
    // BEND RANGE HAS NO PAGE OF ITS OWN TO NAME HERE: it used to be `voice`, a
    // page that held only it and `preserve_bend` — so `Params.detailModel
    // ("voice")` was already exactly these two rows. The Playing/Voice merge
    // put both on `playing`, which this summary must NOT show in full (six
    // more controls besides), so the Repeater below reads
    // `Params.bendSummaryModel()` — a CURATED two-row model, not a page —
    // instead of `Params.detailModel(bendPage)`. `pedalPage` keeps naming a
    // real page because `assign` genuinely is exactly what the second
    // Repeater wants.
    readonly property string pedalPage: "assign"

    readonly property int rowHeight: 20
    // A ruled row is two pixels taller than a plain one: at 20px the 2px
    // level rule sits on the label's descenders, which is why the matrix view
    // carries no rules — its seventy-odd rows have no height to spare, where
    // the curated columns do.
    readonly property int ruledRowHeight: 22
    readonly property int chipHeight: 22
    readonly property int sectionGap: 6

    // Shares of the usable width, summing to 1. See the header. Set against the
    // longest thing each column really has to hold: "Sound Design" two abreast
    // in the character column, "External Midi Clock" across the construction
    // one, and "Pedal 2 / Slider" beside a pedal assignment in the last.
    readonly property var share: [0.155, 0.205, 0.160, 0.152, 0.130, 0.198]

    function columnWidth(i) {
        return (content.width - Theme.gap * 5) * share[i]
    }

    function columnX(i) {
        var x = 0
        for (var n = 0; n < i; ++n)
            x += columnWidth(n) + Theme.gap
        return x
    }

    // ── Reading a parameter ──────────────────────────────────────────────
    // The same numbers the wells show, as text. Theme owns the interpolation
    // so the EQ crossover reads "1.2 kHz" here exactly as it does on its knob.
    //
    // Takes the delegate's whole `model` object, whose keys are the model's
    // role names, so this is the one place a number is spelt and the row's
    // own render cannot come to disagree about how.

    function readingFor(p) {
        if (p.unused === true)
            return "—"
        if (p.widget === "segmented" || p.widget === "toggle") {
            // ONE RULE, `Theme.optionIndex` — the same one the caliper (or
            // the toggle's own face) reads, and the same one
            // `rows.Deriver.selected_option` applies. Checking `widget` by
            // name rather than "does it have options" is deliberate:
            // `fx_algorithm` and every discrete control carry `options` and
            // nothing else in the map does, so the two amount to the same
            // test, but the widget name is what a reader is asking about a
            // row two lines below.
            const i = Theme.optionIndex(p.options, p.value)
            // The raw number is right and is deliberately NOT captioned. The
            // scale says "not on this scale" because it has a scale to be off
            // of; a detail row is a value beside a name and the number IS the
            // whole reading.
            return i >= 0 ? p.options[i].label : String(p.value)
        }
        const unit = Theme.readoutUnit(p.value, p.lo, p.hi, p.display)
        return Theme.readout(p.value, p.lo, p.hi, p.display)
             + (unit !== "" ? " " + unit : "")
    }

    // A reading's share of its own travel, or -1 for no rule at all.
    //
    // THE RULE POLICY, for the performance column and the value columns to the
    // right: every reading that is a position in a 0-127 travel carries the
    // same 2px level rule, so a number reads one way wherever it appears.
    // Readings that are NOT proportions carry none — an option's name, the bend
    // range's count of semitones, the raw DEVICE facts — because a bar states
    // "this much of the available", and drawing one under a value with no
    // travel would state something false. An unused dial has a stored value and
    // nothing it is a proportion OF, so it gets none either.
    function levelOf(p) {
        if (p.unused === true)
            return -1
        return (p.value - p.lo) / Math.max(1, p.hi - p.lo)
    }

    function groupsIn(names) {
        var out = []
        var groups = CurrentPreset.tagGroups
        for (var i = 0; i < groups.length; ++i)
            if (names.indexOf(groups[i].group) >= 0)
                out.push(groups[i])
        return out
    }

    // The two tag columns differ only in which groups they carry, so they are
    // one piece of QML rendered twice rather than two that have to be kept in
    // step.
    readonly property var tagColumns: [
        groupsIn(["Category", "Type", "Character"]),
        groupsIn(["Matrix", "Setting", "Unrecognised"])
    ]

    readonly property var roman: ["i", "ii", "iii", "iv", "v", "vi"]

    // THREE TABS, as of 2026-08-07's DEVICE move (see the file header).
    // `macro` is the performance colour PRESET already heads its macros
    // with; `routing` is the same hue CONFIG and the DEVICE facts used to
    // share here, and DEVICE now shares it too — the segment TAB colour
    // groups by MEANING (`docs/UI_DESIGN.md`'s own rule), and DIAGNOSTICS
    // and DEVICE mean the same kind of thing: facts about the SESSION and
    // the MACHINE, where PRESET alone is about this particular sound. The
    // two never draw `on` at once — `ViewState.infoView` holds one id — so
    // sharing a hue between them costs nothing a reader could catch mid-tap.
    //
    // DIAGNOSTICS FIRST — the segment every entry point that opens this
    // screen without naming one lands on (`ViewState.infoOpen`'s own
    // reset), so the leftmost tab is also the default one, the same
    // relationship PRESET used to have when it was `DETAIL_VIEWS[0]`.
    readonly property var viewChoices: [
        { "id": "diagnostics", "label": "DIAGNOSTICS", "category": "routing" },
        // "PRESET", not "PATCH". The instrument's own screen, its manual, the
        // wire protocol (ccBankH/program), this project's database and every
        // other filename say PRESET; only the panel's own door ever said
        // PATCH, and a surface that calls one thing two names makes the
        // reader wonder whether they are two things.
        { "id": "patch",  "label": "PRESET", "category": "macro" },
        // DEVICE, not the old door's own SYSTEM — the SCREEN is SYSTEM now
        // (`PresetPanel.qml`'s button, `Header.qml`'s comments); this TAB,
        // one of three inside it, keeps naming what it actually shows —
        // `DeviceMenu`'s STATUS/INSTRUMENT/PORT/BUILD/PRESETS facts and its
        // RE-READ/SCAN actions, the identical content `DeviceView.qml` drew
        // full-screen until 2026-08-07 (minus Reboot, removed the same day
        // — see `AppShell.qml`'s own history note). `viewstate.INFO_VIEWS`'s
        // own docstring has the fuller account of the move.
        { "id": "device", "label": "DEVICE", "category": "routing" }
    ]

    // ── The content area — 1264x384, see the file header ─────────────────
    Item {
        id: content
        anchors { fill: parent; margins: 8 }

        // ── The hero ─────────────────────────────────────────────────────
        // Name, author, where it lives, the two tabs, and the two things
        // you can do about it.

        Item {
            id: hero
            anchors { top: parent.top; left: parent.left; right: parent.right }
            height: 52

            Rectangle {
                id: spine
                anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
                width: 8
                radius: 3
                // The same spine the browser runs down each row, in the same
                // colour, so the patch you opened looks like the row you tapped.
                color: Theme.tagColour(CurrentPreset.address.category !== undefined
                                       ? CurrentPreset.address.category : "")
            }

            // THE NAME, ALONE — the preset panel's `presetCredit` is the
            // only copy of the `by …` credit on the surface; this row does
            // not repeat it, and 20px of type are not spent competing with
            // two tabs and two buttons for a row that is never hidden.
            //
            // THE NAME IS THE THING ON THIS ROW THAT MUST NOT ELIDE — the
            // screen loses its subject without it.
            Text {
                anchors { left: spine.right; leftMargin: 14; right: marks.left
                          rightMargin: 18; verticalCenter: parent.verticalCenter }
                text: CurrentPreset.name
                color: Theme.ink
                elide: Text.ElideRight
                font { family: Theme.faceLabel; pixelSize: Theme.sizeValue
                       weight: Font.Medium }
            }

            Row {
                id: marks
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 14

                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 1

                    Text {
                        anchors.right: parent.right
                        text: CurrentPreset.address.categoryName !== undefined
                              ? CurrentPreset.address.categoryName : ""
                        visible: text !== ""
                        color: Theme.tagColour(
                                   CurrentPreset.address.category !== undefined
                                   ? CurrentPreset.address.category : "")
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                               letterSpacing: 1.0 }
                    }

                    Text {
                        anchors.right: parent.right
                        // Programs are shown as the Osmose's own screen counts
                        // them, from one; the wire counts from zero. The bank is
                        // the number the bank is addressed by, which is the only
                        // number there is for it.
                        text: CurrentPreset.address.placed === true
                              ? "bank " + CurrentPreset.address.bank
                                + "  ·  preset " + (CurrentPreset.address.program + 1)
                              : (CurrentPreset.address.known === true
                                 ? "no slot known yet"
                                 : "not in the database")
                        color: CurrentPreset.address.placed === true
                               ? Theme.inkDim : Theme.inkFaint
                        font { family: Theme.faceValue; pixelSize: Theme.sizeLabel }
                    }
                }

                // Favourites are OURS — the protocol has no such concept — which is
                // why this can only be offered for a preset whose slot is known.
                Text {
                    objectName: "detailStar"
                    anchors.verticalCenter: parent.verticalCenter
                    text: CurrentPreset.address.favourite === true ? "★" : "☆"
                    visible: CurrentPreset.address.placed === true
                    color: CurrentPreset.address.favourite === true
                           ? Theme.coral : Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeValue }
                    // A FINGER TARGET, not a glyph: the star's advance is
                    // 27px at this size in the suite's face (measured
                    // 2026-09-28 on the CI runner, which is what caught it —
                    // the Mac's sweep had let it through), and the finger
                    // minimum is 28. Floored at the minimum, centred, so the
                    // tap lands on the same pixels the eye does.
                    width: Math.max(implicitWidth, Theme.fingerMin)
                    horizontalAlignment: Text.AlignHCenter
                    TapHandler { onTapped: root.starred() }
                }

                // WHICH OF THE THREE TABS. Segments rather than one button
                // that says the next one, so the one you are on is on screen
                // as well as the one you are not — the screen always says
                // where you are. Each carries its OWN tab's hue when
                // selected.
                //
                // SIZED TO ITS OWN CAPTION, floored at `Theme.tabMinWidth`
                // (88px) — the same `Math.max(Theme.tabMinWidth, caption.
                // implicitWidth + 24)` idiom `TabStrip.qml`'s own tabs use.
                // The flat 72px this row carried through FORMULAS' own
                // arrival was sized for FOUR segments fighting one row for
                // width; at two, for the rest of 2026-08-06, "DIAGNOSTICS"
                // no longer had to survive on a segment sized for "CONFIG".
                // DEVICE joining 2026-08-07 costs this row nothing new: each
                // segment is still sized off its OWN caption rather than a
                // shared flat number, so a third short word ("DEVICE") does
                // not squeeze the two it sits beside the way a fourth,
                // flat-sized segment once did.
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    // Tighter than the 14 between the other marks, which is
                    // the whole of what makes these two read as one control.
                    spacing: 4

                    Repeater {
                        model: root.viewChoices

                        Rectangle {
                            id: segment
                            objectName: "detailViewSegment"
                            required property int index
                            // Indexed, never taken as `modelData`: under Qt 5 a
                            // `required property var modelData` in a delegate
                            // nested inside another Repeater's delegate can
                            // resolve to the OUTER one.
                            readonly property var entry: root.viewChoices[index]
                            readonly property bool on: ViewState.infoView === entry.id
                            readonly property color hue:
                                Theme.categoryColour(entry.category, on, false)

                            width: Math.max(Theme.tabMinWidth,
                                            caption.implicitWidth + 24)
                            height: 42
                            radius: Theme.radius
                            color: on ? Theme.fade(hue, 0.22) : Theme.chassis
                            border { width: 1; color: on ? hue : Theme.wellEdge }

                            Text {
                                id: caption
                                anchors.centerIn: parent
                                text: segment.entry.label
                                color: segment.on ? Theme.ink : Theme.inkDim
                                font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                                       letterSpacing: 1.6; weight: Font.DemiBold }
                            }

                            TapHandler {
                                onTapped: ViewState.infoView = segment.entry.id
                            }
                        }
                    }
                }

                // WHERE THE RESYNC LIVES. It belongs here rather than on a long
                // press: this panel has no hover, no tooltips and no manual, so
                // a gesture nothing on screen mentions is a gesture nobody
                // finds. It also belongs HERE in particular — every number on
                // PRESET came from the last dump, and the button that fetches
                // a new one should sit beside them and beside the count of how
                // many messages the last one took.
                //
                // UNCONDITIONALLY VISIBLE, across both tabs — the grid's own
                // VERIFY (`MatrixPage.qml`) commissions the identical
                // ~605-message configuration read and additionally judges it,
                // but that is a different page and a different button.
                Rectangle {
                    objectName: "detailReread"
                    anchors.verticalCenter: parent.verticalCenter
                    width: 132
                    height: 42
                    radius: Theme.radius
                    color: Device.syncing
                           ? Theme.fade(Theme.categoryColour("macro", true, false), 0.22)
                           : Theme.chassis
                    border { width: 1
                             color: Device.syncing
                                    ? Theme.categoryColour("macro", true, false)
                                    : Theme.wellEdge }

                    Text {
                        anchors.centerIn: parent
                        text: Device.syncing ? "READING…" : "RE-READ"
                        color: Device.syncing ? Theme.ink : Theme.inkDim
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                               letterSpacing: 1.6; weight: Font.DemiBold }
                    }

                    TapHandler { onTapped: root.resynced() }
                }

                // The only way out — an ✕ ("Close can be X"), 64 x 42, so the
                // small glyph is not a small target — and a labelled control
                // rather than a tap-outside, for the reason `Modal` itself
                // gives: what is behind is a live instrument. Everything under
                // this screen is `enabled: false` through `ViewState.modal`.
                Rectangle {
                    objectName: "detailClose"
                    anchors.verticalCenter: parent.verticalCenter
                    width: 64
                    height: 42
                    radius: Theme.radius
                    color: Theme.chassis
                    border { width: 1; color: Theme.wellEdge }

                    Text {
                        anchors.centerIn: parent
                        text: "✕"
                        color: Theme.ink
                        font { family: Theme.faceLabel; pixelSize: Theme.sizeValue
                               weight: Font.DemiBold }
                    }

                    TapHandler { onTapped: root.dismissed() }
                }
            }
        }

        // ── DIAGNOSTICS — Diagnostics.qml's own content, verbatim ──────────
        //
        // NO SIZING OF ITS OWN: `Diagnostics.qml` takes none, so it reads
        // whatever `width`/`height` this anchoring gives it — the SAME shape
        // it had inside `GlobalView`, just anchored below this screen's own
        // hero instead of a separate toolbar.
        Diagnostics {
            visible: ViewState.infoView === "diagnostics"
            anchors { top: hero.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom; topMargin: 8; bottomMargin: 6 }
        }

        // ── DEVICE — DeviceMenu.qml's own content, verbatim ─────────────────
        //
        // NO SIZING OF ITS OWN, exactly as `Diagnostics` above: `DeviceMenu.
        // qml` is a plain `Item` filling whatever this anchoring gives it —
        // the SAME anchoring `DeviceView.qml` gave it (that file's own
        // `content` item, margins 16, minus a close button this screen no
        // longer needs a second copy of — `hero`'s own ✕ closes every tab).
        // JOINED 2026-08-07 — see the file header.
        DeviceMenu {
            objectName: "deviceBand"
            visible: ViewState.infoView === "device" && !root.wifiOpen
            anchors { top: hero.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom; topMargin: 8; bottomMargin: 6 }
            saver: root.saver
            onReread: root.deviceReread()
            onScan: root.deviceScan()
            onSaverPicked: (piece) => root.deviceSaverPicked(piece)
            // `DeviceMenu`'s OWN "CLOSE" action, a second way out beside
            // `hero`'s ✕ — the identical redundancy `DeviceView.qml` always
            // had (its own `deviceClose` ✕ AND this same action, both
            // calling `dismissed()`), not a new one this move introduces.
            onDismissed: root.dismissed()
            onWifiRequested: root.wifiOpen = true
        }

        // ── WI-FI — a takeover of DEVICE's own area (WifiView.qml) ──────────
        //
        // Same anchoring as DEVICE, which it replaces while open. Leaving the
        // tab, or SYSTEM itself, closes it (`wifiOpen` below), as
        // `MatrixConfigBand`'s editor does.
        WifiView {
            visible: ViewState.infoView === "device" && root.wifiOpen
            anchors { top: hero.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom; topMargin: 8; bottomMargin: 6
                      leftMargin: 16; rightMargin: 16 }
            onClosed: root.wifiOpen = false
        }

        // ── PRESET — the six curated columns ────────────────────────────────
        // An Item with explicit x, not a Row: a Row takes its height from its
        // children, so a column that wanted to fill the band would be sizing itself
        // from something sized by it. Here the band is anchored and every column
        // anchors top and bottom to it, so they all end level whatever they hold.

        Item {
            id: band
            objectName: "detailBand"
            visible: ViewState.infoView === "patch"
            anchors { top: hero.bottom; left: parent.left; right: parent.right
                      bottom: parent.bottom; topMargin: 8; bottomMargin: 6 }

            // ── 1. Performance ───────────────────────────────────────────────
            Rectangle {
                x: root.columnX(0)
                width: root.columnWidth(0)
                anchors { top: parent.top; bottom: parent.bottom }
                color: Theme.chassis
                radius: Theme.radius
                clip: true

                Column {
                    id: performance
                    anchors { left: parent.left; right: parent.right; top: parent.top
                              margins: 9 }
                    spacing: 0

                    DetailBlock {
                        width: performance.width
                        caption: "PERFORMANCE"
                        // The macros have no page of their own to lead to: theirs
                        // is the PERSISTENT page, the row along the top of every
                        // screen, so it has no tab and `ViewState.page` can never
                        // hold it. FX is where they are played from, and it is the
                        // page this screen was most likely opened over.
                        goesTo: root.fxPage
                        onChosen: (page) => root.navigated(page)

                        Repeater {
                            model: Params.detailModel(Params.macroPage)
                            DetailRow {
                                id: macroRow
                                required property var model
                                required property int index
                                width: performance.width
                                height: root.ruledRowHeight
                                lead: root.roman[index]
                                label: model.label
                                value: String(model.value)
                                // The same family colour the knob wears on the
                                // macro row above the screen — a macro named
                                // `cutoff` is filter green in both places or the
                                // colour teaches nothing. On the NAME as well as
                                // the reading, because the name is what earned the
                                // colour: `cutoff` is why this row is green.
                                tint: Theme.categoryColour(model.category, false, false)
                                labelTint: macroRow.tint
                                fraction: root.levelOf(model)
                                marked: model.linked === true
                            }
                        }
                    }

                    Item { width: 1; height: root.sectionGap }

                    DetailBlock {
                        width: performance.width
                        caption: "MOD SLIDER"
                        // Which macro the slider drives IS pedal input 2's
                        // assignment — one matrix id for both — and that is set on
                        // the Assign page.
                        goesTo: root.pedalPage
                        onChosen: (page) => root.navigated(page)

                        // ONE ROW, DRAWN BY WHICHEVER OF THESE TWO APPLIES. The
                        // slider is permanently linked to pedal input 2 and is the
                        // one macro you can move without touching this panel, so
                        // which one it is worth saying in words as well as marking
                        // above. A model cannot be walked from QML, so the
                        // Repeater does the walking and shows the one it finds.
                        //
                        // The two cannot both appear: `linked` and
                        // `CurrentPreset.sliderMacro` are the same string out of
                        // the same `Deriver`, set in one call in `wiring.py`.
                        Repeater {
                            model: Params.detailModel(Params.macroPage)
                            DetailRow {
                                required property var model
                                visible: model.linked === true
                                width: performance.width
                                height: root.rowHeight
                                label: "drives"
                                value: model.label
                                // The macro's OWN family colour, not the row's: the
                                // reading here is a macro's name, and the same name
                                // is that colour six rows above.
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }

                        DetailRow {
                            visible: CurrentPreset.sliderMacro === ""
                            width: performance.width
                            height: root.rowHeight
                            label: "drives"
                            value: "nothing"
                            tint: Theme.categoryColour("macro", false, false)
                        }
                    }
                }
            }

            // ── 2 and 3. The tags ────────────────────────────────────────────
            Repeater {
                model: root.tagColumns

                Rectangle {
                    id: tagColumn
                    required property int index
                    readonly property var groups: root.tagColumns[index]
                    x: root.columnX(1 + index)
                    width: root.columnWidth(1 + index)
                    anchors { top: parent.top; bottom: parent.bottom }
                    color: Theme.chassis
                    radius: Theme.radius
                    clip: true

                    Column {
                        id: tagStack
                        anchors { left: parent.left; right: parent.right
                                  top: parent.top; margins: 9 }
                        spacing: 0

                        // The group names ARE the headings — Category, Character,
                        // Matrix — so there is no column heading above them to
                        // repeat what they already say.
                        Repeater {
                            model: tagColumn.groups

                            Column {
                                id: groupBlock
                                required property int index
                                readonly property var entry: tagColumn.groups[index]
                                width: tagStack.width
                                spacing: 0

                                Item {
                                    width: 1
                                    height: groupBlock.index === 0 ? 0 : root.sectionGap
                                }

                                DetailCaption {
                                    width: groupBlock.width
                                    text: groupBlock.entry.group.toUpperCase()
                                    // The presets page's colour where the names
                                    // below lead there, because that is where they
                                    // lead — no chevron, since the heading is not
                                    // itself the target and the tags are. Matrix
                                    // and Setting keep the plain caption grey:
                                    // nothing in those groups goes anywhere.
                                    tint: groupBlock.entry.filterable
                                          ? Theme.pageColour("presets") : Theme.inkFaint
                                }

                                // A Grid with a computed column count, never a
                                // Flow: a Flow wraps on MEASURED text width, so the
                                // same tags take one more row under the Pi's fonts
                                // than under the Mac's and fall off the bottom.
                                // How many fit is decided in Python from the
                                // group's own longest name.
                                Grid {
                                    columns: groupBlock.entry.columns
                                    columnSpacing: 6
                                    rowSpacing: 0

                                    Repeater {
                                        model: groupBlock.entry.tags

                                        Item {
                                            objectName: "detailTag"
                                            required property int index
                                            readonly property var tag:
                                                groupBlock.entry.tags[index]
                                            width: (groupBlock.width
                                                    - 6 * (groupBlock.entry.columns - 1))
                                                   / groupBlock.entry.columns
                                            height: root.chipHeight

                                            // Tapping a tag browses the library for
                                            // everything else carrying it, which
                                            // is the question a tag on this tab
                                            // raises and could not answer. Only
                                            // the groups the browser can filter
                                            // by: see the file header.
                                            TapHandler {
                                                enabled: groupBlock.entry.filterable
                                                onTapped: root.browsed(tag.code)
                                            }

                                            Rectangle {
                                                // 2px between lines, not 3: the
                                                // gap only has to separate, and
                                                // the pixel goes to the name.
                                                anchors { fill: parent; bottomMargin: 2 }
                                                radius: 2
                                                // THE FILL IS THE AFFORDANCE. Each
                                                // code owns a colour, so the same
                                                // tag is the same colour here and
                                                // in the browser, a shade stronger
                                                // than the browser's 0.26 because
                                                // these sit on the chassis rather
                                                // than in a well — but only where
                                                // the tag is a target. A Matrix or
                                                // Setting code is a fact about how
                                                // the patch is built and goes
                                                // nowhere, so it is set as plain
                                                // words. That leaves one rule to
                                                // learn on the tab: a name on a
                                                // block is a name you can press.
                                                color: groupBlock.entry.filterable
                                                       ? Theme.fade(Theme.tagColour(tag.code), 0.32)
                                                       : "transparent"

                                                Text {
                                                    anchors { left: parent.left
                                                              right: parent.right
                                                              leftMargin: 6
                                                              rightMargin: 5
                                                              verticalCenter: parent.verticalCenter }
                                                    text: tag.name
                                                    elide: Text.ElideRight
                                                    // The tag's OWN colour, at
                                                    // full strength, exactly as
                                                    // the preset panel and the
                                                    // browser set it. Drained
                                                    // codes go grey by the same
                                                    // rule, which is what makes
                                                    // construction look different
                                                    // from sound.
                                                    color: Theme.tagColour(tag.code)
                                                    font { family: Theme.faceLabel
                                                           pixelSize: Theme.sizeLabel + 1 }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ── 4. Global FX ─────────────────────────────────────────────────
            Rectangle {
                x: root.columnX(3)
                width: root.columnWidth(3)
                anchors { top: parent.top; bottom: parent.bottom }
                color: Theme.chassis
                radius: Theme.radius
                clip: true

                Column {
                    id: fx
                    anchors { left: parent.left; right: parent.right; top: parent.top
                              margins: 9 }
                    spacing: 0

                    DetailBlock {
                        width: fx.width
                        caption: "GLOBAL FX"
                        goesTo: root.fxPage
                        onChosen: (page) => root.navigated(page)

                        // THE HEADING IS THE PAGE'S ONE SEGMENTED CONTROL, drawn by
                        // a Repeater that shows only what the row Repeater below
                        // hides. There is exactly one on this page — which reverb
                        // or delay is loaded — and it names the block beneath it,
                        // so it is lifted out of the rows rather than set as one.
                        Repeater {
                            model: Params.detailModel(root.fxPage)
                            Text {
                                required property var model
                                visible: model.widget === "segmented"
                                width: fx.width
                                height: 22
                                verticalAlignment: Text.AlignVCenter
                                text: root.readingFor(model)
                                elide: Text.ElideRight
                                // The algorithm's own colour, the same one the FX
                                // page washes itself with, so the two agree about
                                // what is loaded before you have read the word.
                                // Note it is a different colour from the caption
                                // above it on purpose: the caption is the PAGE's
                                // identity, which does not change, and this is the
                                // ALGORITHM's, which does.
                                color: Params.algorithmTint
                                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                                       weight: Font.DemiBold }
                            }
                        }

                        Repeater {
                            model: Params.detailModel(root.fxPage)
                            DetailRow {
                                required property var model
                                visible: model.widget !== "segmented"
                                width: fx.width
                                height: root.ruledRowHeight
                                label: model.label
                                value: root.readingFor(model)
                                // The dial names belong to the algorithm — CC 20 is
                                // "diffuse" for a reverb and "depth" for a mod
                                // delay — so they wear its tint, exactly as the FX
                                // page's own knob labels do. The READING keeps its
                                // category colour, which is what the knob's wedge
                                // shows, so the row says both things the knob does.
                                labelTint: Params.algorithmTint
                                // A dial this algorithm does not have. The FX page
                                // leaves its slot empty; in a list there is no slot
                                // to leave, so it is named and struck through with
                                // a dash. This is the whole reason PRESET reads
                                // its own model — the row's has already dropped it.
                                dim: model.unused === true
                                fraction: root.levelOf(model)
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }
                    }
                }
            }

            // ── 5. Master ────────────────────────────────────────────────────
            Rectangle {
                x: root.columnX(4)
                width: root.columnWidth(4)
                anchors { top: parent.top; bottom: parent.bottom }
                color: Theme.chassis
                radius: Theme.radius
                clip: true

                Column {
                    id: master
                    anchors { left: parent.left; right: parent.right; top: parent.top
                              margins: 9 }
                    spacing: 0

                    DetailBlock {
                        width: master.width
                        caption: "MASTER"
                        goesTo: root.masterPage
                        onChosen: (page) => root.navigated(page)

                        // Compressor or drive. It is the reason two of the rows
                        // below are called what they are called, so it heads them.
                        Repeater {
                            model: Params.detailModel(root.masterPage)
                            Text {
                                required property var model
                                visible: model.widget === "segmented"
                                width: master.width
                                height: 22
                                verticalAlignment: Text.AlignVCenter
                                text: root.readingFor(model)
                                elide: Text.ElideRight
                                color: Theme.categoryColour("dynamics", false, false)
                                font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel
                                       weight: Font.DemiBold }
                            }
                        }

                        Repeater {
                            model: Params.detailModel(root.masterPage)
                            DetailRow {
                                required property var model
                                visible: model.widget !== "segmented"
                                width: master.width
                                height: root.ruledRowHeight
                                label: model.label
                                value: root.readingFor(model)
                                dim: model.unused === true
                                // Same policy as the FX column: gains, mixes and
                                // the compression law are all 0-127 travels;
                                // "Master tanh not used" in drive mode is not.
                                fraction: root.levelOf(model)
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }
                    }
                }
            }

            // ── 6. The rest of the instrument ────────────────────────────────
            Rectangle {
                x: root.columnX(5)
                width: root.columnWidth(5)
                anchors { top: parent.top; bottom: parent.bottom }
                color: Theme.chassis
                radius: Theme.radius
                clip: true

                Column {
                    id: rest
                    anchors { left: parent.left; right: parent.right; top: parent.top
                              margins: 9 }
                    spacing: 0

                    DetailBlock {
                        width: rest.width
                        caption: "EQ"
                        goesTo: root.eqPage
                        onChosen: (page) => root.navigated(page)

                        Repeater {
                            model: Params.detailModel(root.eqPage)
                            DetailRow {
                                required property var model
                                width: rest.width
                                height: root.ruledRowHeight
                                label: model.label
                                value: root.readingFor(model)
                                dim: model.unused === true
                                // The rule shows the KNOB'S travel even when the
                                // reading is in kHz — same as the knob itself,
                                // whose arc sweeps the raw position while the hub
                                // shows the mapped quantity.
                                fraction: root.levelOf(model)
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }
                    }

                    Item { width: 1; height: root.sectionGap }

                    DetailBlock {
                        width: rest.width
                        caption: "BEND & PEDALS"
                        // Two rows read as one thing — what the body and the feet
                        // do — however the tab strip divides them. Assign owns
                        // two of the three and is the one you would go there to
                        // change; the bend range is one knob among eight on
                        // Playing since the Voice merge, which is why its
                        // Repeater below reads a CURATED model
                        // (`Params.bendSummaryModel()`) rather than a whole page's
                        // — Assign genuinely IS the smaller half now, and a
                        // heading that led there was always the worse guess.
                        goesTo: root.pedalPage
                        onChosen: (page) => root.navigated(page)

                        // Deliberately NO level rules in this block. The pedal rows
                        // read as names (Sustain, Macro 1), and the bend range is a
                        // count of semitones — none of them is a proportion of a
                        // travel, and a bar under "96" here would claim it is
                        // nearly wound up rather than that it spans 96 semitones.
                        //
                        // TWO Repeaters where a v1 concatenates two arrays. Same
                        // picture: a Column does not care how many Repeaters
                        // filled it, and the pages stay addressable one at a time.
                        Repeater {
                            model: Params.bendSummaryModel()
                            DetailRow {
                                required property var model
                                width: rest.width
                                height: root.rowHeight
                                label: model.label
                                value: root.readingFor(model)
                                dim: model.unused === true
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }

                        Repeater {
                            model: Params.detailModel(root.pedalPage)
                            DetailRow {
                                required property var model
                                width: rest.width
                                height: root.rowHeight
                                label: model.label
                                value: root.readingFor(model)
                                dim: model.unused === true
                                tint: Theme.categoryColour(model.category, false, false)
                            }
                        }
                    }

                    Item { width: 1; height: root.sectionGap }

                    // Matrix ids the parameter map has no control for, so this is
                    // the only place they appear at all — and the only section on
                    // the tab with nowhere to lead, which is why it carries no
                    // mark and does not answer a tap.
                    DetailBlock {
                        width: rest.width
                        caption: "DEVICE"

                        Repeater {
                            model: CurrentPreset.patch.facts !== undefined
                                   ? CurrentPreset.patch.facts : []
                            DetailRow {
                                required property int index
                                readonly property var fact:
                                    CurrentPreset.patch.facts[index]
                                width: rest.width
                                height: root.rowHeight
                                label: fact.label
                                value: fact.value
                                tint: Theme.categoryColour("routing", false, false)
                            }
                        }
                    }
                }
            }
        }

        // ── CONFIG and FORMULAS ARE NOT HERE ─────────────────────────────
        // Both left 2026-08-06 for `MatrixEditor.qml`'s own corner toggle,
        // alongside the grid and its (gated) MODULES prototype — see the
        // file header and `Matrix.infoMode`. `MatrixConfigBand.qml` and
        // `FormulasView.qml` (unchanged, only re-parented) are what draw
        // them now.
    }
}
