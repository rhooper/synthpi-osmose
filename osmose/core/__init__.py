"""The device model: what the instrument is holding, and what that means.

May import osmose.wire, osmose.store, osmose.params and osmose.log. May not
import Qt — everything here takes its clock and its I/O as arguments, which is
what makes a three-minute idle threshold testable in microseconds.
"""
