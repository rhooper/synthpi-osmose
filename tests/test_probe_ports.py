################################################################################
# test_probe_ports.py — A PROBE THAT NAMES NO PORT IS NOT A MEASUREMENT ABOUT
# THIS INSTRUMENT, AND A PROBE THAT LISTENS TO ONE WIRE CANNOT REPORT A SILENCE.
#
# The Osmose presents two USB MIDI ports and they are two different things, not
# two views of one instrument (`osmose/wire/ports.py`). The Haken port carries
# the configuration protocol, accepts MIDI in, and sends the keybed at a fixed
# velocity of 127; the play port carries no configuration, accepts nothing, and
# sends the keybed with real velocity. Neither is a superset of the other.
#
# So a result recorded without a port is not half a result, it is not a result.
# This project lived with exactly that for its whole life: Expressive E's MPE
# page said "Triggering a key -> Velocity" and 303 committed note-ons said 127
# every time, and the contradiction stood for months because NEITHER CLAIM NAMED
# A WIRE. Both were true, about different ports.
#
# This is a LINT and it is deliberately dumb. It asks TWO questions.
#
#   1. NAMING. Of every script under scripts/ that opens a MIDI port:
#      does it print something that mentions a port and interpolates a value?
#      That is a low bar, and it is the bar that would have caught the scripts
#      that had none.
#
#   2. LISTENING. Of every script that DRAWS A CONCLUSION and opens a MIDI
#      input: does it open the OTHER wire as well? A reply arriving on a port
#      nobody opened reads exactly like silence, so a one-port probe cannot
#      tell "it did not answer" from "it answered somewhere else" — and a
#      negative is the one result this directory produces most.
#
# QUESTION 2 IS NEW, AND IT IS HERE BECAUSE THE FILE THAT PROVOKED IT PASSED
# THIS TEST. `probe_favourite.py watch` listened on the Haken port alone,
# reported that the instrument volunteered nothing when a preset was
# favourited, and satisfied every assertion below: it named its port, it said
# why in its docstring, and the half of the rule that mattered to its own
# result was written down in prose as something that "cannot be linted". Prose
# does not fail a suite. The next single-port probe would have passed too.
#
# WHICH SCRIPTS THE RULE IS ABOUT, and why it is not a hand-picked list:
#
#   * A `probe_*` script's PRODUCT IS A CONCLUSION. That is what separates it
#     from the rest of this directory, and every conclusion here has a negative
#     branch in it — `probe_identity` is entirely a negative, `probe_relative`
#     counts silence as one of its four verdicts, `probe_partial_dump` has to
#     tell an ignored `ccTask` from an unimplemented one, and `probe_preserve`
#     reasons about a commit that acknowledges nothing. So a probe is in scope
#     the moment it opens an input, and no per-file judgement is needed.
#
#     THE SCOPE IS CAPABILITY AND NOT TODAY'S WORDING, which is the part worth
#     arguing with. A survey of this directory found `probe_preserve` genuinely
#     disciplined about silence: every absence is routed to a refusal or an
#     explicit non-conclusion, so by "does it conclude from silence TODAY?" it
#     would be exempt. It is in scope anyway, because that discipline is a
#     property of sentences somebody wrote — one edit away from a run reporting
#     "no `ccTask` 125 came back" as a finding — where the second listener is a
#     property of what the run could have SEEN. A rule keyed on prose has to be
#     re-audited on every commit; a rule keyed on the ports opened does not.
#   * A script that ONLY SENDS is out of scope by construction, because it
#     never reads the wire and cannot mistake one wire's quiet for the
#     instrument's. `probe_params.py` is the one, and its own docstring makes
#     exactly this argument at length: its negatives are ACOUSTIC.
#   * A RECORDER OR A DRIVER is out of scope because its product is a file or a
#     state change rather than a verdict — `capture_*`, `scan_*`, `sniff_*`,
#     `watch_*`, listed in NOT_A_PROBE below with their reasons. This is not an
#     exemption granted to particular files: a listening script whose name is
#     in neither category FAILS, and the author has to say which it is.
#
#     THE NEAR MISS, NAMED BECAUSE IT IS THE INTERESTING ONE.
#     `capture_corpus.py keyboard` listens to a window it did not open — a
#     person playing — on ONE port, on purpose. The four keyboard captures are
#     two ports x two modes, four separate files, and the CROSSING between them
#     is the whole finding that velocity is a property of the port. A recorder
#     answers this problem by putting the wire in the filename and running
#     twice; a probe cannot, because its answer is over by the time it exits.
#     That difference is why the rule is about verdicts and not about
#     listening.
#
# WHAT IT CANNOT SEE, stated so nobody mistakes a pass for a proof:
#
#   * whether the announcement is on the path that actually runs. A print in a
#     branch nobody reaches satisfies this and says nothing.
#   * whether it happens BEFORE the first byte goes out. Ordering is a runtime
#     property; the convention is to print from the connection's constructor,
#     which is where every script here now does it.
#   * whether the name printed is the port actually opened. Nothing static can
#     know that.
#   * whether the play wire a probe names is actually OPENED, or opened for
#     input, or ever read. What is checked is that the probe resolves the other
#     port spec, unconditionally, inside a function that opens an input — which
#     is what every conforming script here does and what no single-port script
#     does. It is a strong signal and it is not the thing itself.
#   * whether a port that could not be FOUND is reported honestly. Every
#     conforming script prints "NOT FOUND" and says the negative is weaker for
#     it; nothing here makes them.
################################################################################

import ast
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"

# Calling any of these means a wire was opened and something is about to be
# measured on it. Matched as source text rather than resolved, because these
# are standalone scripts with several MIDI backends between them (rtmidi's
# `MidiIn.open_port`, mido's `open_input`/`open_output`/`open_ioport`).
OPENERS = ("open_port(", "open_input(", "open_output(", "open_ioport(")

HOW_TO_FIX = """
    Print the port, by FULL name, from wherever it is opened — the connection
    class's __init__, so it happens before anything can be sent:

        print(f"port haken  in  : {target_in}")
        print(f"port haken  out : {target_out}   <- everything is sent here")
        print(f"port play   in  : {other_name}   (listening only)")

    ...and if only one wire is opened, say which and say why. `haken` and
    `play` are not interchangeable: see osmose/wire/ports.py. One more rule
    goes with this one and it is NOT checked here, so it is worth re-reading:

      * add a --port flag only where asking the other port is a REAL question.
        The configuration protocol exists on the Haken wire only, so for most
        of these the honest statement is "Haken-only because the thing it
        measures does not exist on the other wire" — not a flag offering a
        question the instrument does not have.
"""

HOW_TO_LISTEN = """
    Open the play port for LISTENING alongside the Haken one, in the same
    constructor, and report it. `probe_relative.py`'s `Link.__init__` is the
    smallest copy of the pattern and `probe_standard_midi.py`'s `Both` is the
    fullest:

        self.other = None
        self.other_name = OSMOSE_KEYS.match(ins)
        if self.other_name == target_in:
            # ONE NAME MATCHING BOTH SPECS is a host with a single
            # undifferentiated "Osmose" port. Opening it twice and calling one
            # copy "play" manufactures the comfort this listener removes.
            self.other_name = None
        if self.other_name:
            self.other = rtmidi.MidiIn()
            self.other.open_port(ins.index(self.other_name), name="...-play")
            self.other.ignore_types(sysex=False, timing=False,
                                    active_sense=False)

    ...then poll it wherever the Haken port is polled, print it at
    construction, and — this is the half that makes it a measurement rather
    than an open file handle — SAY WHAT IT HEARD wherever the run reports a
    silence:

        the play port carried 0 message(s) across the run
        the play port was NEVER OPENED, so 'nothing came back' is a statement
        about one wire and not about the instrument.

    A port that could not be found is not a failure. It makes the negative
    weaker, and the run has to say so rather than reading the same either way.
"""


# ── The one exemption, named, with its reason and its expiry ─────────────────
#
# AN EXEMPTION LIST IS A DEBT, so this one is written to pay itself off: the
# test below FAILS if an entry here has since been fixed, which is what stops
# it silently outliving its reason. Add to it only with a sentence somebody
# else could act on.
#
# `probe_preserve.py` genuinely does not name its wire. It is Haken-only for
# the same reason everything here is — the stream-20 preserve flags are the
# configuration protocol — and it was owned by another line of work when this
# lint was written, so it is recorded as a known gap rather than edited across
# an ownership boundary. Fixing it is one sentence in its docstring; delete the
# entry in the same commit.
#: EMPTY, AND IT PAID FOR ITSELF WITHIN THE HOUR. It held one entry —
#: `probe_preserve.py`, exempt because a different agent owned that file while
#: this lint was being written. That agent's rewrite named the wire, the two
#: landed in the same merge, and this list's own staleness check failed the
#: suite immediately rather than letting a dead exemption sit here looking like
#: a known gap. That is the whole design: an exemption that cannot notice it is
#: no longer needed becomes a permanent excuse.
NOT_YET_DOCUMENTED: dict[str, str] = {}


# ── What a script IS, and therefore whether a silence is one of its results ───
#
# NOT AN EXEMPTION LIST. Every entry is a CATEGORY with a rule of its own, and
# the test below requires that every listening script fall into one of them or
# be a probe. A new listening script called `dump_something.py` fails until
# somebody classifies it, which is the opposite of a list you can be left off.
NOT_A_PROBE: dict[str, str] = {
    "capture_": (
        "A RECORDER. Its product is a file, and the wire is part of that "
        "file's identity — `capture_corpus.py` puts the port in the FILENAME "
        "and refuses to guess it, because a trailing '1' is the Haken port on "
        "Linux and the play port on this Mac. The two-port finding about "
        "velocity was made by running it twice and comparing the files, which "
        "is a recorder's answer to the same problem."),
    "scan_": (
        "A DRIVER. Its product is 609 database rows, and its replies are "
        "configuration dumps answering recalls it sent itself on the Haken "
        "wire. An empty answer is not a result it reports — `Scanner` "
        "fingerprints the whole reply, because an empty slot answers with "
        "whatever was already loaded."),
    "sniff_": (
        "A MONITOR. It prints what arrives and concludes nothing. All three "
        "open both wires anyway, which is what a monitor should do and is not "
        "what this rule is enforcing."),
    "watch_": (
        "A MONITOR, as above — it reports what MOVED between two reads, and "
        "it too already opens both."),
    "osmose_midi_bridge.py": (
        "A BRIDGE. Its product is a live relay between a virtual CoreMIDI "
        "port and the MIDI proxy's control socket — every byte in either "
        "direction crosses unmodified, with no interpretation and no "
        "conclusion drawn from either wire's silence. Haken-only by the "
        "proxy's own first-rung scope (docs/superpowers/specs/archive/2026-08-05-"
        "midi-proxy-design.md), which is a fact about what the proxy "
        "carries and not something this script chose to skip."),
}

#: The play port's spec, as `osmose/wire/ports.py` names it. A probe that never
#: mentions this name has not looked at the other wire, whatever it prints.
PLAY_WIRE = "OSMOSE_KEYS"
HAKEN_WIRE = "OSMOSE_HAKEN"


def scripts_that_open_a_port() -> list[Path]:
    found = []
    for path in sorted(SCRIPTS.glob("*.py")):
        try:
            source = path.read_text()
        except OSError:                      # unreadable is not this test's job
            continue
        if any(opener in source for opener in OPENERS):
            found.append(path)
    return found


def naming_prints(tree: ast.AST) -> list[str]:
    """Every `print(...)` that ANNOUNCES a port and interpolates its name.

    Both halves matter. A bare `print("port")` names nothing, and an f-string
    with no literal `port` in it is not an announcement anybody can find in a
    transcript. Only `print` counts — the error text inside a `SystemExit` says
    which port could NOT be found, which is the opposite claim.

    ─── `"port" in literal` WAS TOO LOOSE, AND MEASURABLY SO ────────────────

    MEASURED 2026-08-03: all three port announcements deleted from
    `probe_identity.py` and the whole file passed, 54 tests. What kept it
    passing was that script's own RESULT NARRATION, which mentions ports
    because its results are about ports:

        'no reply on , listening on the  port.'
        'ASKED 0x on  — REPLY on the  port ( bytes):'
        'THE  PORT WAS NOT FOUND, so this negative is about'

    Every one contains `port` and interpolates something, so every one
    satisfied the old rule — and the third is the *absence* claim the docstring
    already says must not count, arriving through a different door than the
    `SystemExit` it guards against.

    THE ANNOUNCEMENT IS THE LINE THAT *LEADS* WITH THE WORD. Checked against
    all seventeen port-opening scripts, the conforming form is invariable:
    `port: {name}`, `port haken  in  : {name}`, `port {wire:<6} out : {name}`.
    A sentence that happens to contain "port" does not begin with it, and a
    heading that begins with it is not a sentence. That is the whole
    distinction and it costs one `lstrip`.
    """
    said = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"):
            continue
        literal, interpolates = "", False
        for arg in node.args:
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                literal += arg.value
            elif isinstance(arg, ast.JoinedStr):
                for piece in arg.values:
                    if isinstance(piece, ast.Constant):
                        literal += str(piece.value)
                    else:
                        interpolates = True
            else:
                interpolates = True
        if literal.lstrip().lower().startswith("port") and interpolates:
            said.append(literal.strip())
    return said


# ── Question 2: does it listen on both wires? ────────────────────────────────

def functions_that_open_an_input(tree: ast.AST) -> list[ast.AST]:
    """Every function that opens a MIDI INPUT port, by any of three backends.

    A FUNCTION AND NOT A MODULE, because the play wire has to be resolved where
    the Haken one is — in the connection's constructor, before anything is sent
    — and "somewhere in this file" is a much weaker claim than "in the function
    that opens the wire". Every conforming script here does it in one
    `Link.__init__`.

    rtmidi is matched as `MidiIn` plus `open_port` rather than by tracking the
    receiver: an input connection is constructed and then opened, and no
    function in this directory constructs one without opening it.
    """
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = ast.dump(node)
        if ("open_input" in body or "open_ioport" in body
                or ("MidiIn" in body and "open_port" in body)):
            found.append(node)
    return found


def opens_an_input(source: str) -> bool:
    """Does this script read the wire at all?

    A script that only SENDS cannot mistake one wire's quiet for the
    instrument's, so it is out of scope before any judgement is made about what
    it concludes. `probe_params.py` is the one, and it says so itself.
    """
    if "open_input(" in source or "open_ioport(" in source:
        return True
    return "MidiIn(" in source and "open_port(" in source


def chosen_instead_of_the_other_wire(tree: ast.AST) -> set[int]:
    """Uses of the play spec that are an ALTERNATIVE to the Haken one.

    THE ONE DISTINCTION THAT DOES ALL THE WORK HERE. `probe_identity.py` names
    both wires and listens to ONE:

        spec = OSMOSE_HAKEN if args.port == "haken" else OSMOSE_KEYS

    That is a CHOICE of wire, and a run of it hears one. `probe_relative.py`
    names both and opens both, unconditionally, and a run of it hears two. Both
    files mention `OSMOSE_KEYS`, so mentioning it is not the question — being
    able to reach it WITHOUT giving up the other one is.

    Both branch forms count, statement and expression, because the same choice
    is written either way.
    """
    alternatives: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.IfExp):
            branches = [[node.body], [node.orelse]]
        elif isinstance(node, ast.If):
            branches = [node.body, node.orelse]
        else:
            continue
        named = []
        for branch in branches:
            names: set[str] = set()
            for statement in branch:
                names |= {n.id for n in ast.walk(statement)
                          if isinstance(n, ast.Name)}
            named.append(names)
        if not (any(PLAY_WIRE in n for n in named)
                and any(HAKEN_WIRE in n for n in named)):
            continue
        for branch in branches:
            for statement in branch:
                alternatives |= {id(n) for n in ast.walk(statement)
                                 if isinstance(n, ast.Name) and n.id == PLAY_WIRE}
    return alternatives


def listens_on_both_wires(tree: ast.AST) -> bool:
    """Is the play wire resolved, unconditionally, where an input is opened?"""
    alternatives = chosen_instead_of_the_other_wire(tree)
    for function in functions_that_open_an_input(tree):
        for node in ast.walk(function):
            if (isinstance(node, ast.Name) and node.id == PLAY_WIRE
                    and isinstance(node.ctx, ast.Load)
                    and id(node) not in alternatives):
                return True
    return False


def probes_that_listen() -> list[Path]:
    """The scripts this rule is about: they conclude, and they read the wire."""
    return [path for path in scripts_that_open_a_port()
            if path.name.startswith("probe_") and opens_an_input(path.read_text())]


def test_there_are_port_opening_scripts_to_check():
    """Non-vacuity: a glob that matches nothing passes every test below.

    The suite has been bitten by this shape before — `gen_hues.py --check` was
    "the proof" for months with nothing running it.
    """
    found = scripts_that_open_a_port()
    assert found, (
        f"no script under {SCRIPTS} opens a MIDI port, which is either a moved "
        f"directory or a renamed API. If the openers changed, update OPENERS; "
        f"this test is worth nothing while it matches nothing.")


def test_the_lint_can_actually_fail():
    """A lint nobody has seen fail is a lint nobody knows the shape of.

    Four cases, and the last two are the ones worth pinning: the error text
    inside a `SystemExit` names the port that could NOT be found, which is the
    opposite claim from an announcement — and a bare literal names nothing at
    all however much it says the word.
    """
    def said(source: str) -> list[str]:
        return naming_prints(ast.parse(source))

    assert said('print(f"port haken in : {target}")')
    assert said('print("port haken in :", target)')
    assert not said('raise SystemExit(f"no Osmose Haken port: {names}")')
    assert not said('print("port")')
    # ...and something that interpolates but never says which KIND of thing:
    assert not said('print(f"opened {target}")')


@pytest.mark.parametrize("script", scripts_that_open_a_port(),
                         ids=lambda p: p.name)
def test_a_script_that_opens_a_midi_port_says_which(script):
    said = naming_prints(ast.parse(script.read_text()))
    assert said, (
        f"\n{script.name} opens a MIDI port and never prints which one.\n\n"
        f"    A PROBE THAT NAMES NO PORT IS NOT A MEASUREMENT ABOUT THIS\n"
        f"    INSTRUMENT. The Osmose has two and they carry different things,\n"
        f"    so a transcript without a port name cannot be read back later —\n"
        f"    and this is how the velocity contradiction survived for the life\n"
        f"    of this project.\n"
        f"{HOW_TO_FIX}")


@pytest.mark.parametrize("script", scripts_that_open_a_port(),
                         ids=lambda p: p.name)
def test_a_script_that_opens_a_midi_port_says_so_in_its_docstring(script):
    """The transcript says WHICH; the docstring has to say WHY.

    A run that prints `port: Osmose Port 2` tells the reader what happened. It
    does not tell the next author whether the other wire was left out because
    the protocol is not on it, because nobody thought about it, or because it
    was tried and answered nothing — and those want three different next steps.
    """
    doc = ast.get_docstring(ast.parse(script.read_text())) or ""
    lowered = doc.lower()
    states_it = "port" in lowered and ("haken" in lowered or "play" in lowered)

    if script.name in NOT_YET_DOCUMENTED:
        # THE EXEMPTION PAYS ITSELF OFF. A file listed here that has since been
        # fixed fails, so the list cannot quietly outlive its own reason.
        assert not states_it, (
            f"\n{script.name} DOES name its port in the docstring now, and is "
            f"still listed in NOT_YET_DOCUMENTED as though it did not.\n\n"
            f"    Delete the entry. Its stated reason was:\n"
            f"      {NOT_YET_DOCUMENTED[script.name]}\n")
        pytest.xfail(NOT_YET_DOCUMENTED[script.name])

    assert states_it, (
        f"\n{script.name} opens a MIDI port and its module docstring never "
        f"names one.\n\n"
        f"    Say which wire it uses and WHY — 'Haken-only, because the\n"
        f"    configuration protocol does not exist on the other wire' is the\n"
        f"    usual answer, and it is a different statement from 'nobody has\n"
        f"    tried the other one'. If it listens on both, say that too, and\n"
        f"    if it deliberately does not, say why not.\n"
        f"{HOW_TO_FIX}")


# ══ Question 2: a probe that can report a silence hears both wires ═══════════

def test_there_are_listening_probes_to_check():
    """Non-vacuity, again, and it is not the same glob as the one above.

    The first test's glob is "opens a port"; this one's is "opens an INPUT and
    concludes". A rename of the openers, of the `probe_` convention, or of the
    directory would leave this passing over nothing — which is how
    `gen_hues.py --check` was the proof of the colour tables for months while
    nothing ran it.
    """
    found = probes_that_listen()
    assert len(found) >= 5, (
        f"only {len(found)} probe(s) under {SCRIPTS} open a MIDI input. There "
        f"were ten when this was written, and a rule that matches almost "
        f"nothing is not enforcing anything: check `opens_an_input` against "
        f"whatever the MIDI backend is called now.")


def test_the_both_wires_check_can_actually_fail():
    """The four shapes, because the middle two are the whole point.

    A lint nobody has seen fail is a lint nobody knows the shape of — and this
    one distinguishes two files that both `import OSMOSE_KEYS` and both name it
    in the constructor. If that distinction ever silently collapses, every
    single-port probe passes again.
    """
    def listens(source: str) -> bool:
        return listens_on_both_wires(ast.parse(source))

    both = """
def __init__(self):
    self.inp = rtmidi.MidiIn()
    self.inp.open_port(ins.index(OSMOSE_HAKEN.match(ins)))
    self.other_name = OSMOSE_KEYS.match(ins)
    if self.other_name:
        self.other = rtmidi.MidiIn()
        self.other.open_port(ins.index(self.other_name))
"""
    one_of_two = """
def __init__(self, which):
    spec = OSMOSE_HAKEN if which == "haken" else OSMOSE_KEYS
    self.inp = rtmidi.MidiIn()
    self.inp.open_port(ins.index(spec.match(ins)))
"""
    one_of_two_as_a_statement = """
def __init__(self, which):
    if which == "haken":
        spec = OSMOSE_HAKEN
    else:
        spec = OSMOSE_KEYS
    self.inp = rtmidi.MidiIn()
    self.inp.open_port(ins.index(spec.match(ins)))
"""
    haken_alone = """
def __init__(self):
    self.inp = rtmidi.MidiIn()
    self.inp.open_port(ins.index(OSMOSE_HAKEN.match(ins)))
"""
    elsewhere_in_the_file = """
def __init__(self):
    self.inp = rtmidi.MidiIn()
    self.inp.open_port(ins.index(OSMOSE_HAKEN.match(ins)))

def report():
    print(f"the play port ({OSMOSE_KEYS}) was not opened")
"""
    # mido's spelling, which resolves no MidiIn at all:
    with_mido = """
def __init__(self):
    self.inp = mido.open_input(OSMOSE_HAKEN.match(names_in))
    self.other = mido.open_input(OSMOSE_KEYS.match(names_in))
"""
    assert listens(both)
    assert listens(with_mido)
    assert not listens(one_of_two)
    assert not listens(one_of_two_as_a_statement)
    assert not listens(haken_alone)
    # ...and NAMING the other wire in a report is not opening it. This is the
    # shape a probe takes when somebody fixes the transcript and not the
    # measurement, and it must not pass.
    assert not listens(elsewhere_in_the_file)


@pytest.mark.parametrize("script", probes_that_listen(), ids=lambda p: p.name)
def test_a_probe_that_listens_listens_on_BOTH_wires(script):
    """A PROBE'S ANSWER INCLUDES ITS SILENCES, so it needs both wires open.

    `probe_favourite.py watch` is why this exists. It reported that the Osmose
    volunteered nothing when a preset was favourited on its front panel, having
    opened the Haken port alone — and a reply on a port nobody opened reads
    exactly like silence, so the strongest thing that run could have said was
    "nothing arrived on the one wire we were listening to".

    The two ports are not two views of one instrument. Measured, four captures
    on 2026-08-02: the Haken wire sends the keybed at a fixed velocity of 127
    and carries `ccFracXYZ`; the play wire sends real velocity and no fraction
    at all. NEITHER IS A SUPERSET OF THE OTHER, so there is no wire on which
    listening is sufficient.
    """
    assert listens_on_both_wires(ast.parse(script.read_text())), (
        f"\n{script.name} opens a MIDI input and resolves only the Haken "
        f"wire.\n\n"
        f"    A PROBE'S PRODUCT IS A CONCLUSION, and every conclusion in this\n"
        f"    directory has a negative branch in it. On one wire a negative\n"
        f"    cannot be told from a reply that went to the other — and the two\n"
        f"    wires are measured to carry different things.\n\n"
        f"    If this probe genuinely cannot report a silence, it is not a\n"
        f"    probe by this file's definition and the honest fix is to say so\n"
        f"    in NOT_A_PROBE with a reason — not to add a name to a list.\n"
        f"{HOW_TO_LISTEN}")


@pytest.mark.parametrize(
    "script", [p for p in scripts_that_open_a_port()
               if opens_an_input(p.read_text()) and not p.name.startswith("probe_")],
    ids=lambda p: p.name)
def test_a_listening_script_that_is_not_a_probe_says_what_it_is(script):
    """THE RULE HAS TO SAY WHAT IS OUTSIDE IT, or it is a list you can be left off.

    The check above is scoped by the `probe_` prefix, which is a real
    convention in this directory and is also one rename away from being a way
    out of it. So every OTHER script that reads the wire has to fall into a
    named category with a stated reason — and a new one falls into none, fails
    here, and gets classified by whoever wrote it.

    That is deliberately a different mechanism from `NOT_YET_DOCUMENTED`. That
    list is a DEBT and pays itself off by failing when an entry is fixed; this
    is a TAXONOMY and pays for itself by having nowhere to put a script nobody
    has thought about.
    """
    category = next((prefix for prefix in NOT_A_PROBE
                     if script.name.startswith(prefix)), None)
    assert category, (
        f"\n{script.name} reads the wire and is not a `probe_`, so nothing "
        f"here knows whether a silence is one of its results.\n\n"
        f"    Say which it is:\n\n"
        f"      * it CONCLUDES — rename it `probe_*.py` and open both wires;\n"
        f"        the check above then applies to it and its negatives mean\n"
        f"        something.\n"
        f"      * it RECORDS or DRIVES — its product is a file or a state\n"
        f"        change, absence is the operator's to interpret, and it\n"
        f"        belongs in NOT_A_PROBE with a sentence saying so. The\n"
        f"        existing entries are the model: `capture_*` puts the wire in\n"
        f"        the FILENAME, which is a recorder's answer to this same\n"
        f"        problem.\n"
        f"{HOW_TO_LISTEN}")
