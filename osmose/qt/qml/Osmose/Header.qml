// Header.qml — the 52px strip: what the instrument is, what it is doing, and
// where you can go.
//
// Four things in one lane, left to right: the wordmark, one activity slot, the
// tempo, and the tab strip. The order is not decoration — it is the order in
// which you stop caring. Whether the Osmose is there at all outranks what it is
// busy with, which outranks the tempo, which outranks navigation.
//
// EVERYTHING HERE THAT CAN BE PRESSED IS A RECTANGLE THAT REACTS. The wordmark
// and the tempo were both bare `Row`s with a TapHandler on them: 20px tall —
// under half a fingertip — and identical whether or not your finger was on
// them. A tree-walking press sweep refuses both, and caught them within a
// minute of the handlers being added.

import QtQuick
import Osmose

Item {
    id: header

    height: Theme.headerHeight

    // Where the macro bay's left edge falls. The tab strip fills from it to the
    // panel edge; the tempo sits just left of the strip. Handed down by
    // `AppShell` rather than read off the bay, which is laid out later.
    property real macroRule: 0

    // Invisible while browsing, and that is what makes it inert: an invisible
    // Item receives no input. Left visible, the tab strip sits directly over
    // the browser's search box, so tapping search changed page.
    visible: !ViewState.browsing

    // ── The wordmark ──────────────────────────────────────────────────────
    // A LABEL, NOT A BUTTON, as of 2026-08-06: it used to open `DeviceView`
    // on a tap, styled as a pressable button to say so (`brandButton`, a
    // `Rectangle` reacting to a `TapHandler`). The owner asked for that
    // target removed — the door it opened is still here, just not on the
    // name any more: `activitySlot` below carries the identical
    // `TapHandler` and is now the SOLE way into it from this header.
    // `DeviceView` itself retired 2026-08-07 — its content is the DEVICE
    // tab of `InfoView` now (labelled SYSTEM), and `activitySlot`'s handler
    // opens THAT instead; see its own comment below. A `Rectangle` styled
    // to look pressable while doing nothing is worse than plain text, so
    // the button shell went with the handler rather than staying as an
    // inert husk.
    Row {
        id: brand
        anchors { left: parent.left; leftMargin: 20
                  verticalCenter: parent.verticalCenter }
        spacing: 10

        // PRESENCE, not connection, and the colours say exactly that much. The
        // Osmose never answers the editor handshake other EaganMatrix devices
        // do, so there is no link state to report: there is its CC 117 DSP
        // ping, heard recently or not heard. Green means heard — the instrument
        // is alive and talking — and red means nothing has arrived, which is as
        // true of a sleeping Osmose as of an unplugged cable. Neither claims a
        // session, and the words beside it say "no device" rather than
        // "disconnected" for the same reason.
        //
        // It was coral-or-grey, which is the surface's own resting colour and
        // read as decoration. A signal has to sit outside the palette it is
        // reporting on.
        //
        // IT IS THE INSTRUMENT'S OWN MARK, drawn rather than fetched:
        // Expressive E's logo is a mirrored E — a stem on the right with two
        // arms reaching left and the stem standing proud of both. Three
        // rectangles, so it costs one batch and needs no image file, no asset
        // path and no second thing to deploy. A 9px dot said "something is or
        // is not there"; the mark says WHAT is or is not there, in the same
        // space and with the same two colours.
        //
        // Proportions are measured off the wordmark: width 0.64 of height,
        // stem 0.19, arms 0.16 thick with a 0.24 gap.
        Item {
            id: eeMark
            objectName: "presenceMark"
            anchors.verticalCenter: parent.verticalCenter
            height: 15
            width: Math.round(height * 0.64)

            // `markColour`, not `color`: an Item has no `color`, so declaring
            // one works — and a reader who assumes it is the built-in fill and
            // sets it expects a painted rectangle. The tests that assert this
            // SIGNAL read this property; what is asserted is the signal, not
            // the shape carrying it.
            readonly property color markColour:
                Device.seen ? Theme.statusColour("live")
                            : Theme.statusColour("absent")
            readonly property real bar: Math.max(2, Math.round(height * 0.16))
            readonly property real stem: Math.max(2, Math.round(height * 0.19))

            // The stem, standing proud of both arms.
            Rectangle {
                anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
                width: eeMark.stem
                color: eeMark.markColour
                Behavior on color { ColorAnimation { duration: Theme.easeExternal } }
            }
            // The two arms, reaching left from it. Referenced through `eeMark`
            // and not `parent`: a Repeater's delegate resolves names against
            // its own component root first, and every property below exists on
            // a Rectangle too.
            Repeater {
                model: 2
                Rectangle {
                    required property int index
                    anchors { left: eeMark.left; right: eeMark.right }
                    height: eeMark.bar
                    y: index === 0
                       ? Math.round(eeMark.height * 0.22)
                       : eeMark.height - Math.round(eeMark.height * 0.24) - height
                    color: eeMark.markColour
                    Behavior on color { ColorAnimation { duration: Theme.easeExternal } }
                }
            }
        }

        Text {
            id: wordmark
            objectName: "wordmark"
            anchors.verticalCenter: parent.verticalCenter
            text: "OSMOSE"
            color: Theme.inkDim
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                   letterSpacing: 3.0; weight: Font.DemiBold }
        }
    }

    // ── ONE slot for whatever the device is busy with ────────────────────
    //
    // It lives to the RIGHT of the wordmark rather than inside it, which is the
    // whole reason it is one slot at all. Every message here has a different
    // width — "reading device…", "no device", "SCAN 137/412", nothing — and
    // with them between the wordmark and the tabs, PRESETS slid sideways every
    // time the device drew breath. They were two separate items in that row, so
    // it could slide twice.
    //
    // The scan is the one that keeps its box: it is a twenty-minute operation
    // with a modal of its own, and the border is what tells it apart from a
    // passing status line. What is still UNSCANNED is not said here at all —
    // that reads above the preset name, where there is room for a sentence
    // instead of a number.
    Rectangle {
        id: activitySlot
        objectName: "activitySlot"
        anchors { left: brand.right; leftMargin: 22
                  verticalCenter: parent.verticalCenter }

        // A HARD CEILING, because the tempo block starts at the macro rule and
        // this lane ends there. It used to be free to grow into whatever was to
        // its right, and what was to its right was nothing — so a scan message
        // one word longer than the gap simply drew over the tempo, two strings
        // on top of each other with nothing anywhere reporting it.
        //
        // Eliding is the BACKSTOP, not the plan: the wording below is short
        // enough to fit on both machines, and a test asserts it. But an elided
        // message is visible and an overlap is not.
        readonly property real ceiling: Math.max(60, tempoButton.x - x - 12)
        readonly property real padding: Device.scanRunning ? 20 : 0
        width: Math.min(activity.implicitWidth + padding, ceiling)

        // 30, NOT 26. It carries a TapHandler — tapping it opens SYSTEM on
        // its DEVICE tab, same as the wordmark used to before its own tap
        // was removed — so it is a control, and 26 is under the
        // 28px a fingertip needs. v1 has it at 26 and its own press sweep never
        // said so: the lane is `visible: text !== ""`, the fixture's device was
        // present and idle, so the slot was invisible and the sweep skipped it
        // entirely. A sweep only covers what the fixture populates.
        //
        // THAT SAME "invisible when idle" SHAPE BECAME A REAL BUG, NOT A
        // TESTING GAP, THE DAY THE WORDMARK'S OWN TAP WAS REMOVED (2026-08-06).
        // "same as the wordmark," two lines up, used to mean this slot was a
        // REDUNDANT door — the wordmark was the one door that never
        // disappeared. Once it became the SOLE door, `visible: text !== ""`
        // meant the one way to reach DeviceView (and so the one way to reach
        // SCAN PRESETS…) vanished in the ordinary connected-and-idle state,
        // which is most of a session. Fixed below: the slot no longer gates
        // on having a status message, and the idle branch of `activity.text`
        // now says `DEVICE` instead of nothing, so there is always something
        // to see and tap.
        height: 30
        radius: Theme.radius
        // ...and it YIELDS THE SLOT while a fault is flashing. One slot is the
        // whole design of this lane — two messages side by side is how PRESETS
        // came to slide — and for the four seconds a fault is up it is the
        // louder claim: READING comes back the moment the flash expires, where
        // a fault nobody saw never comes back at all.
        //
        // IT YIELDS TO `REMOTE` TOO, AND OUTRANKS IT DURING A SCAN. Three
        // things want one slot now and the order is by what a person can act
        // on. A fault is an event that never comes back, so it is first. A
        // SCAN is a twenty-minute operation with a moving number and it wins
        // over REMOTE, which is a state that will still be true in twenty
        // minutes' time — a countdown replaced by a steady word for the whole
        // of a scan would read as a panel that had stopped. READING loses to
        // REMOTE: it is up for ~1.4 s at a time, it recurs, and a state
        // indicator interrupted by a transient one is a state indicator
        // nobody trusts.
        // ALWAYS reachable now, the door being sole — yielding only to a
        // FAULT (never comes back if missed) and to REMOTE outside a scan
        // (see the priority ordering above). No longer gated on `activity.
        // text !== ""`: an idle, connected device said nothing here and so
        // was not here at all.
        visible: !faultSlot.visible
                 && (Device.scanRunning || !remoteSlot.visible)

        // ...and it now REACTS. It did not, for the same reason: an invisible
        // control cannot be caught looking identical under a finger — see
        // docs/UI_DESIGN.md §5 on why a press highlight is this surface's
        // only confirmation a tap landed.
        color: Theme.pressed("transparent", activityTap.pressed)

        // A NAMED PROPERTY, because a `border` group crosses to Python as a
        // `QQuickPen` and cannot be read — `RuntimeError: Can't find converter
        // for 'QQuickPen*'`. Anything a test has to assert about an edge needs
        // a name of its own.
        readonly property int edgeWidth: Device.scanRunning ? 1 : 0
        border { width: activitySlot.edgeWidth
                 color: Theme.categoryColour("macro", true, false) }

        Text {
            id: activity
            objectName: "activityText"
            anchors.centerIn: parent
            width: Math.min(implicitWidth, activitySlot.ceiling - activitySlot.padding)
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight

            // Ordered by what causes what. A scan produces hundreds of dumps,
            // so it speaks for them rather than flickering against them; and
            // either of those two outranks "no device", which cannot be true
            // while the device is answering.
            //
            // "SCAN", not "SCANNING": the lane is 195px and the longer word
            // needs 244 of it on the Pi, where Piboto Condensed is not the font
            // any of this was measured in. The box around it, the moving number
            // and the scan's own modal all say it is in progress; the word was
            // the only part carrying no information something else was not.
            // "READING", NOT "READING DEVICE", and it is the SCAN argument
            // again one line down. Measured 2026-08-03: the lane's ceiling is
            // 152px — `tempoButton.x - x - 12` — and `READING DEVICE` at 20px
            // with 2.4 of letter spacing wants 190, so it was ELIDED to
            // `READING DEVI…` for the whole life of the header. Nothing said
            // so: eliding is the backstop and it is silent by design, and the
            // test that pins the scan line against exactly this was never
            // written for the reading line.
            //
            // `DEVICE` WAS THE WORD CARRYING NOTHING, back when the wordmark
            // was a second, always-visible door to the same menu — cut for
            // exactly that reason. It carries the whole meaning now that the
            // wordmark's own tap is gone (2026-08-06) and this slot is the
            // ONLY door: an idle, connected device has to say SOMETHING, or
            // the slot (see its own `visible` above) has nothing to be
            // visible ABOUT. `READING` still wins while it lasts — it is the
            // loudest thing on the panel for that ~1.4s, same as always.
            text: Device.scanRunning
                  ? "SCAN " + Device.scanDone + "/" + Device.scanTotal
                  : Device.syncing ? "READING"
                  : Device.seen ? "DEVICE" : "no device"

            // READING is the loudest thing on the panel while it lasts, and
            // deliberately so: it means what you are looking at is NOT CURRENT
            // YET, and the whole surface is showing numbers that may be about
            // to change. It is also the state you are in for a second and a
            // half after every power-cycle and every replug, which is exactly
            // when a quiet grey "reading device…" told nobody anything.
            readonly property bool reading: Device.syncing && !Device.scanRunning
            color: reading ? Theme.statusColour("busy")
                           : (Device.scanRunning ? Theme.ink : Theme.inkFaint)
            font { family: Theme.faceLabel
                   pixelSize: reading ? Theme.sizeTab + 3 : Theme.sizeMicro + 2
                   letterSpacing: reading ? 2.4 : 1.2
                   weight: (reading || Device.scanRunning) ? Font.DemiBold
                                                           : Font.Normal }

            // 0.5 Hz, the same cadence as the corner wait mark and the offline
            // notice, so the panel has ONE blink rate rather than a collection
            // of them. It pulses rather than blinks out: this is a progress
            // signal, not a warning, and it must stay readable at the bottom of
            // the cycle.
            SequentialAnimation on opacity {
                running: activity.reading
                loops: Animation.Infinite
                NumberAnimation { from: 1.0; to: 0.45; duration: 1000
                                  easing.type: Easing.InOutQuad }
                NumberAnimation { to: 1.0; duration: 1000
                                  easing.type: Easing.InOutQuad }
            }
            // A stopped animation leaves opacity wherever it was, so the next
            // message would inherit a half-faded one.
            onReadingChanged: if (!reading) opacity = 1.0
        }

        // Opens `InfoView` (labelled SYSTEM) on its DEVICE tab — `DeviceView`
        // itself retired 2026-08-07, the door this used to open directly.
        // OPEN FIRST, AIM SECOND, the same discipline `faultTap`/`remoteTap`
        // below already follow: `infoOpen`'s setter resets `infoView` to
        // DIAGNOSTICS on open, so the tab has to be set AFTER.
        TapHandler {
            id: activityTap
            onTapped: {
                ViewState.infoOpen = true
                ViewState.infoView = "device"
            }
        }
    }

    // ── The fault flash: an exception, beside the name of the instrument ──
    //
    // THE APPLIANCE HAS NO OTHER CHANNEL. Everything the app says goes to a
    // stderr nobody is looking at — lightdm truncates it per session, and
    // there is no way to screenshot the running panel over ssh — so a QML
    // binding that throws has always been invisible from the front:
    // `Library.recall`'s TypeError answered every press of RESTORE from B5 to
    // 2026-08-03 and the only symptom was a modal that did not shut. This is
    // where that fault now APPEARS: `Log.flashText` arms when a fault record
    // lands in the ring (a Qt warning — how a throwing binding arrives — an
    // ERROR, or an uncaught exception) and clears FLASH_S = 4 s later, both
    // on the tick, so no Timer lives here for the frozen walk to catch.
    //
    // IT SAYS A COUNT, NOT THE MESSAGE. The lane's ceiling is ~152px and any
    // real message would elide into noise; `FAULT` / `n FAULTS` fits, and the
    // one thing a player can act on is "go and look" — so tapping it opens
    // the log itself, the INFO view's viewer, where the whole line is.
    //
    // The fades ride `Theme.easeExternal`, which is what `freeze_animations`
    // zeroes — the same contract as the presence mark's ColorAnimation above.
    Rectangle {
        id: faultSlot
        objectName: "faultSlot"
        anchors { left: brand.right; leftMargin: 22
                  verticalCenter: parent.verticalCenter }

        // The same hard ceiling as the activity slot, for the same reason:
        // this lane ends where the tempo begins, and an overlap is invisible
        // where an elided message is merely short.
        readonly property real ceiling: Math.max(60, tempoButton.x - x - 12)
        width: Math.min(faultText.implicitWidth + 20, ceiling)
        height: 30
        radius: Theme.radius
        color: Theme.pressed("transparent", faultTap.pressed)
        border { width: 1; color: Theme.alert }

        opacity: Log.flashText !== "" ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

        Text {
            id: faultText
            objectName: "faultFlashText"
            anchors.centerIn: parent
            width: Math.min(implicitWidth, faultSlot.ceiling - 20)
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            text: Log.flashText
            color: Theme.alert
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }

        TapHandler {
            id: faultTap
            // OPEN FIRST, AIM SECOND — `infoOpen`'s setter resets
            // `infoView` to DIAGNOSTICS on OPEN (deliberately, see
            // viewstate.py), so the other order reads as a tap that half
            // worked. Opens `InfoView` on DIAGNOSTICS — `Diagnostics.qml`'s
            // content, one of the screen's three tabs since 2026-08-06.
            onTapped: { ViewState.infoOpen = true
                        ViewState.infoView = "diagnostics" }
        }
    }

    // ── REMOTE: somebody else has the instrument ─────────────────────────
    //
    // The owner asked for the screen to show remote-control status when
    // yielding or offline. It reuses the fault flash's SHAPE — same slot,
    // same 30px height, same ceiling, same tap-to-INFO — with two
    // differences that are the whole design:
    //
    // IT PERSISTS. `Log.flashText` arms for FLASH_S = 4 s because a fault is
    // an EVENT: it happened, you were told, the lane goes back to duty. This
    // reports a STATE, and a state indicator that times out is a lie the
    // moment it does — the remote client is still holding the instrument at
    // second five. There is no timer here and nothing expires it; the server
    // writes `Remote.badge` and it stays written.
    //
    // IT IS NEVER DRAWN FOR `share`. That mode changes nothing about the
    // instrument — it is the no-op, and it is the DEFAULT precisely so a
    // client that says nothing about the instrument does nothing to it.
    // Marking it would train the eye to ignore the badge, which is the
    // failure mode of every indicator that is usually on. `Remote.badge` is
    // "" for `share` and the emptiness is what hides this.
    //
    // The colour is the MACRO accent rather than `Theme.alert`: a fault is
    // wrong and this is merely true. Sharing the alert red would make a
    // remote session read as a failure at a glance across a room, which is
    // the only distance this badge is ever read at.
    Rectangle {
        id: remoteSlot
        objectName: "remoteSlot"
        anchors { left: brand.right; leftMargin: 22
                  verticalCenter: parent.verticalCenter }

        readonly property real ceiling: Math.max(60, tempoButton.x - x - 12)
        readonly property color accent: Theme.categoryColour("macro", true, false)
        width: Math.min(remoteText.implicitWidth + 20, ceiling)
        height: 30
        radius: Theme.radius
        color: Theme.pressed("transparent", remoteTap.pressed)
        border { width: 1; color: remoteSlot.accent }

        // A SCAN OUTRANKS IT — see `activitySlot.visible` for the argument.
        // Written as an opacity rather than a bare `visible` so the fade
        // rides `Theme.easeExternal`, which is what `freeze_animations`
        // zeroes: `test_a_frozen_surface_has_NOTHING_still_moving_in_it`
        // walks for anything still running and a Behavior on a theme-fed
        // duration is the shape it accepts.
        opacity: (Remote.badge !== "" && !faultSlot.visible
                  && !Device.scanRunning) ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: Theme.easeExternal } }

        Text {
            id: remoteText
            objectName: "remoteBadgeText"
            anchors.centerIn: parent
            width: Math.min(implicitWidth, remoteSlot.ceiling - 20)
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            text: Remote.badge
            color: remoteSlot.accent
            font { family: Theme.faceLabel; pixelSize: Theme.sizeTab
                   letterSpacing: 1.6; weight: Font.DemiBold }
        }

        TapHandler {
            id: remoteTap
            // OPEN FIRST, AIM SECOND, exactly as the fault flash above —
            // opens `InfoView` on DIAGNOSTICS. What it shows is WHO is
            // attached, in what mode and since when, which is the one
            // question this badge provokes and the only place on the panel
            // that answers it.
            onTapped: { ViewState.infoOpen = true
                        ViewState.infoView = "diagnostics" }
        }
    }

    // ── The clock master's tempo ─────────────────────────────────────────
    //
    // A global thing — it keeps running whatever page you are on — so reading
    // it should not mean going to the Arp page to look. It sits directly LEFT
    // OF THE TAB STRIP, which begins on the macro rule. The tempo held that
    // rule itself for one revision; the tabs are the better claim on it, being
    // nine targets rather than one, so the tempo moved over and kept the corner
    // it reads well in.
    //
    // The 10px inset is what makes the NUMBER sit on the macro rule rather than
    // the button's edge: the alignment is to the digit, which is what you read.
    Rectangle {
        id: tempoButton
        objectName: "tempoButton"
        anchors { right: tabs.left; rightMargin: 10
                  verticalCenter: parent.verticalCenter }
        width: tempo.width + 20
        height: Theme.headerHeight - 12
        radius: Theme.radius
        color: Theme.pressed("transparent", tempoTap.pressed)
        border { width: tempoTap.pressed ? 1 : 0; color: Theme.wellEdge }

        Row {
            id: tempo
            objectName: "tempoRow"
            anchors { left: parent.left; leftMargin: 10
                      verticalCenter: parent.verticalCenter }
            spacing: 7

            // Bumped once per quarter note by the same pulse loop that puts the
            // 24 PPQN on the wire, so the mark is in step with what actually
            // went down the cable rather than with a second clock that would
            // drift against it — and a stopped clock produces no beats, so
            // nothing here animates at all while it is stopped. A repeating
            // animation would otherwise keep the render thread waking at frame
            // rate for as long as the panel is switched on, which on a 1 GB Pi
            // that is also decoding 620-message dumps is not free.
            //
            // `Transport.beat` has its OWN notify signal, so this is the whole
            // of it. v1 carries all three clock fields in one dict behind one
            // signal, and needed a second `Connections` block that re-fired on
            // every tempo change as well.
            readonly property int beat: Transport.beat
            readonly property bool running: Transport.running

            onBeatChanged: if (running) beatPulse.restart()
            onRunningChanged: if (!running) {
                beatPulse.stop()
                beatDot.scale = 1.0
                beatDot.opacity = beatDot.restOpacity
                bpm.opacity = 1.0
            }

            // ONE ANIMATION FOR ONE EVENT. v1 has two — `beatPulse` on the
            // scale and `beatFlash` on the opacity — with the timings named in
            // one and read from the other so they could not drift. That is the
            // right instinct and this is the next step of it: a beat is one
            // thing happening, so it is one animation with three legs, for the
            // same reason the caliper travels as one instrument.
            //
            // `scale` is a render transform, so the dot growing does not move
            // the reading beside it; the reading answers by brightening
            // instead, because a number that jumped would be unreadable at 240
            // BPM.
            //
            // Lengthened and brightened from 40/220: at 120 BPM a beat is
            // 500ms, so a 260ms event was lit for barely half of it and read as
            // a tick rather than a pulse. 380ms of decay still finishes well
            // inside a beat at 240 BPM (250ms is the limit, and OutCubic has
            // spent most of its travel by then), so it cannot smear into the
            // next one at any tempo the arp can be driven at.
            readonly property int flashRise: 55
            readonly property int flashFall: 380
            readonly property real bpmDim: 0.76

            SequentialAnimation {
                id: beatPulse
                ParallelAnimation {
                    // STOPPED, THE DOT ONLY BRIGHTENS — it does not grow. The
                    // scale says "a pulse just left the port"; there is no
                    // pulse when the clock is stopped, and a dot that swelled
                    // anyway would be the panel claiming to be sending.
                    NumberAnimation { target: beatDot; property: "scale"
                                      to: tempo.running ? 1.75 : 1.0
                                      duration: tempo.flashRise
                                      easing.type: Easing.OutQuad }
                    NumberAnimation { target: beatDot; property: "opacity"
                                      to: tempo.running ? 1.0 : 0.85
                                      duration: tempo.flashRise }
                    NumberAnimation { target: bpm; property: "opacity"
                                      to: 1.0; duration: tempo.flashRise }
                }
                ParallelAnimation {
                    NumberAnimation { target: beatDot; property: "scale"
                                      to: 1.0; duration: tempo.flashFall
                                      easing.type: Easing.OutCubic }
                    NumberAnimation { target: beatDot; property: "opacity"
                                      to: beatDot.restOpacity
                                      duration: tempo.flashFall
                                      easing.type: Easing.OutCubic }
                    // Stopped, the reading stays at full: only a RUNNING clock
                    // breathes, because the dim is what says "between beats".
                    NumberAnimation { target: bpm; property: "opacity"
                                      to: tempo.running ? tempo.bpmDim : 1.0
                                      duration: tempo.flashFall
                                      easing.type: Easing.OutCubic }
                }
            }

            // IT SITS INSIDE THE READING — `120 ● BPM` — rather than in front
            // of it. Outside, it was the leftmost thing in the block, so
            // aligning the block to the macro rule would have aligned a 9px
            // lamp to the knob and left the number hanging four pixels off. In
            // between, it is part of the reading it reports on and the digit is
            // what lines up.
            Text {
                id: bpm
                objectName: "bpmReadout"
                anchors.verticalCenter: parent.verticalCenter
                text: Transport.bpm.toFixed(0)
                color: tempo.running ? Theme.ink : Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeTab }
            }

            // THE DOT SHOWS THE TEMPO WHETHER OR NOT THE CLOCK IS RUNNING, at
            // two brightnesses — the same answer the arp page's pip gives, and
            // for the same reason. Driven by `Transport.beat` while running,
            // which Python bumps once a quarter note, so the flash is evidence
            // that a pulse really left the port. Driven by a local timer at
            // 60000/bpm while stopped, which says only "this is the tempo you
            // have set". Bright means sending.
            //
            // The two must not both run: `beatTick` is gated on NOT running, so
            // a running clock has exactly one driver and cannot double-flash.
            Rectangle {
                id: beatDot
                objectName: "beatDot"
                anchors.verticalCenter: parent.verticalCenter
                width: 9; height: 9; radius: 4.5
                color: tempo.running ? Theme.pageColour("arp") : Theme.inkFaint

                // Lifted with the flash. The dot at rest has to stay clearly
                // BELOW the lit state or the pulse stops reading as one, so
                // both ends moved together.
                readonly property real restOpacity: tempo.running ? 0.42 : 0.22
                opacity: restOpacity

                Timer {
                    id: beatTick
                    // A quarter note at the set tempo. Clamped because a bpm of
                    // zero would be an interval of infinity and a silly one
                    // would be a timer firing every frame.
                    interval: Math.max(120, Math.min(4000,
                              60000 / Math.max(1, Transport.bpm)))
                    repeat: true
                    // ...AND IT STOPS WHEN ANIMATIONS ARE FROZEN, which is the
                    // one thing `freeze_animations` could not reach. It zeroes
                    // the DURATIONS; this is a TIMER, so the dot went on being
                    // restarted and every screenshot caught it at whatever
                    // phase the wall clock happened to hold.
                    //
                    // That made the whole Stage B gate non-deterministic in a
                    // way that hid from the obvious check: `--compare header
                    // --page playing` on its own is 0 pixels, and the SAME page
                    // inside a full eight-page run is 77, because by then the
                    // two surfaces have been alive for different lengths of
                    // time and their pulses have drifted apart. The brighter
                    // side even flips between pages. A gate that passes when
                    // you test it and fails when somebody runs the whole thing
                    // is worse than no gate.
                    //
                    // The same line is in v1's Main.qml, and it has to be: v1
                    // is what `--compare` renders on the other side, so
                    // freezing one surface alone turns an occasional difference
                    // into a permanent one.
                    running: !tempo.running && !ViewState.browsing
                             && Theme.easeExternal > 0
                    onTriggered: beatPulse.restart()
                }
            }

            // The unit, following the dot. Its opacity READS the number's
            // rather than being animated alongside it: one animation, one thing
            // to keep in step, and a beat cannot brighten half a reading.
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "BPM"
                opacity: bpm.opacity
                color: tempo.running ? Theme.ink : Theme.inkFaint
                font { family: Theme.faceValue; pixelSize: Theme.sizeTab }
            }
        }

        // THE TEMPO IS A LINK TO THE PAGE THAT OWNS IT. It is the only reading
        // in the header that is also a setting, and it was the one thing on the
        // surface you could see but not reach — the Arp tab is at the far end
        // of a run of nine.
        //
        // On the BUTTON, not on either Text, so the gaps between them and the
        // dot are all part of the target: three handlers would leave dead
        // stripes down the middle of a 100px block.
        //
        // `ViewState.go` validates the destination against the parameter map
        // and says so in the log if it fails, so a page renamed in the YAML
        // makes this INERT rather than blanking the surface with no way back.
        TapHandler { id: tempoTap; onTapped: ViewState.go("arp") }
    }

    // ── The tabs ─────────────────────────────────────────────────────────
    //
    // ONE STRIP, with PRESETS at its head. It was two: PRESETS lifted out and
    // set beside the wordmark, on the reasoning that it picks a SOUND where
    // every other tab picks a set of parameters. That reasoning still holds and
    // it is not what the strip is for — a run of tabs is a map of where you can
    // go, and taking one destination off the map to make a point about it meant
    // the map was wrong. Its head is a strong enough position to say the same.
    TabStrip {
        id: tabs
        objectName: "tabStrip"

        // FROM THE MACRO RULE TO THE RIGHT EDGE, filling it. The strip used to
        // be sized by its own captions and pushed against the right, so the gap
        // in front of it was whatever nine words happened not to need — a
        // ragged left edge on the one run of controls that is on screen
        // whatever page you are on.
        anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
        justifyWidth: header.width - header.macroRule

        // Reordered HERE and not in `Params`. That model is a faithful account
        // of the parameter map; where a tab is DRAWN is this file's business
        // and nothing else's, and a model that reordered would make `hasPage`
        // and the strip two views of a list that can disagree.
        //
        // Written as a loop rather than as `Array.filter`/`concat` on purpose:
        // `Params.tabs` crosses the Python boundary as a QVariantList, and
        // `.length` with indexing is the access this surface proves works. It
        // reads as a function but behaves as a binding — QML captures every
        // property read during evaluation, including ones inside a call.
        //
        // TWO PULLED HEADS, NOT ONE, as of MATRIX's 2026-08-06 promotion.
        // `points` is deliberately NOT first in `osmose.yaml`'s own list —
        // that position is `fx`'s, the app's LANDING PAGE (`ViewState`'s own
        // default and where `dismissBrowser()` returns to; see `osmose.yaml`'s
        // comment on `points` for why letting it claim `_pages[0]` would have
        // silently moved both). So the visual position "immediately after
        // PRESETS" is stated explicitly, here, rather than inherited for free
        // from list order the way it was for one head.
        tabs: {
            const all = Params.tabs
            const heads = [ViewState.browsePage, "points"]
            const out = []
            for (const head of heads)
                for (let i = 0; i < all.length; ++i)
                    if (all[i].id === head) out.push(all[i])
            for (let i = 0; i < all.length; ++i)
                if (heads.indexOf(all[i].id) < 0) out.push(all[i])
            return out
        }
        current: ViewState.page
        // The head of the strip, drawn at full white whether it is the page you
        // are on or not.
        emphasised: ViewState.browsePage
        onSelected: (pageId) => ViewState.go(pageId)
    }
}
