"""Touchscreen control surface for the Expressive E Osmose.

FOUR LAYERS, AND THE DIRECTION BETWEEN THEM IS THE POINT.

    wire/    the protocol. stdlib, mido, rtmidi, pyserial — and nothing of ours
             but the logger. It knows about bytes on a cable and not about
             presets, pages or panels.
    store/   the preset database. It may import the logger and nothing else of
             ours: not core, not wire. A store that reached back up into the
             device model is how a test once destroyed a real scan.
    core/    the device model. May reach down into wire, store and params.
    qt/      the surface. Not in this milestone.

Qt appears in NONE of the above. That is the rule that makes the surface
replaceable and the rest of it testable without a display, and it is enforced
rather than remembered — tests/test_layering.py walks the AST of every file
here and fails on the first import that breaks it.
"""
