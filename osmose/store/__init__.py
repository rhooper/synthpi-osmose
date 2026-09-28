"""The preset database, and the history of its schema.

May import osmose.log and NOTHING else of ours — not core, not wire. The store
is the one thing here that outlives a process and has already been destroyed
twice; keeping it at the bottom of the stack is what stops a change to the
device model being able to reach it.
"""
