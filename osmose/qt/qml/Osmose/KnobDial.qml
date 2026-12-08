// KnobDial.qml — the rotary form, for the parameters the YAML calls `knob`.
//
// A torus with a dark centre, a single tapered wedge cut into its face pointing
// at the value, and an arc filled from the bottom of the range up to it. No
// tick ring and no shadow. The two marks say different things and neither
// replaces the other: the WEDGE is the precise reading, one unambiguous mark
// that beats a scale you have to interpret, and the ARC is the magnitude — how
// much of the range is in use, which is the thing a fader gives you for free as
// light rising in a slot and a lone pointer cannot. Half the knobs on this
// surface sit near their default, and a row of them all pointing at roughly
// twelve o'clock reads as a row of identical controls until you look hard.
//
// IT LOOKS ROTARY AND DRAGS VERTICALLY, which is the whole trick. ValueWell
// argues against knobs because "circular gestures on glass are imprecise" and
// that is entirely true — so the gesture is not circular. It is the same
// relative vertical drag every fader on this surface uses, so a finger travels
// the full range in one confident stroke rather than orbiting a centre it
// cannot feel. The rotary is the READOUT; the fader is the CONTROL.
//
// Drawn with QtQuick.Shapes, not Canvas. Canvas is the software path and this
// is the busiest page on the panel — the FX row is seven of these.
//
// Colour follows the surface: HUE says what the control means, CHROMA says its
// state. The wedge and the arc carry both, the body stays out of the way — and
// the arc is deliberately the fainter of the two, since it is the rough reading
// and the wedge is the exact one.
//
// Two further marks say nothing about the VALUE and are drawn on the circle for
// that reason — everything this component reports, it reports there. A GLOW at
// the rim marks the one macro the mod slider drives, and a second hairline just
// outside the hub is machining. Both are described where they are drawn.

import QtQuick
import QtQuick.Shapes
import Osmose

Control {
    id: root

    // Everything this form is TOLD is on `Control`, so `ControlSlot` sets the
    // same properties whichever of the three it has loaded. See Control.qml.

    // A three-quarter sweep, the convention every hardware knob follows: the
    // gap at the bottom is what makes "hard left" and "hard right" instantly
    // distinguishable from each other rather than meeting in a full circle.
    readonly property real sweep: 270
    readonly property real angle: -sweep / 2 + fraction * sweep

    // Where the fill starts, in the same twelve-o'clock frame as `angle`. A
    // bipolar parameter grows out of the MIDDLE rather than up from the floor:
    // EQ tilt is flat at 64, and an arc swept from the minimum would say it was
    // half-way to something when it is in fact doing nothing. Same semantics as
    // ValueWell's `origin`, which is why both take the one `centred` flag.
    readonly property real originAngle: centred ? 0 : -sweep / 2

    // Theme owns the interpolation, because the patch detail renders the same
    // values as text and a second copy of it would drift. These stay as
    // functions of their own so every binding below is unchanged.
    function readout() { return Theme.readout(value, lo, hi, display) }
    function readoutUnit() { return Theme.readoutUnit(value, lo, hi, display) }

    opacity: unused ? 0.35 : 1.0
    Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

    implicitWidth: Theme.slotWidth
    implicitHeight: 190

    Rectangle {
        id: slot
        objectName: "knobTile"         // so a test can hold the alpha
        anchors.fill: parent
        // GLASS, not the opaque wash: the tile passes 45% of the voice
        // underlay's glow while compositing to the identical resting pixel
        // over the bare chassis — see Theme.glass. The READING is unharmed
        // by construction: the hub it sits in is opaque chassis.
        color: Theme.glass(root.wash)
        radius: Theme.radius
        Behavior on color { ColorAnimation { duration: Theme.easeExternal } }
    }

    // The falloff of the mod-slider glow, outermost ring last. Hand-tuned
    // against a render rather than computed: a linear ramp looked like three
    // rings and a steep one like a hairline, and this is what reads as one
    // soft edge at arm's length. It lives on the root because the delegate
    // below can only see the enclosing component root, not up the parent
    // chain.
    readonly property var glowFalloff: [0.62, 0.34, 0.15]

    Text {
        id: name
        anchors { top: parent.top; left: parent.left; right: parent.right
                  topMargin: 12; leftMargin: 8; rightMargin: 8 }
        text: root.label
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        color: root.held ? root.tint : root.labelTint
        font { family: Theme.faceLabel; pixelSize: Theme.sizeLabel; letterSpacing: 1.2 }
        Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
        // A MACRO'S LABEL IS BORROWED FROM THE PRESET, which is what makes it
        // hideable where the rest of "what a control IS" is not. A knob's
        // identity is its position — the first macro is the first macro — and
        // the word over it is whatever this preset called it. So on a recall
        // the surface cannot answer for, the word goes and the knob stays.
        //
        // This is the ONLY renderer of `Stale.labels`, and the macro bay is the
        // only row it is ever bound on: the detail row's captions come from the
        // parameter map and are never a preset's to change.
        opacity: root.staleLabel ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
    }

    // ── The knob ─────────────────────────────────────────────────────────
    Item {
        id: cap
        objectName: "knobValue"         // so a test can find what is hidden
        // EVERYTHING THAT ASSERTS A VALUE IS IN HERE — the arc, the pointer,
        // the hub and its reading — and the well and the label are not. That
        // split is the whole design of hiding a stale control: what it IS
        // stays, what it HOLDS goes, so a row of them can still be told apart.
        opacity: root.staleValues ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }
        anchors { horizontalCenter: parent.horizontalCenter
                  top: name.bottom; topMargin: 10 }
        width: Math.min(root.width - 18, root.height - name.height - 34)
        height: width

        readonly property real outer: width / 2
        readonly property real inner: outer * 0.60      // the dark centre

        // ── The mod-slider mark ──────────────────────────────────────────
        // The one macro the mod slider drives, glowing at the KNOB rather
        // than bordered at the cell. A border around the cell was marking
        // the slot, and the slot is not what your eye goes to — every other
        // thing this component says about itself is said on the circle.
        //
        // Drawn as three concentric 1px rings rather than as a blur, and
        // that is a portability decision as much as a performance one.
        // `RadialGradient` is `QtGraphicalEffects` on Qt 5 and
        // `Qt5Compat.GraphicalEffects` on Qt 6 — two URIs, so it cannot be
        // written once for both — and a Rectangle's own RadialGradient
        // gradient type is Qt 6 only. A `Shape` would render it, but every
        // Shape on this component carries `layer.enabled` for antialiasing,
        // which is an offscreen buffer each, and the FX row is seven knobs.
        // A rounded Rectangle border is antialiased by the scene graph
        // itself, batches into the same node as everything else, and looks
        // identical on both versions.
        //
        // The HELD colour whatever the knob is doing: `tint` is muted at
        // rest, so the mark used to be invisible until you touched the very
        // control it was trying to point out — the one moment you no longer
        // need telling.
        Repeater {
            // The falloff array itself as the model, not its length: an array
            // model with `required property int index` is the form already
            // proven on the Pi's PySide2 (PatchDetail, Keyboard), and this is
            // not the place to find out whether an integer model behaves the
            // same there.
            model: root.linked ? root.glowFalloff : []

            Rectangle {
                required property int index
                objectName: "linkGlow"          // so a test can find it
                anchors.centerIn: parent
                // Ring n covers radius outer+n to outer+n+1, so the three of
                // them together are a contiguous 3px band starting exactly
                // at the rim rather than floating clear of it.
                width: cap.width + (index + 1) * 2
                height: width
                radius: width / 2
                color: "transparent"
                // The falloff goes on `opacity` rather than into the border
                // colour's alpha. Either works now that Theme.fade() coerces
                // its argument, but an item's own opacity is applied by the
                // scene graph, so the three rings stay one batch and the
                // colour binding stays a plain table lookup.
                opacity: root.glowFalloff[index]
                border {
                    width: 1
                    color: Theme.categoryColour(root.category, true,
                                                root.provisional)
                }
            }
        }

        // The body. A vertical gradient is all Qt 5 offers on a Rectangle, and
        // it happens to be exactly right: a knob cap is lit from above, so the
        // top edge catches the light and the underside falls into shadow.
        Rectangle {
            anchors.fill: parent
            radius: width / 2
            gradient: Gradient {
                GradientStop { position: 0.0
                               color: root.held ? Theme.fade(Theme.ink, 0.46)
                                                : Theme.fade(Theme.ink, 0.34) }
                GradientStop { position: 0.48; color: Theme.fade(Theme.ink, 0.19) }
                GradientStop { position: 1.0;  color: Theme.fade(Theme.ink, 0.07) }
            }
        }

        // ── The magnitude arc ────────────────────────────────────────────
        // A ring segment just inside the rim, swept from the bottom of the
        // range (or from the middle, for a bipolar one) up to the value.
        //
        // MIND THE ZERO. QtQuick's PathAngleArc measures degrees from THREE
        // o'clock and counts clockwise; the knob measures from TWELVE, which
        // is where its wedge is drawn before the enclosing Item turns it. The
        // two frames differ by exactly 90 degrees, and getting that wrong does
        // not fail — it draws a perfectly plausible arc a quarter turn away
        // from the wedge it is supposed to sit under.
        Shape {
            id: arc
            anchors.fill: parent
            // Layered and multisampled, exactly like the wedge. Shape's
            // geometry renderer does no antialiasing of its own, and a curve
            // is where that shows worst — `antialiasing: true` alone is not
            // enough. Note render_ui.py cannot show you this either way: the
            // offscreen backend rasterises with QPainter, which always
            // antialiases, so a screenshot of a jagged arc looks smooth.
            antialiasing: true
            layer.enabled: true
            layer.samples: 4

            // Inside the rim hairline, and thin: the wedge is what you read a
            // value off, so the arc has to stay quieter than it. The wedge
            // runs right across the ring to the rim, which ties the two
            // marks together instead of leaving the pointer floating free.
            readonly property real ringWidth: cap.outer * 0.10
            readonly property real ringRadius: cap.outer - ringWidth / 2 - 1.5
            readonly property real span: Math.abs(root.angle - root.originAngle) < 0.5
                                        ? 0 : root.angle - root.originAngle

            // The unfilled remainder, so the fill reads as a FRACTION rather
            // than as a stub of unknown length. Barely there — it is a scale,
            // not a mark.
            ShapePath {
                strokeColor: Theme.fade(Theme.ink, 0.09)
                strokeWidth: arc.ringWidth
                fillColor: "transparent"
                capStyle: ShapePath.FlatCap

                PathAngleArc {
                    centerX: cap.width / 2
                    centerY: cap.height / 2
                    radiusX: arc.ringRadius
                    radiusY: arc.ringRadius
                    startAngle: -root.sweep / 2 - 90
                    sweepAngle: root.sweep
                    moveToStart: true
                }
            }

            // The fill, as a filled RING SECTOR rather than a stroked arc:
            // only a fill can take a gradient, and the brightness has to rise
            // along the sweep. It ends at 0.8 — a fifth below the indicator's
            // solid tint — so the mark still reads as the precise value and
            // the arc as how much of it there is.
            ShapePath {
                // STATED, NOT RELIED ON. A filled path closes back to
                // startX/startY, which default to the item's top-left corner —
                // so the sector was closing across the face and drawing a line
                // from the pointer back to zero. Exactly the trap the pointer
                // below already carries a note about.
                readonly property real originRad: (root.originAngle - 90) * Math.PI / 180
                startX: cap.width / 2
                        + (arc.ringRadius + arc.ringWidth / 2) * Math.cos(originRad)
                startY: cap.height / 2
                        + (arc.ringRadius + arc.ringWidth / 2) * Math.sin(originRad)

                fillGradient: ConicalGradient {
                    centerX: cap.width / 2
                    centerY: cap.height / 2
                    // ConicalGradient measures from 3 o'clock and runs
                    // ANTICLOCKWISE, where the knob measures from 12 and runs
                    // clockwise; hence the negation as well as the offset. A
                    // wrong sign here draws a plausible ramp running the wrong
                    // way, which is easy to miss on a knob near mid-travel.
                    angle: -(root.originAngle - 90)
                    // Grey where the value starts, so the bar reads as
                    // filling with colour rather than as a colour fading in.
                    GradientStop { position: 0.0
                                   color: Theme.fade(Theme.ink, 0.20) }
                    GradientStop { position: Math.max(0.001,
                                                      Math.abs(arc.span) / 360)
                                   color: Theme.fade(root.tint, 0.80) }
                    GradientStop { position: 1.0
                                   color: Theme.fade(root.tint, 0.80) }
                }
                strokeColor: "transparent"
                strokeWidth: 0
                capStyle: ShapePath.FlatCap

                PathAngleArc {
                    centerX: cap.width / 2
                    centerY: cap.height / 2
                    radiusX: arc.ringRadius + arc.ringWidth / 2
                    radiusY: arc.ringRadius + arc.ringWidth / 2
                    startAngle: root.originAngle - 90
                    // Signed, so a bipolar parameter below the middle sweeps
                    // back the other way without a second code path.
                    sweepAngle: arc.span
                    // moveToStart: false ON PURPOSE. `true` starts a NEW
                    // subpath at the arc's own start, which overrides the
                    // startX/startY above — and the fill then closed from
                    // the inner arc's end straight across the face, drawing
                    // a line from the pointer back to zero. Qt FILLS an
                    // implicit close but does not STROKE it, which is why
                    // outlining the path did not show the culprit.
                    moveToStart: false

                    Behavior on sweepAngle {
                        enabled: !root.held      // never animate a finger
                        NumberAnimation { duration: Theme.easeExternal
                                          easing.type: Easing.OutCubic }
                    }
                }

                // Back along the inside, closing the ring into a sector.
                // moveToStart MUST be false here too — see the outer arc's
                // own comment above for why: the same implicit-close chord
                // draws from either arc alone if left at its default of true.
                PathAngleArc {
                    centerX: cap.width / 2
                    centerY: cap.height / 2
                    radiusX: arc.ringRadius - arc.ringWidth / 2
                    radiusY: arc.ringRadius - arc.ringWidth / 2
                    startAngle: root.originAngle - 90 + arc.span
                    sweepAngle: -arc.span
                    moveToStart: false
                }
            }
        }

        // A hairline at the rim, so the cap separates from the well behind it
        // rather than dissolving into it at the bottom where both go dark.
        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: "transparent"
            border { width: 1; color: Theme.fade(Theme.ink, root.held ? 0.55 : 0.32) }
        }

        // ── The indicator ────────────────────────────────────────────────
        // Parallel-sided and narrow. It was tapered, on the reasoning that a
        // straight mark reads as narrowing outwards because the arc it sits on
        // is longer there — true in the abstract, and not what it looked like
        // on the panel, where the taper read as a wedge rather than as a
        // pointer.
        Item {
            anchors.fill: parent
            rotation: root.angle
            Behavior on rotation {
                NumberAnimation { duration: root.held ? 0 : Theme.easeExternal
                                  easing.type: Easing.OutCubic }
            }

            Shape {
                anchors.fill: parent
                antialiasing: true
                layer.enabled: true
                layer.samples: 4

                ShapePath {
                    id: mark
                    fillColor: root.tint
                    strokeColor: Theme.fade(Theme.chassis, 0.55)
                    strokeWidth: 1

                    // Geometry is in the cap's own pixels, measured DOWN from
                    // its top edge, with the wedge drawn at 12 o'clock; the
                    // enclosing Item does the turning.
                    //
                    // R is the cap radius, so y = R is dead centre. The wedge
                    // has to live in the band between the rim and the hub: the
                    // hub's top edge is at y = R - hubRadius, and anything
                    // below that is simply covered up.
                    readonly property real cx: cap.width / 2
                    // At the rim itself, not inside it: stopping short left
                    // the pointer visually detached from the edge it reads
                    // against. The indicator is drawn over the arc, so the
                    // tip crossing the ring is what stitches them together.
                    readonly property real near: 0
                    readonly property real far: cap.outer - cap.inner * 0.94   // just above the hub
                    readonly property real halfNear: cap.outer * 0.072
                    readonly property real halfFar: cap.outer * 0.072

                    startX: mark.cx - mark.halfNear
                    startY: mark.near
                    PathLine { x: mark.cx + mark.halfNear; y: mark.near }
                    PathLine { x: mark.cx + mark.halfFar;  y: mark.far }
                    PathLine { x: mark.cx - mark.halfFar;  y: mark.far }
                    PathLine { x: mark.cx - mark.halfNear; y: mark.near }
                }
            }
        }

        // ── The hub, and the reading inside it ───────────────────────────

        // A second hairline, 2px clear of the hub and a fifth dimmer than
        // the hub's own edge. Purely a detail line — it says nothing, and it
        // must not look as though it does, which is what fixes both numbers:
        // any brighter and it competes with the value arc for "the ring that
        // means something", any closer and it reads as a thick hub border
        // rather than as a separate turn of the machining.
        //
        // The band it sits in is genuinely empty. The pointer stops at
        // 0.94 x inner (it is covered by the hub), and the arc's inner edge
        // is at 0.9 x outer, which is 0.9/0.6 = one and a half hub radii out.
        Rectangle {
            objectName: "hubDetailRing"         // so a test can find it
            anchors.centerIn: parent
            // A 1px border draws INSIDE the bounds, so a half-width of
            // inner+3 puts the ring across radius inner+2 to inner+3 and
            // leaves exactly two clear pixels against the hub.
            width: (cap.inner + 3) * 2
            height: width
            radius: width / 2
            color: "transparent"
            border { width: 1; color: Theme.fade(Theme.ink, 0.16 * 0.8) }
        }

        Rectangle {
            anchors.centerIn: parent
            width: cap.inner * 2
            height: width
            radius: width / 2
            color: Theme.chassis
            border { width: 1; color: Theme.fade(Theme.ink, 0.16) }

            Column {
                anchors.centerIn: parent
                spacing: -2

                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    // A 14-bit reading is SPLIT: the whole part here, the
                    // hundredths in the unit lane below. `Theme` owns the cut
                    // for the same reason it owns the interpolation — the two
                    // halves are taken from readout()'s own answer, so they
                    // cannot drift from what a text context prints.
                    text: root.bits === 14
                          ? Theme.readoutWhole(root.value, root.lo, root.hi,
                                               root.display)
                          : root.readout()
                    color: root.held ? Theme.ink : Theme.inkDim
                    // A tenth under the panel size: the hub is the tightest
                    // circle any value sits in, and at full size the reading
                    // crowded its edge. A control with a `display` gets six
                    // less again, because a scaled reading can be wide —
                    // `1.4 kHz` where a raw one is `64`.
                    //
                    // ─── MEASURED 2026-08-03, AND `100.00` DOES NOT FIT ────
                    //
                    // The hub is 69.6px across, so the chord at a 22px line is
                    // 66.0 — and `100.00` in the value face needs 67.2. It
                    // overflows by ~1px at exactly full scale and fits at
                    // every other value (`99.99` is 56.8). At the un-displayed
                    // 27px it needs 83.9 against a 64.1 chord, so the old size
                    // is not an option either.
                    //
                    // AND ADDING A `display:` BLOCK SILENTLY SHRANK THIS ROW
                    // FROM 27px TO 22. The size keys on the PRESENCE of a
                    // display, so making the macros 14-bit — which needed a
                    // display to render `0.00–100.00` — moved a type size DOWN
                    // on a panel whose sizes have only ever gone up, with
                    // nothing saying so. Found by the touch-model design pass,
                    // not by a test: no assertion here reads a font size.
                    //
                    // SO A 14-BIT CONTROL NOW KEYS ON `bits`, NOT ON THE
                    // PRESENCE OF ITS DISPLAY: its hub shows the WHOLE part
                    // only — the hundredths live in the unit lane below, per
                    // the 2026-08-03 touch design §5.2 — and `100` at the full
                    // 27px is 45.3 against a 66.9 chord, so the size the
                    // macros always had fits again. A 7-bit control WITH a
                    // display keeps the 22: its scaled reading really can be
                    // wide (`1.4 kHz`), and nothing about it has changed.
                    font { family: Theme.faceValue
                           pixelSize: Math.round(
                               ((root.display && root.bits !== 14)
                                    ? Theme.sizeValue - 6
                                    : Theme.sizeValue) * 0.9)
                           weight: Font.Medium }
                    Behavior on color { ColorAnimation { duration: Theme.easeTouch } }
                }
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    // THE LANE IS CONTESTED AND THE FRACTION WINS IT. The
                    // macros' `unit: '%'` is true and stays in the YAML — the
                    // patch detail renders these as text rows where `42.31 %`
                    // fits — but under a knob labelled with the macro's own
                    // name a percent sign says nothing, and the hundredths are
                    // the only thing on screen that moves during a fine drag.
                    text: root.bits === 14
                          ? Theme.readoutFraction(root.value, root.lo, root.hi,
                                                  root.display)
                          : root.readoutUnit()
                    visible: text !== ""
                    color: Theme.inkFaint
                    font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                           letterSpacing: 0.8 }
                }
            }
        }
    }

    // ── The gain rail ────────────────────────────────────────────────────
    // The readout of the GESTURE, not of the value: which band the finger is
    // in and how far it has pulled, drawn in the 32px of dead space under the
    // cap. It sits OUTSIDE `cap` deliberately — the cap is everything that
    // asserts a value and hides when the reading is stale, where the rail
    // follows `held`: a stale macro is still draggable, and dragging one
    // shows a rail with no number above it, which is honest.
    //
    // ONLY A 14-BIT CONTROL CARRIES IT — which is also "only the macro bay",
    // since the six macros are the only 14-bit parameters on this surface and
    // the bay is the only row with the 32px this spends 27 of (the detail row
    // has 12, and no bands to report).
    //
    // Rectangles, NEVER a Shape: every Shape on this component carries
    // `layer.enabled`, which is an offscreen buffer each, and the macro bay
    // is six of these on the row that never leaves.
    Item {
        id: rail
        objectName: "gainRail"
        visible: root.bits === 14
        anchors { horizontalCenter: parent.horizontalCenter
                  top: cap.bottom; topMargin: 5 }
        width: cap.width
        height: bar.height + 3 + word.implicitHeight

        // At rest, only machining: one hairline the width of a middle
        // segment, at hubDetailRing's exact value — the vocabulary this knob
        // already has for a line that says nothing. The eye has seen it long
        // before it lights up, which is the point.
        Rectangle {
            visible: !root.held
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(bar.height / 2)
            width: Math.round(rail.width / 6)
            height: 1
            color: Theme.fade(Theme.ink, 0.16 * 0.8)
        }

        Item {
            id: bar
            width: parent.width
            height: 4
            visible: root.held

            // Six outlined segments, symmetric about the centre: three bands
            // mirrored, so the |dx| thresholds — 58 and 116, derived from the
            // cap — land exactly on the thirds of the half-width and the
            // marker's |dx|/3 mapping falls out of the derivation rather than
            // being tuned. Outlined rather than filled, following the tag
            // chips; inactive segments at the arc's own unfilled-remainder
            // value, so the rail stays quieter than anything reporting a
            // value.
            Repeater {
                model: 6
                Rectangle {
                    required property int index
                    objectName: "railSegment"
                    // 0..5 left to right: FINEST FINE COARSE COARSE FINE
                    // FINEST. The lit one is the current band on the side the
                    // finger is on.
                    readonly property int bandOf: index < 3 ? 2 - index
                                                            : index - 3
                    readonly property bool onFingerSide: root.pull >= 0
                                                         ? index >= 3
                                                         : index < 3
                    x: Math.round(index * bar.width / 6)
                    width: Math.round((index + 1) * bar.width / 6) - x
                    height: bar.height
                    color: "transparent"
                    border {
                        width: 1
                        color: bandOf === root.band && onFingerSide
                               ? root.tint
                               : Theme.fade(Theme.ink, 0.09)
                    }
                }
            }

            // The finger's own position on the map: min(58, |dx|/3) out from
            // the centre, on the side the finger is on, pinned at the rim
            // from |dx| = 174.
            Rectangle {
                objectName: "railMarker"
                width: 2
                height: bar.height
                x: bar.width / 2 - width / 2
                   + (root.pull >= 0 ? 1 : -1)
                     * Math.min(bar.width / 2 - width / 2,
                                Math.abs(root.pull) / 3)
                color: root.tint
            }
        }

        Text {
            id: word
            objectName: "railWord"
            visible: root.held
            anchors { horizontalCenter: parent.horizontalCenter
                      top: bar.bottom; topMargin: 3 }
            text: root.band === 2 ? "FINEST"
                  : root.band === 1 ? "FINE" : "COARSE"
            // inkDim in COARSE and the tint in the fine bands, so entering
            // one is a COLOUR event as well as a text change — readable at
            // arm's length from the corner of the eye.
            color: root.band === 0 ? Theme.inkDim : root.tint
            font { family: Theme.faceLabel; pixelSize: Theme.sizeMicro
                   letterSpacing: 1.2 }
        }
    }

    // ── Touch ────────────────────────────────────────────────────────────
    // Vertical and relative, identical to a fader. See the header: the rotary
    // is what you read, not what you turn.

    // The travel is measured over the KNOB rather than the whole cell, so the
    // distance a value needs matches the size of the thing under your finger.
    // ── PULL-AWAY GAIN BANDS, for a 14-bit control only ──────────────────
    //
    // Drag on the knob for coarse. Pull the finger off to the side and the same
    // drag gets finer — one cap width out for FINE, two for FINEST, where one
    // pixel is one device count.
    //
    // WHY THE HORIZONTAL AXIS AT ALL. A 14-bit macro has 16,256 positions and
    // the cap is 116px, so one gain cannot serve both ends of the requirement:
    // a full sweep must stay one confident stroke (it does — 116px, exactly
    // what it costs at 7 bits) and 0.01 of the readout must be reachable (it is
    // — 1.63px in FINEST). A single gain fine enough for the second would need
    // a 16,256px stroke, which is forty times the width of the panel.
    //
    // THE THRESHOLDS ARE DERIVED, NOT CHOSEN. 58 is `cap.outer` — the edge of
    // the knob, so COARSE is exactly "still over the control" — and 116 is one
    // full cap width out.
    //
    // `|dx|`, NEVER SIGNED. The macro bay is right-anchored, so macro 6 has 67px
    // to its right and could not reach FINEST that way; every macro has at
    // least 498px to its LEFT. Signed dx would make one of six knobs
    // un-fine-tunable, differing from its five identical-looking neighbours in
    // a way nothing on screen could explain.
    //
    // NO NEW HANDLER AND NO TIME CONSTANT. `dx` is already emitted by
    // `RelativeDrag` and was already discarded here, so the rotated-input
    // arithmetic is not copied a second time and
    // `test_only_relative_drag_does_the_rotated_arithmetic` keeps passing
    // untouched. Anything driven by elapsed time would be zeroed by
    // `freeze_animations()`, which every test and every screenshot calls.
    //
    // See docs/superpowers/specs/archive/2026-08-03-14bit-macro-touch-design.md.

    //: `|dx|` at which each band begins, and the fall-back that gives it
    //: hysteresis. Six pixels is a judgement — a little over half of Qt's own
    //: `startDragDistance`, the smallest travel the platform calls deliberate
    //: — and it is what stops a finger resting on a boundary from chattering
    //: between two gains.
    //:
    //: HALVED 2026-08-03, by the owner, after the first go on the panel. They
    //: were 58 and 116 — one cap width out for FINE and two for FINEST, which
    //: was reasoned from the control's own geometry and never from a hand.
    //: **This is the one question no test here could answer**: the spec §8.6
    //: lists "whether 58px is the right distance against ordinary finger
    //: wander" among the three things needing the panel and a person, and it
    //: is the first of them to come back. Reaching FINEST wanted 116px of
    //: sideways travel on a 400px-tall panel, which is most of a thumb's
    //: comfortable arc before the wrist has to move.
    //:
    //: The RATIO is unchanged at 1:2, so the rail still reads as three even
    //: steps and §4.2's arithmetic is untouched — only the distance to walk.
    readonly property int fineAt: 29
    readonly property int finestAt: 58

    //: NOT halved with them, deliberately. Hysteresis guards against finger
    //: JITTER, and jitter is absolute — a tremor is the same two or three
    //: pixels whether the band it sits on is 29 wide or 58. Halving this to 3
    //: would have kept a ratio nothing depends on while cutting the guard
    //: below the thing it guards against. It comes down only because 6 against
    //: a 29px band is a fifth of it, where against 58 it was a tenth.
    readonly property int bandHysteresis: 4

    //: How much the value moves per pixel of vertical travel, per band. FINEST
    //: is ONE COUNT — finer than the readout can show, so the hundredths digit
    //: follows the finger and a pixel of jitter is usually invisible while
    //: still being a real, sent value.
    function gainFor(band) {
        const span = root.hi - root.lo
        if (band === 2) return 1
        if (band === 1) return span / cap.height / 16
        return span / cap.height
    }

    //: 0 coarse, 1 fine, 2 finest. Published so a test can read it and the rail
    //: can draw it; `-1` is never returned, because a 7-bit control has no
    //: bands and simply never leaves 0.
    property int band: 0

    //: The drag's horizontal displacement from the press, in the knob's own
    //: local pixels. Published for the same reason `band` is — the rail
    //: places its marker off it and a test reads it, where before it was
    //: local to `onMovedBy` and visible to nothing. SIGNED, because the
    //: marker sits on the side the finger is on; everything that DECIDES
    //: anything takes `Math.abs` of it, per the |dx|-never-signed rule above.
    property real pull: 0

    RelativeDrag {
        id: touch
        enabled: !root.unused

        //: THE PIVOT. The value and the vertical travel at the last band
        //: change, so a crossing moves nothing: without it the same finger
        //: position would be re-evaluated at a sixteenth of the gain and the
        //: value would leap by a factor of sixteen, which is the one thing a
        //: control on an instrument may never do.
        //:
        //: Its cost is real and is accepted: overshoot is DISCARDED at a band
        //: change and preserved within one. The alternative — remembering
        //: travel across a gain change — means a finger that has moved must
        //: sometimes move the value and sometimes not, on history the player
        //: cannot see.
        property int pivotValue: 0
        property real pivotDy: 0

        //: THE RAIL MUST BE RIGHT FROM THE INSTANT OF THE PRESS, and `began`
        //: does not fire until the drag threshold — 10px of travel. `pressed`
        //: is true from the finger landing, which is why RelativeDrag watches
        //: the press at all; without this reset the rail appears carrying the
        //: PREVIOUS gesture's band and marker for the first 10px of every
        //: touch, which is exactly the state it exists to report truthfully.
        onPressedChanged: if (pressed) { root.band = 0; root.pull = 0 }

        onBegan: {
            pivotValue = root.value
            pivotDy = 0
            root.band = 0
            root.pull = 0
        }
        onMovedBy: (dx, dy) => {
            root.pull = dx
            // A 7-BIT CONTROL NEVER LEAVES COARSE. 128 states across 116px is
            // 0.91px a step; a fine band on one would be a gesture that
            // changes nothing.
            if (root.bits === 14) {
                const away = Math.abs(dx)
                let next = root.band
                if (root.band === 0 && away >= root.fineAt) next = 1
                else if (root.band === 1) {
                    if (away >= root.finestAt) next = 2
                    else if (away < root.fineAt - root.bandHysteresis) next = 0
                } else if (root.band === 2
                           && away < root.finestAt - root.bandHysteresis) {
                    next = away < root.fineAt - root.bandHysteresis ? 0 : 1
                }
                if (next !== root.band) {
                    // Re-pivot on the value the finger is standing on RIGHT
                    // NOW, so the crossing itself is worth zero.
                    pivotValue = root.value
                    pivotDy = dy
                    root.band = next
                }
            }
            const next = Math.round(
                pivotValue - (dy - pivotDy) * root.gainFor(root.band))
            const clamped = Math.max(root.lo, Math.min(root.hi, next))
            if (clamped !== root.value) {
                root.value = clamped
                root.moved(clamped)
            }
        }
    }

    // ── Taps ─────────────────────────────────────────────────────────────
    // Two gestures beside the drag, and neither replaces it.
    //
    // A SINGLE TAP ON THE RING SETS THE VALUE to the angle tapped: the ring
    // is the band between the hub and the rim, where the arc and the pointer
    // are drawn, so the finger lands where the pointer will be. A tap on the
    // HUB sets nothing — it is where a thumb rests before a drag, and it
    // holds the reading the tap would be changing. The gap at the bottom of
    // the sweep belongs to whichever end is nearer.
    //
    // A DOUBLE TAP ANYWHERE ON THE CAP GOES `home` — what the control held
    // when the loaded preset loaded. A double tap on the ring therefore sets and then restores,
    // which costs one extra value on the wire and no delay on the single tap:
    // waiting out the double-tap interval before acting on a single one would
    // put a third of a second between a finger and a sound.
    //
    // A `TapHandler` at its default policy: travel past the drag threshold
    // cancels it, so a drag is never also a tap, and `eventPoint.position` is
    // in this item's own coordinates, so the rotation is already taken off.
    // It is on the ROOT and not on the cap: the cap is what a stale reading
    // hides, and a hidden value is still settable, exactly as it is still
    // draggable. So the position arrives in the cell's coordinates and the
    // cap's origin is taken off it; `valueAt` works in the cap's own.
    function valueAt(x, y) {
        const dx = x - cap.width / 2
        const dy = y - cap.height / 2
        const r = Math.sqrt(dx * dx + dy * dy)
        if (r < cap.inner || r > cap.outer + 6)
            return -1
        // From twelve o'clock, clockwise, in the frame `angle` is in.
        const a = Math.max(-root.sweep / 2, Math.min(root.sweep / 2,
                      Math.atan2(dx, -dy) * 180 / Math.PI))
        return root.lo + Math.round((a + root.sweep / 2) / root.sweep
                                    * (root.hi - root.lo))
    }

    function put(v) {
        if (v === root.value)
            return
        root.value = v
        root.moved(v)
    }

    TapHandler {
        enabled: !root.unused
        onSingleTapped: (point) => {
            const v = root.valueAt(point.position.x - cap.x,
                                   point.position.y - cap.y)
            if (v >= 0)
                root.put(v)
        }
        onDoubleTapped: (point) => {
            const dx = point.position.x - cap.x - cap.width / 2
            const dy = point.position.y - cap.y - cap.height / 2
            if (dx * dx + dy * dy <= (cap.outer + 6) * (cap.outer + 6)
                    && root.home >= root.lo && root.home <= root.hi)
                root.put(root.home)
        }
    }

    held: touch.pressed
}
