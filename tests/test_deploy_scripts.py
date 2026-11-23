################################################################################
# test_deploy_scripts.py — the deploy scripts are shell, and shell lies quietly.
#
# session.sh is `#!/bin/sh`, which on Debian is DASH. A `[[ -x ... ]]` in it
# does not fail loudly: dash prints "[[: not found" to a log nobody is reading,
# the test returns non-zero, and whatever the `||` branch does happens instead.
# In this case that chose the system python3 over the venv, so the app came up,
# failed to import its Qt binding, and the panel stayed black — with the real
# reason ten lines up in .xsession-errors.
#
# There is no runtime check for this: `dash -n` parses `[[` happily, because to
# dash it is just a command name that does not exist yet.
################################################################################

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "deploy"
#: `scripts/` holds shell too, and since 2026-08-05 a GIT HOOK — which
#: has no `.sh` on it, because git looks for a file called `post-commit` and
#: nothing else. A glob on the extension would have swept right past the one
#: script here that runs on every single commit.
TOOLS = ROOT / "scripts"

# Constructs bash has and dash does not. Each has bitten somebody somewhere.
BASHISMS = {
    r"\[\[": "[[ ]] — use [ ] in a #!/bin/sh script",
    r"^\s*function\s+\w+": "`function name` — use `name()`",
    r"<<<": "here-strings",
    r"\$\{[A-Za-z_][A-Za-z0-9_]*\[[^]]*\]\}": "arrays",
    r"^\s*local\s+.*=.*\$\(": "`local x=$(...)` masks the exit status",
    r"==": "`==` inside [ ] — POSIX test uses a single =",
}


#: What a shell shebang looks like, and what a Python one does — the second
#: matters because `scripts/` is mostly Python and every one of those
#: files would fail a bashism sweep by being a different language.
SHELLS = ("sh", "bash", "dash", "zsh", "ksh")


def _is_shell(path: Path) -> bool:
    """By the SHEBANG, not by the extension. Asked of the file, so a script
    that gains or loses a suffix cannot fall out of the sweep."""
    try:
        first = path.read_text(errors="replace").splitlines()[0]
    except (OSError, IndexError):
        return False
    if not first.startswith("#!"):
        return False
    return Path(first.split()[-1]).name in SHELLS


def shell_scripts():
    found = []
    for tree in (DEPLOY, TOOLS):
        found += [p for p in tree.rglob("*")
                  if p.is_file() and not p.is_symlink() and _is_shell(p)]
    return sorted(found)


def test_there_are_scripts_to_check():
    """Non-vacuity: a glob that matches nothing passes every test below."""
    assert shell_scripts(), "no shell scripts found under deploy/ or scripts/"


def test_the_sweep_reaches_the_extensionless_GIT_HOOK():
    """The specific non-vacuity that matters. `post-commit` has no suffix —
    git requires that exact name — so the `*.sh` glob this file used until
    2026-08-05 would sweep past the one script that runs on EVERY commit and
    report a full green while never having opened it."""
    names = {p.name for p in shell_scripts()}
    for hook in ("post-commit", "post-merge"):
        assert hook in names, (
            f"the {hook} hook is not in the sweep; a suffix-based glob has "
            "come back")


@pytest.mark.parametrize("script", shell_scripts(), ids=lambda p: p.name)
def test_posix_scripts_contain_no_bashisms(script):
    lines = script.read_text().splitlines()
    if not lines or not lines[0].startswith("#!"):
        pytest.skip("no shebang")
    if "bash" in lines[0]:
        return              # declares bash, may use bash

    problems = []
    for number, line in enumerate(lines[1:], start=2):
        code = line.split("#", 1)[0]
        if not code.strip():
            continue
        for pattern, why in BASHISMS.items():
            if re.search(pattern, code):
                problems.append(f"  {script.name}:{number}: {why}\n      {line.strip()}")
    assert not problems, (
        "%s is %s and will be run by dash on Debian:\n%s"
        % (script.name, lines[0], "\n".join(problems)))


@pytest.mark.parametrize("script", shell_scripts(), ids=lambda p: p.name)
def test_every_script_parses(script):
    """Catches the errors a shell CAN see ahead of time. Not much — dash parses
    `[[` without complaint — but free."""
    import subprocess
    shell = "bash" if "bash" in script.read_text().splitlines()[0] else "sh"
    done = subprocess.run([shell, "-n", str(script)],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 0, f"{script.name} does not parse under {shell}:\n{done.stderr}"


# ── The hook and version.py have to agree, and nothing else makes them ───────

HOOK = TOOLS / "hooks" / "post-commit"
POST_MERGE = TOOLS / "hooks" / "post-merge"
VERSION_PY = TOOLS / "version.py"


def test_the_hook_and_version_py_agree_about_allow_dirty():
    """THE JOIN IS A STRING IN A SHELL SCRIPT, so nothing type-checks it.

    `post-commit` runs `version.py bump auto --allow-dirty`. If either word is
    ever renamed or dropped, argparse exits 2, the hook prints its warning and
    the commit still succeeds — because git ignores a post-commit exit code.
    The version line would simply stop advancing, and the first sign of it
    would be a deploy reporting a number nobody expected.
    """
    hook = HOOK.read_text()
    version_py = VERSION_PY.read_text()
    for word in ("--allow-dirty", "bump auto"):
        assert word in hook, f"the hook no longer passes `{word}`"
    assert "--allow-dirty" in version_py, (
        "version.py no longer offers --allow-dirty, which the post-commit "
        "hook passes on every commit to main")
    assert '"auto"' in version_py, (
        "version.py's bump no longer accepts `auto`, which is how the hook "
        "asks it to decide the level from the commit")


def test_the_hook_guards_on_the_branch():
    """`.git/hooks` is shared by every worktree, and this repository runs
    several agent worktrees at once. Without the guard they consume version
    numbers from one namespace concurrently."""
    assert 'branch" = "main"' in HOOK.read_text().replace("'", '"'), (
        "the post-commit hook no longer restricts itself to main")


def test_the_hook_can_never_lose_a_commit():
    """Every exit in it is 0. A post-commit hook's status is ignored by git,
    so this is belt and braces — but the failure it guards against is losing
    work to a version tool, which is the wrong way round."""
    lines = [line.strip() for line in HOOK.read_text().splitlines()]
    exits = [line for line in lines if line.startswith("exit ")]
    assert exits, "no explicit exits — has the hook been rewritten?"
    assert all(line == "exit 0" for line in exits), (
        f"a non-zero exit in a post-commit hook: {exits}")


def test_post_merge_delegates_to_post_commit():
    """`git merge` never runs post-commit — git runs that from `git commit`
    alone — so the 2026-09-24 merge of blocks-polish landed on main with no
    tag, and v2.19.0 was cut by hand. `post-merge` is the trigger for that
    one commit, and it must stay ONE account: it execs the TRACKED post-commit
    rather than restating the guards, so every test above covers merges too.
    The tracked path, not `.git/hooks/post-commit`: a link that was never
    installed is exactly the case a fresh clone is in."""
    text = POST_MERGE.read_text()
    assert re.search(r'^exec\s+"\$root/scripts/hooks/post-commit"',
                     text, re.MULTILINE), (
        "post-merge no longer execs the tracked post-commit hook")
    assert "bump" not in text.split("set -u", 1)[1], (
        "post-merge has grown its own bump — two accounts of one thing")


SESSION = ROOT / "deploy" / "pi" / "session.sh"
INSTALLER = ROOT / "deploy" / "pi" / "install.sh"
DEPLOY = ROOT / "scripts" / "deploy.sh"


def test_the_deploy_stages_the_derived_header_and_never_ships_the_vendor_tree():
    """The Pi has no HakenMidi.h and runs on the DERIVED tables deploy.sh
    copies into the tree before the rsync (the _version.txt precedent); a
    deploy with nothing to stage must abort, since `--delete` would strip
    the Pi's copy. `ref/` — the vendor's own tree, header included — was
    rsynced to the appliance on every deploy until 2026-09-29. The
    installer checks the tables, and the session loop backs off on exit 3
    instead of reprinting the instructions every two seconds."""
    deploy = DEPLOY.read_text()
    assert "haken-header.json" in deploy
    assert deploy.index('cp "$tables"') < deploy.index("rsync -az"), "staged BEFORE the rsync"
    assert deploy.index("exit 1") < deploy.index("rsync -az"), "the abort precedes the rsync"
    assert "--exclude 'ref'" in deploy
    assert 'check "haken header tables"' in INSTALLER.read_text()
    session = SESSION.read_text()
    assert '"$status" -eq 3' in session and "sleep 60" in session


def test_the_TCP_control_listener_is_opt_in():
    """From 2026-08-05 to 2026-09-28 session.sh passed `--control-tcp
    0.0.0.0:5510` unconditionally: every installed appliance listened on the
    LAN, and a fresh install with no token file could not start at all. The
    flag rides `OSMOSE_CONTROL_BIND`, which only `install.sh --control-bind`
    writes into the session entry — and that path makes the token too."""
    session = SESSION.read_text()
    # The `set --` lines are the command; the comment above them may quote
    # the old default as history.
    command = [line for line in session.splitlines() if line.lstrip().startswith("set --")]
    assert command, "session.sh no longer builds the command with `set --`"
    assert not any("0.0.0.0" in line for line in command), "the LAN bind is a default again"
    assert '--control-tcp "$OSMOSE_CONTROL_BIND:5510"' in session
    assert 'if [ -n "${OSMOSE_CONTROL_BIND:-}" ]' in session, (
        "the flag is passed without the variable being set")
    installer = INSTALLER.read_text()
    assert "--control-bind)" in installer
    assert "OSMOSE_CONTROL_BIND=$CONTROL_BIND" in installer
    assert "--control-token-init" in installer, (
        "asking for a listener must make the token, or the app is fatal at start")


def test_the_pi_advertises_ssh_always_and_its_control_port_only_when_listening():
    """DNS-SD (2026-11-23): `synthpi.local` and `_ssh._tcp` for anyone on the
    Pi's own network, and `_osmose-ctl._tcp` ONLY when `--control-bind` turned
    the TCP listener on — advertising a port nothing listens on is a lie the
    browser on the other end cannot detect."""
    import xml.etree.ElementTree as ET

    def service(name):
        root = ET.parse(ROOT / "deploy" / "pi" / name).getroot()
        assert root.tag == "service-group"
        svc = root.find("service")
        return svc.findtext("type"), int(svc.findtext("port"))

    assert service("avahi-ssh.service") == ("_ssh._tcp", 22)
    assert service("avahi-osmose-ctl.service") == ("_osmose-ctl._tcp", 5510)

    installer = INSTALLER.read_text()
    assert "avahi-daemon" in installer and "libnss-mdns" in installer
    assert "/etc/avahi/services/ssh.service" in installer
    ctl = installer.index("/etc/avahi/services/osmose-ctl.service")
    guard = installer.rindex('if [[ -n "$CONTROL_BIND" ]]', 0, ctl)
    assert "fi" not in installer[guard:ctl].split(), "the control service escapes its guard"
    assert "rm -f /etc/avahi/services/osmose-ctl.service" in installer, (
        "a listener turned OFF must stop being advertised")
