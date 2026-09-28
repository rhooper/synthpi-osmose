################################################################################
# modes.py — who owns the instrument.
#
# One enum in a file of its own, because two things need it and neither should
# own it. `core/scheduler.py` needs it to decide which tasks may fire (spec
# §6.1); `core/conversation.py` needs it as the axis it transitions on (§4.1).
# Putting it in the conversation would make the scheduler import the policy
# engine above it just to learn what a mode is, and defining it in both places
# is exactly the drift this package exists to prevent — so it lives beneath
# both, in the file with no dependencies at all.
#
# MODE IS NOT PHASE. Mode says WHO OWNS THE INSTRUMENT. Phase says WHAT WE ARE
# WAITING FOR, and Phase stays with the conversation, because only the
# conversation transitions it. v1 conflates the two: `self._scanner is not None`
# is tested in five places, three of which are really asking "may I transmit"
# and two of which are really asking "may I apply".
#
# A SCAN OWNS THE INSTRUMENT. Every one of a scan's 640 recalls makes the device
# volunteer a dump nobody asked for, and v1 suppresses the consequences in three
# separate places — `device.tick()` and `_expire_sync` in `_on_flush`
# (midi_link.py:1071-1088) and the clock in `_on_pulse`. Here it is one column
# in a task table: a task whose `modes` do not contain the current mode does not
# fire, which is an absence rather than a suppression, and an absence cannot be
# forgotten at a fourth site.
################################################################################

from enum import Enum


class Mode(Enum):
    """Who is driving the Osmose right now."""

    #: The surface is. Everything may run.
    NORMAL = "normal"
    #: A preset scan is. It walks 640 slots back to back and nothing else may
    #: transmit, ask for a dump, or apply one while it does.
    SCANNING = "scanning"

    def __str__(self) -> str:
        # So a log line reads "held: scanning" rather than "held: Mode.SCANNING".
        return self.value
