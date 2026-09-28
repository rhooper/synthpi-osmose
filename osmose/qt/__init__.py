"""The Qt shell — the only layer in this package allowed to know Qt exists.

`osmose/qt/` may reach `osmose.core`, `osmose.store`, `osmose.params` and Qt,
and nothing else. In particular it may not import a single line of v1 Python:
A8 drives v1's *QML* by file path, which is a read of a data file rather than a
dependency, so deleting `osmose_ui/` at cutover stays a deletion.
"""
