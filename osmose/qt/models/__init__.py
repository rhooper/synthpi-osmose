"""The singletons QML binds to — one file each, none of them knowing the core.

Nine objects replace v1's single `Bridge`, and the split is not tidiness. A
`Bridge` that owns everything has to notify about everything, so every consumer
re-evaluates on every change: `presetInfoChanged` fanned out to thirteen
properties, three of which ran a full-table SELECT. Split by *what changes
together*, a filter change touches the library and nothing else.

**A model never imports `osmose.core`, and the core has never heard of a model.**
`wiring.py` is the one place that knows both — it subscribes to the engine's
events and calls the models' setters. That is what lets every model be tested by
setting a property and reading a signal, with no engine, no instrument and no
store.

The setters are plain Python methods in `snake_case`; the QML-facing surface is
`Property` and `Slot` in `camelCase`. A method with no `@Slot` cannot be reached
from QML at all, which is the cheapest way to keep "what the wiring may do" and
"what a finger may do" from being the same list.
"""

from .current_preset import CurrentPreset
from .device import Device
from .eventlog import Log
from .library import Library
from .looper import Looper
from .matrix import Matrix
from .note_echo import NoteEcho
from .params import Params
from .remote import Remote
from .spectrogram import Spectrogram
from .stale import Stale
from .stash import Stash
from .transport import Transport
from .ui import Ui
from .viewstate import ViewState
from .voices import Voices
from .wifi import Wifi
from .wire import Wire

__all__ = ["CurrentPreset", "Device", "Library", "Log", "Looper", "Matrix",
           "NoteEcho", "Params", "Remote", "Spectrogram", "Stale", "Stash",
           "Transport", "Ui", "ViewState", "Voices", "Wifi", "Wire"]
