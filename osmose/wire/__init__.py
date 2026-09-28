"""MIDI transports: USB (rtmidi) and GPIO serial, plus the Haken ch16 codec.

The bottom of the stack. May import stdlib, mido, rtmidi, pyserial and
osmose.log — and nothing else of ours. It knows about bytes on a cable; it does
not know what a preset is, where one is stored, or that there is a panel.
"""
