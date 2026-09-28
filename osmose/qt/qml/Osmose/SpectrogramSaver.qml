// SpectrogramSaver.qml — the MIDI ring's raw bytes, scrolling, coloured by
// STATUS vs DATA — the eighth screensaver piece.
//
// Design: docs/superpowers/specs/archive/2026-08-09-spectrogram-screensaver-design.md.
//
// ─── WHAT THIS DRAWS, IN ONE SENTENCE ────────────────────────────────────────
//
// Every raw MESSAGE crossing either MIDI port in either direction — a
// channel message, a system common message, a whole sysex, undecoded,
// INCLUDING clock/realtime — becomes a STACK OF THREE small squares (its
// own status byte and up to two data bytes). A DATA byte (bit 7 clear) is
// grayscale, brightness linear in its value; a STATUS byte (bit 7 set) is
// one of eight fixed hues by MESSAGE TYPE — see `midiColour()` below for
// the full reasoning, including why this replaced the original Adafruit
// `Wheel(byte)` rainbow. No byte is ever filtered out at any point in this
// pipe (`ring.py` records everything the transport carries; `Spectrogram.
// py` takes it raw, message boundary kept, no channel/kind distinction) —
// a clock tick (`0xF8`) draws exactly like any other status byte, the SAME
// guarantee `tests/test_spectrogram_model.py` pins with a synthetic clock
// byte.
//
// LAID OUT IN 3s, 2026-08-09 — the owner's own words: "lay it out in 3s
// since that's the most common midi command size... pad 2 and 1 char
// messages." Three bytes (a status byte plus two data bytes — Note On/Off,
// CC, Pitch Bend) is the single most common MIDI message shape, so the grid
// is aligned to MESSAGES rather than to an undifferentiated byte stream:
// `messageRows` (3) is one message's own height, `columnMessages` (3) is
// how many whole messages stack into one column, and `rows` (9) is simply
// their product. A 2-byte message (Program Change, Channel Pressure) is
// PADDED with one trailing `-1` — the SAME "nothing here yet" sentinel a
// quiet slice already draws, so a short message reads as itself plus a
// quiet remainder rather than as invented data. A 1-byte message (every
// System Realtime status, `0xF8` included) is padded with two. A message
// LONGER than 3 bytes (a framed sysex is the only one this wire ever
// carries) is TRUNCATED to its first 3 bytes for display — a considered
// simplification for a decorative piece, not a claim that the rest never
// arrived; the full message is still exactly what `Spectrogram.takeMessages
// ()` returned before this piece cropped it.
//
// New columns enter at the RIGHT and the band scrolls LEFT, like a
// spectrogram's waterfall. `-1` is not a byte value the wire can produce —
// it means "nothing here" (either no message has arrived yet, or this row
// is a short message's own padding) and draws a fixed muted tone instead of
// a colour, so both silence and a short message's own trailing pad read as
// quiet rather than as invented activity.
//
// FULL SCREEN, 2026-08-09 — the band fills the whole 1280x400 panel
// (`bandWidth`/`bandHeight` below): `columns` (64) is unchanged, and the
// per-cell PITCH covers the full panel in both dimensions independently.
// See the geometry block below for the exact arithmetic.
//
// ─── NO `Canvas`, PER THE FILE-WIDE RULE ABOVE, SO THIS IS A CONVEYOR BELT ───
//
// `(COLUMNS + 1) * ROWS` `Rectangle`s exist for the LIFE of this piece — the
// `Repeater`'s own model is the plain integer `(COLUMNS + 1) * ROWS` and
// never changes, so no delegate is ever created or destroyed once
// `Component.onCompleted` runs. Position is fixed (chladni's own flat
// `col`/`row`-from-`index` trick); only `columns` — one `property var`, an
// array of `COLUMNS + 1` row-arrays — is ever reassigned, which re-evaluates
// every `color` binding but creates nothing. An extra, always-hidden column
// sits just past the clipped band's right edge for the belt to slide in.
//
// A `NumberAnimation` (`strip.x`, looped, `0` to `-columnPitch`) drives the
// visual slide and a separate `Timer` at the same interval drives the data
// shift — TWO CLOCKS, NEVER ONE `SequentialAnimation`/`ScriptAction` PAIR;
// see that split's own comment further down for why (a real, once-shipped
// teardown bug).
import QtQuick 2.15
import Osmose 1.0

Item {
    id: spec
    objectName: "saverSpectrogram"
    anchors.fill: parent

    // Bound by the piece's host (Screensaver.qml) to whether the saver is on
    // screen. Nothing in here runs unless it is true — the file-wide rule.
    property bool active: false

    // ── The geometry — see the design doc §2 for the ORIGINAL byte-stream
    // band, and its two 2026-08-09 amendments below (FULL SCREEN, then
    // MESSAGE-ALIGNED) ────────────────────────────────────────────────────
    //
    // MESSAGE-ALIGNED, 2026-08-09 — see the file header for the owner's own
    // words. `rows` (9) is `messageRows` (one message's own height) times
    // `columnMessages` (whole messages per column), not a hand-picked
    // number. `columns` (64) is unchanged, still the history-window count
    // the original design chose.
    readonly property int messageRows: 3
    readonly property int columnMessages: 3
    readonly property int rows: messageRows * columnMessages
    readonly property int columns: 64
    // FULL WIDTH AND HEIGHT, 2026-08-09 — the owner's own words: "make the
    // midi-matrix be the full width and height of the screen - if that
    // means bigger cells do it." `columnPitch`/`rowPitch` are solved
    // independently — WIDTH and HEIGHT — so `bandWidth`/`bandHeight` land
    // on the panel's own 1280x400. `columnPitch` divides evenly (1280 / 64
    // = 20); `rowPitch` does NOT (400 / 9 is not a whole number) — real
    // arithmetic throughout rather than a floor, so `bandHeight` still
    // lands on exactly 400 rather than leaving an unfilled sliver at the
    // bottom the way flooring would. "If that needs 8px do it" is honoured
    // on the GAP, not the cell: `squareGap` (2px) is unchanged, so the
    // LED-matrix character (a visible gap between cells) survives every
    // resize; only the cell itself grows.
    readonly property int squareGap: 2
    readonly property int columnPitch: 1280 / columns
    readonly property real rowPitch: 400 / rows
    readonly property int squareWidth: columnPitch - squareGap
    readonly property real squareHeight: rowPitch - squareGap
    readonly property int columnIntervalMs: 130

    readonly property int bandWidth: columns * columnPitch
    readonly property real bandHeight: rows * rowPitch

    // `COLUMNS + 1` row-arrays of `ROWS` ints each — a real byte 0..255, or
    // -1 for "nothing had arrived here yet OR this row is a short
    // message's own padding". Reassigned WHOLESALE on every recycle (never
    // mutated in place, which QML could not see) — the arpeggio's own
    // `trail` idiom.
    property var columnData: buildInitial()

    function emptyColumn() {
        var c = []
        for (var i = 0; i < spec.rows; i++)
            c.push(-1)
        return c
    }

    function buildInitial() {
        var out = []
        for (var i = 0; i <= spec.columns; i++)
            out.push(spec.emptyColumn())
        return out
    }

    // ── STATUS vs DATA, by MIDI's own bit-7 split — REPLACES the Adafruit
    // rainbow wheel, later the same day: "create a different palette for
    // the midi bytes that's more representative... maybe have the 0's be
    // black. the color wheel doesn't really convey it well." The wheel's
    // failure was structural, not cosmetic — a byte's numeric POSITION on
    // a hue circle says nothing about what kind of byte it is, and this
    // codebase's own dataviz discipline already states the rule the wheel
    // broke: "sequential = ONE hue, light -> dark; never a rainbow for
    // magnitude" (see the aurora's own OKLCH-categorical /
    // hue-walk-for-continuity split in `Theme.qml`/`Screensaver.qml`,
    // which this follows in SPIRIT using plain HSL for simplicity — a
    // decorative screensaver does not need to duplicate `gen_hues.py`'s
    // OKLab matrices to earn the same discipline).
    //
    // A MIDI byte's own top bit already tells you which of two THINGS it
    // is, with no decoding needed (still a pure function of ONE byte, the
    // same contract `wheel()` had):
    //
    //   - DATA (bit 7 clear, 0..127) is a MAGNITUDE — velocity, a CC
    //     value, a pitch-bend half. Drawn GRAYSCALE, brightness LINEAR in
    //     value, because representativeness (not aesthetics) is the
    //     stated goal: value 0 is black by construction (0/127 lightness
    //     needs no special case), value 127 is bright — one hue (none),
    //     varying only lightness, which is exactly the sequential-ramp
    //     shape and cannot hit the aurora's own documented "RGB blend
    //     between two saturated hues passes through a desaturated middle"
    //     trap, since there is no second hue to blend toward.
    //   - STATUS (bit 7 set, 128..255) is an IDENTITY — which of eight
    //     message types (the upper nibble: Note Off, Note On, Poly
    //     Pressure, CC, Program Change, Channel Pressure, Pitch Bend,
    //     System Common/Realtime — clock included). Drawn as one of eight
    //     FIXED, evenly-spaced hues at flat saturation/lightness — hue
    //     carries identity, exactly `Theme.categoryColour`'s own
    //     "hue = identity, other channels = state" principle, just in
    //     HSL rather than OKLCH (accepted trade-off: the eight hues will
    //     not be perfectly EQUAL-brightness the way an OKLCH set would be
    //     — HSL's own well-known "yellow at 50% towers over blue at the
    //     same number", `Theme.qml`'s own header trap — but that concern
    //     is about comparing brightness ACROSS hues, and this palette's
    //     job is IDENTITY, not fairness of apparent salience between
    //     types; not worth porting `gen_hues.py`'s OKLab conversion into
    //     one screensaver file for that).
    readonly property var statusHues: [0, 45, 90, 135, 180, 225, 270, 315]

    function dataColour(byte) {
        // Pure grayscale, no hue at all — 0 is black because 0/127 IS 0,
        // not a branch. Linear, deliberately not a gamma curve like the
        // aurora's `heat`: the aurora was tuning a FEELING, this is
        // stating a NUMBER, and proportionality is the whole point.
        var lightness = byte / 127
        return Qt.hsla(0, 0, lightness, 1.0)
    }

    function statusColour(byte) {
        var nibble = (byte >> 4) & 0x7   // 0x8..0xF -> 0..7
        return Qt.hsla(spec.statusHues[nibble] / 360, 0.72, 0.52, 1.0)
    }

    function midiColour(byte) {
        return byte < 128 ? spec.dataColour(byte) : spec.statusColour(byte)
    }

    // Visibly not background (the grid structure reads even when quiet, the
    // way an LED matrix's OFF pixels are still faintly visible against
    // their backing) and distinct from a real near-zero DATA byte too — a
    // genuine value of 1 or 2 is a very dark grey, not the muted BLUE-grey
    // this is, so "quiet" and "a small real number" still read apart.
    readonly property color quietSquare: Theme.blend(Theme.chassis, Theme.well, 0.6)

    function colourFor(value) {
        return value < 0 ? spec.quietSquare : spec.midiColour(value)
    }

    // ── The recycle: pull one column's worth of MESSAGES, pad/truncate
    // each to `messageRows`, shift ─────────────────────────────────────
    // NO `strip.x` RESET HERE, AND DELIBERATELY: see the Timer/NumberAnimation
    // split below for why the visual reset lives entirely in the animation's
    // own `loops: Infinite`, never in a script tied to this function.
    function recycle() {
        var msgs = Spectrogram.takeMessages(spec.columnMessages)
        msgs = msgs.toVariant ? msgs.toVariant() : msgs
        var col = []
        for (var m = 0; m < spec.columnMessages; m++) {
            var bytes = m < msgs.length ? msgs[m] : []
            bytes = bytes.toVariant ? bytes.toVariant() : bytes
            // PAD a short message (2/1 bytes) with `-1`; TRUNCATE a long
            // one (only a sysex is ever longer than 3 bytes on this wire)
            // to its first `messageRows` — see the file header's own
            // paragraph on why this piece, not the model, makes that call.
            for (var b = 0; b < spec.messageRows; b++)
                col.push(b < bytes.length ? bytes[b] : -1)
        }
        var next = spec.columnData.slice(1)
        next.push(col)
        spec.columnData = next
    }

    // ONLY WHILE THIS PIECE IS ON SCREEN. The screensaver's `Loader`
    // destroys the previous piece's item and creates this one on every fade
    // and every sleep/wake, so the piece's own lifetime already means
    // exactly "on screen right now" — see `Spectrogram`'s own header.
    Component.onCompleted: {
        spec.columnData = spec.buildInitial()
        Spectrogram.watching = true
    }
    Component.onDestruction: Spectrogram.watching = false

    Item {
        id: band
        anchors.centerIn: parent
        width: spec.bandWidth
        height: spec.bandHeight
        clip: true

        Item {
            id: strip
            width: spec.bandWidth + spec.columnPitch
            height: spec.bandHeight
            x: 0

            // ONE FLAT `Repeater`, chladni's own `col`/`row`-from-`index`
            // pattern — never a nested `Repeater`, whose delegate is a
            // SEPARATE implicit `Component` and cannot see an outer
            // delegate's `id` (the object-scope-lookup trap). The model
            // count is a plain integer and never changes across the
            // piece's life, so nothing here is ever created or destroyed.
            Repeater {
                model: (spec.columns + 1) * spec.rows
                Rectangle {
                    required property int index
                    readonly property int col: Math.floor(index / spec.rows)
                    readonly property int row: index % spec.rows
                    width: spec.squareWidth
                    height: spec.squareHeight
                    x: col * spec.columnPitch
                    y: row * spec.rowPitch
                    color: spec.colourFor(spec.columnData[col][row])
                }
            }
        }

        // THE VISUAL SLIDE AND THE DATA SHIFT ARE TWO SEPARATE CLOCKS ON
        // PURPOSE, both at `columnIntervalMs`, neither one a `ScriptAction`.
        //
        // A `SequentialAnimation` whose middle step is a `ScriptAction`
        // calling back into THIS ITEM'S OWN `recycle()` was tried first and
        // is wrong: when the screensaver's `Loader` swaps pieces mid-flight
        // (every other piece switch, on this exact machinery — the fade,
        // an index change, a sleep/wake), the running animation and its
        // pending script are torn down WITH the item, and a script step
        // that lands in that same instant evaluates against a half-
        // destroyed context — `QQmlExpression: Attempted to evaluate an
        // expression in an invalid context`, reproducible by running the
        // whole screensaver suite (which switches pieces back-to-back) and
        // invisible running this piece alone. `NumberAnimation`'s own
        // `loops: Infinite` resets `x` back to `from` ENTIRELY inside Qt's
        // animation engine, with no JS evaluated at all, which is why it is
        // safe where a self-referencing script is not; the `Timer` below
        // is the same `onTriggered`-does-JS shape chladni's own mode-drift
        // Timer and the arpeggio's own step Timer already use safely under
        // this identical Loader-driven teardown.
        NumberAnimation {
            target: strip; property: "x"
            from: 0; to: -spec.columnPitch
            duration: spec.columnIntervalMs
            loops: Animation.Infinite
            running: spec.active
            easing.type: Easing.Linear
        }

        Timer {
            interval: spec.columnIntervalMs
            repeat: true
            running: spec.active
            onTriggered: spec.recycle()
        }
    }
}
