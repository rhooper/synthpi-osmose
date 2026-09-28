################################################################################
# test_log.py — what the surface says, and that it can still be heard.
#
# The app is the whole X session on the Pi, so everything here ends up in
# ~/.xsession-errors and that file is the only account of what happened. Two of
# these tests are about the log being AUDIBLE rather than about its content,
# because the failure mode of a logging change is silence — and silence looks
# exactly like a quiet afternoon.
################################################################################

import logging

import pytest

from osmose import log as applog


@pytest.fixture(autouse=True)
def _restore_levels():
    """Levels are process-wide. A test that raises one must put it back, or the
    next test is asserting against a configuration it never asked for."""
    names = (applog.ROOT, applog.ROOT + ".midi",
             "%s.%s" % (applog.ROOT, applog.WIRE))
    before = [logging.getLogger(n).level for n in names]
    yield
    for name, level in zip(names, before):
        logging.getLogger(name).setLevel(level)


def test_a_record_reaches_stderr(capsys):
    """The property everything else here depends on.

    It is also the one that a `logging.StreamHandler` would break: that
    resolves `sys.stderr` once, when it is constructed, and pytest's capsys
    swaps the stream afterwards — so every assertion in this file would see an
    empty capture and pass for the wrong reason. `_StderrHandler` looks the
    stream up per record, which is why this test can exist at all.
    """
    applog.setup("info")
    applog.logger("midi").info("opened %s", "/dev/ttyUSB0")
    assert "opened /dev/ttyUSB0" in capsys.readouterr().err


def test_a_record_carries_a_time_a_level_and_a_tag(capsys):
    """The whole reason for the change. The prints this replaced said WHAT
    happened in a system that runs for days without ever saying WHEN."""
    applog.setup("info")
    applog.logger("scan").warning("not starting: no device")
    line = capsys.readouterr().err.strip()

    stamp, level, tag = line.split()[0], line.split()[1], line.split()[2]
    assert stamp.count(":") == 2 and "." in stamp, \
        "no time of day on the record: %r" % line
    assert level == "WARN", "level is missing or unshortened: %r" % line
    assert tag == "[scan]", "the subsystem tag is missing: %r" % line


def test_nothing_is_written_twice(capsys):
    """setup() is called by main(), by logger() on first use, and by any test
    that wants a level — so an extra handler per call would double every line
    in .xsession-errors and nobody would notice until it was full."""
    applog.setup("info")
    applog.setup("info")
    applog.setup("debug")
    applog.logger("ui").info("just the once")
    assert capsys.readouterr().err.count("just the once") == 1


def test_the_other_copy_of_this_module_cannot_double_every_line(capsys):
    """ONE LOGGER TREE, TWO COPIES OF THE MODULE THAT CONFIGURES IT.

    `osmose_ui/log.py` and `osmose/log.py` both name their tree "osmose" — the
    v1 one because it always did, this one because it is now the package's own
    name — and each used a module-global to make `setup()` idempotent. A global
    cannot see the other copy, so importing both put TWO handlers on
    `logging.getLogger("osmose")` and wrote every record twice. It lasted for as
    long as anyone would look at `.xsession-errors` and not notice.

    The other copy is stood in for here rather than imported, so this holds
    whether or not v1 is in the run — and at cutover it becomes a test that the
    de-duplication is harmless rather than one that has to be deleted. It is
    matched BY CLASS NAME: the two are distinct classes with identical
    behaviour, so `isinstance` says no and the eye says yes.
    """
    class _StderrHandler(logging.Handler):        # the v1 copy, near enough
        def emit(self, record):
            import sys
            sys.stderr.write(self.format(record) + "\n")

    root = logging.getLogger(applog.ROOT)
    intruder = _StderrHandler()
    root.addHandler(intruder)
    try:
        applog.setup("info")
        applog.logger("midi").info("just the once")
        assert capsys.readouterr().err.count("just the once") == 1
        assert len([h for h in root.handlers
                    if type(h).__name__ == "_StderrHandler"]) == 1
    finally:
        root.removeHandler(intruder)
        applog.setup("info")


def test_a_level_actually_filters(capsys):
    applog.setup("warning")
    log = applog.logger("presets")
    log.info("routine")
    log.error("cannot open the database")
    said = capsys.readouterr().err
    assert "routine" not in said, "info survived a warning level"
    assert "cannot open the database" in said, "the error was filtered out too"


def test_the_environment_sets_the_level(monkeypatch, capsys):
    """`--log` alone is unreachable on the Pi: deploy/pi/session.sh bakes in the
    command line, so turning the volume up would mean editing a shell script on
    a machine with no keyboard."""
    monkeypatch.setenv(applog.ENV_VAR, "error")
    applog.setup()
    applog.logger("midi").warning("a warning nobody asked for")
    assert "nobody asked for" not in capsys.readouterr().err


def test_verbose_midi_raises_only_the_wire_log(capsys):
    """It used to be a constructor argument threaded through two classes. It is
    a log level, and it must not turn everything else to debug as well."""
    applog.setup("info")
    applog.set_verbose_midi()
    applog.logger(applog.WIRE).debug("cc ch1 #12 = 96")
    applog.logger("scan").debug("a scan detail nobody asked for")
    said = capsys.readouterr().err
    assert "cc ch1 #12 = 96" in said, "--verbose-midi did not reach the wire log"
    assert "nobody asked for" not in said, \
        "--verbose-midi turned the whole app to debug"


def test_debug_does_not_drag_the_wire_trace_in_with_it(capsys):
    """The two are different questions and one buries the other.

    A config dump is ~620 messages. `--log debug`, asked in order to find out
    why the panel lagged behind a preset change, would otherwise answer with six
    hundred lines of MIDI around eight lines of reasoning — which is the same as
    not answering.
    """
    applog.setup("debug")
    applog.logger("midi").debug("dump: 620 messages, streams [0, 1, 20]")
    applog.logger(applog.WIRE).debug("cc   ch1  #12  = 96   macro_1")
    said = capsys.readouterr().err
    assert "620 messages" in said, "--log debug did not reach the midi log"
    assert "macro_1" not in said, \
        "--log debug turned on the per-message wire trace and buried itself"


def test_verbose_midi_survives_a_later_setup(capsys):
    """app.py calls setup() and THEN set_verbose_midi(); anything that calls
    setup() again — a test, a re-exec — must not silently undo the flag."""
    applog.setup("info")
    applog.set_verbose_midi()
    applog.setup("info")
    applog.logger(applog.WIRE).debug("still tracing")
    assert "still tracing" not in capsys.readouterr().err, \
        "this documents the ORDER setup() and set_verbose_midi() must be called in"


def test_a_logger_works_without_anyone_calling_setup(capsys):
    """Deliberate, and rude in a library: `osmose` is one application, and
    the failure this avoids is the one the trap list is made of — an entry
    point that forgot to configure logging and therefore said nothing at all."""
    applog.setup("info")          # whatever ran before us may have left a level
    fresh = logging.getLogger(applog.ROOT + ".brandnew")
    fresh.info("audible without ceremony")
    assert "audible without ceremony" in capsys.readouterr().err


def test_the_app_log_does_not_escape_to_the_root_logger(capsys):
    """`propagate` off. Alembic configures the root logger when it is run from
    a shell, and a propagating record would then be printed a second time."""
    assert logging.getLogger(applog.ROOT).propagate is False


################################################################################
# The ring — the panel's own copy of what stderr was told
#
# The appliance has no other channel: ~/.xsession-errors is truncated per
# session, /dev/fb0 is a stale console leftover, and there is no way to
# screenshot the running panel over ssh. The ring is what the INFO view's log
# viewer and the header's fault flash read, so "a record reaches the ring" is
# the property both of them stand on.
################################################################################

def test_a_record_reaches_the_ring_as_well_as_stderr(capsys):
    """One record, two accounts — the durable one (stderr) and the visible one
    (the ring) — and they must not be alternatives."""
    applog.setup("info")
    applog.logger("midi").info("ring check %s", "alpha")
    assert "ring check alpha" in capsys.readouterr().err
    mine = [ln for ln in applog.ring().lines() if ln.text == "ring check alpha"]
    assert len(mine) == 1, "the record did not reach the ring exactly once"
    line = mine[0]
    assert line.level == "INFO" and line.tag == "midi" and not line.fault
    assert line.time.count(":") == 2 and "." in line.time


def test_the_ring_is_bounded_at_RING_LINES():
    """1,000 is the owner's figure, and the bound is what makes the ring safe
    to leave running for weeks — an unbounded list on a 1 GB Pi is a leak with
    a delay on it."""
    applog.setup("info")
    log = applog.logger("ui")
    for i in range(applog.RING_LINES + 50):
        log.info("bound check %d", i)
    lines = applog.ring().lines()
    assert len(lines) == applog.RING_LINES
    texts = [ln.text for ln in lines]
    assert "bound check 0" not in texts, "the oldest line was not evicted"
    assert "bound check %d" % (applog.RING_LINES + 49) in texts


def test_a_traceback_is_several_lines_of_one_record():
    """The viewer orders RECORDS newest-first but must keep a traceback's own
    lines in reading order — so every line of one record shares a `rec` and
    only the first wears `first`."""
    applog.setup("info")
    try:
        raise ValueError("deliberate, for the ring")
    except ValueError:
        applog.logger("ui").error("handler blew up", exc_info=True)
    mine = [ln for ln in applog.ring().lines()
            if "handler blew up" in ln.text or "deliberate, for the ring" in ln.text]
    assert len(mine) >= 2, "the traceback did not arrive as lines"
    recs = {ln.rec for ln in mine}
    assert len(recs) == 1, "one record fragmented into several rec ids"
    rec = recs.pop()
    block = [ln for ln in applog.ring().lines() if ln.rec == rec]
    assert block[0].first and "handler blew up" in block[0].text
    assert all(not ln.first for ln in block[1:])
    assert all(ln.fault for ln in block), "an ERROR record must be a fault"
    seqs = [ln.seq for ln in block]
    assert seqs == sorted(seqs), "the block's lines are out of order"


def test_what_counts_as_a_fault_and_what_does_not():
    """ERROR+ always; below that only a MARKED record — the Qt bridge's QML
    warnings. A plain WARNING is an operational condition, not an exception,
    and must not flash the header."""
    applog.setup("info")
    log = applog.logger("scan")
    log.warning("just a condition")
    log.warning("a QML binding threw", extra={"fault": True})
    log.error("a real fault")
    by_text = {ln.text: ln for ln in applog.ring().lines()}
    assert by_text["just a condition"].fault is False
    assert by_text["a QML binding threw"].fault is True
    assert by_text["a real fault"].fault is True


def test_since_answers_only_what_is_new():
    """The poll's whole economy: a reader keeps the last seq it saw and pays
    only for what arrived after it."""
    applog.setup("info")
    log = applog.logger("presets")
    log.info("old news")
    mark = applog.ring().lines()[-1].seq
    log.info("fresh one")
    log.info("fresh two")
    fresh = applog.ring().since(mark)
    assert [ln.text for ln in fresh] == ["fresh one", "fresh two"]
    assert applog.ring().since(fresh[-1].seq) == []


def test_an_uncaught_exception_reaches_the_ring():
    """The excepthook is what turns a crash into a line the panel can show.
    Driven by calling the installed hook directly — raising for real would
    take the test process with it."""
    import sys
    previous_sys = sys.excepthook
    import threading
    previous_thread = threading.excepthook
    applog.setup("info")
    try:
        applog.install_excepthook()
        assert sys.excepthook is not previous_sys, "nothing was installed"
        try:
            raise RuntimeError("the appliance would have died here")
        except RuntimeError:
            sys.excepthook(*sys.exc_info())
        mine = [ln for ln in applog.ring().lines()
                if "the appliance would have died here" in ln.text]
        assert mine, "the crash never reached the ring"
        assert all(ln.fault for ln in mine)
        assert mine[0].tag == "fault"
        assert any("RuntimeError" in ln.text for ln in mine), \
            "the traceback's own account is missing"
    finally:
        sys.excepthook = previous_sys
        threading.excepthook = previous_thread


def test_a_keyboard_interrupt_is_not_a_fault():
    """A ^C at a development shell is a request. Flashing FAULT for it would
    teach the flash to be ignored."""
    import sys
    previous = sys.excepthook
    applog.setup("info")
    try:
        applog.install_excepthook()
        before = len([ln for ln in applog.ring().lines() if ln.fault])
        try:
            raise KeyboardInterrupt()
        except KeyboardInterrupt:
            sys.excepthook(*sys.exc_info())
        after = len([ln for ln in applog.ring().lines() if ln.fault])
        assert after == before, "^C was filed as a fault"
    finally:
        sys.excepthook = previous


################################################################################
# The version is `git describe`, and only VERSION tags may move it
################################################################################

def test_a_tag_that_is_not_a_version_does_not_become_one():
    """`v1-final` marks the commit before v1 was deleted. It is a rollback
    point, not a release — and `--match v[0-9]*` matched it, so every build
    reported `1-final+4.g427495f` the moment it was created.

    Asserted on the PATTERN rather than by making a tag, because a test that
    tagged the repository would be a test that changed it.
    """
    import re
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1]
              / "osmose" / "version.py").read_text()
    match = re.search(r'"--match",\s*"([^"]+)"', source)
    assert match, "version.py no longer constrains which tags describe it"
    pattern = match.group(1)

    import fnmatch
    assert fnmatch.fnmatch("v2.0.0a2", pattern), "a real version no longer matches"
    assert fnmatch.fnmatch("v1.0.0", pattern)
    assert not fnmatch.fnmatch("v1-final", pattern), \
        f"{pattern!r} matches the rollback tag, which is not a version"


def test_nothing_imports_from___future__():
    """PEP 649 (3.14) defers annotations, so the import has nothing left to do.

    Asserted as a sweep rather than as a count, because the failure it prevents
    is somebody adding one back out of habit and everyone after them copying
    the file that has it.

    PARSED, NOT GREPPED. Three files in this repo discuss `from __future__
    import annotations` in prose — including this one — and a substring search
    fails on all three while finding no actual import. A test that cannot tell
    a statement from a sentence about the statement is a test nobody will
    trust the second time it fires.
    """
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    guilty = []
    for d in ("osmose", "tests", "scripts"):
        for f in (root / d).rglob("*.py"):
            tree = ast.parse(f.read_text(), filename=str(f))
            if any(isinstance(n, ast.ImportFrom) and n.module == "__future__"
                   for n in ast.walk(tree)):
                guilty.append(str(f.relative_to(root)))
    assert not guilty, (
        "%d file(s) still import from __future__:\n  %s"
        % (len(guilty), "\n  ".join(guilty)))


def test_the_python_floor_is_the_one_the_annotations_need():
    """3.14, because a forward reference is unquoted in `store/presets.py`.

    `RecordResult.row: Row | None` names a class defined BELOW it. Without the
    future import that is only legal under PEP 649, so a floor of 3.13 would
    be a NameError at import on a machine that honoured it — and the floor is
    the only thing that says so.
    """
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    floor = re.search(r'requires-python\s*=\s*"([^"]+)"', text)
    assert floor and floor.group(1) == ">=3.14", (
        f"requires-python is {floor.group(1) if floor else 'missing'}; the "
        "unquoted forward reference in store/presets.py needs PEP 649")
