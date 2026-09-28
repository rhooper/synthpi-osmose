#!/bin/sh
# recover_syncthing_git.sh — put back a .git/objects/ that Syncthing stranded.
#
# WHAT IT FIXES. Syncthing writes every incoming file to a temporary name —
# `.syncthing.<original name>.tmp`, read-only — and renames it into place when
# the transfer completes. If it is killed, loses the peer, or hits a conflict
# part-way through `.git/objects/`, the temporaries are left behind and the
# real files never appear. Git then cannot find a single object:
#
#     $ git log
#     fatal: bad object HEAD
#     $ git status
#     fatal: bad object HEAD
#
# ...which is indistinguishable, from the message alone, from a corrupt repo, a
# detached HEAD pointing at nothing, or a botched rebase. It is none of those:
# the objects are all present and intact, under names git does not look for.
# Found 2026-09-18 on synthpi-osmose, where 993 loose objects and all five pack
# files had been stranded since 2026-08-13 and every pack still passed
# `git verify-pack`.
#
# Found AGAIN 2026-09-23 on the same repo: the Sep 18 rsync repair brought the
# objects back and left every temporary in place, so `git fsck` was still red —
# 988 `bad sha1 file` lines and a commit-graph naming a commit only a temporary
# held — on a repository whose every ref was complete. Once this has restored
# what is worth restoring, DELETE the temporaries:
#
#     find .git -name '.syncthing.*.tmp' -type f -delete
#
# ...and rewrite the commit-graph before any gc, so the chain stops naming a
# commit that the gc is about to prune:
#
#     git commit-graph write --reachable --split=replace
#
# WHERE THE IGNORE RULE LIVES. Syncthing reads `.stignore` at the FOLDER ROOT
# only. On the owner's machines that root is `~/Devel`, and `~/Devel/.stignore`
# has ignored `.git` and `.worktrees` since 2026-08-13 — so a repo with no
# `.stignore` of its own is NOT a repo with no rule. Look there, or ask the
# local API (`/rest/db/file?folder=<id>&file=synth/synthpi-osmose/.git` answers
# `ignored: true`), before concluding the cause is still live; the 2026-09-23
# pass concluded exactly that, wrongly. The file is per-device and Syncthing
# never syncs it, so each peer needs its own copy.
#
# NOT EVERY TEMPORARY HOLDS ANYTHING. The 988 this found under `.git/objects/`
# were all intact (each decompressed and hashed to its own name, checked one by
# one), but the ones Syncthing had left under `refs/heads/` and
# `logs/refs/heads/` were 41 and ~300 bytes of NUL — pre-allocated, never
# filled. A NUL ref copied into place is a `badRefContent` error, not a branch.
# This script never looks outside `objects/`, which is the right scope; do not
# widen it.
#
# WHAT IT DOES. Copies — never moves — each `.syncthing.NAME.tmp` under
# `.git/objects/` to `NAME` beside it, skipping any whose target already
# exists. Copying is the whole safety story: the temporaries stay exactly where
# they were, so the repository can be put back to the state it was found in by
# deleting what this wrote and nothing else. It refuses to overwrite, so a
# half-recovered repository is safe to re-run over.
#
# It does NOT touch the working tree. Files Syncthing stranded outside
# `.git/objects/` are a separate question and are only reported.
#
# USAGE
#     scripts/recover_syncthing_git.sh            # report only
#     scripts/recover_syncthing_git.sh --write    # do it
#     scripts/recover_syncthing_git.sh --write /path/to/repo
#
# AFTERWARDS, always: `git fsck --connectivity-only`, then `git status`. A repo
# this has fixed will also show every file Syncthing has not yet delivered as
# DELETED — that is a true report of the working tree, not damage this caused,
# and `git checkout -- <path>` is what puts those back now that the objects are
# reachable again.

set -eu

write=0
repo=.
for arg in "$@"; do
    case "$arg" in
        --write) write=1 ;;
        -*) echo "unknown option: $arg" >&2; exit 2 ;;
        *)  repo=$arg ;;
    esac
done

gitdir=$(cd "$repo" && git rev-parse --git-common-dir 2>/dev/null || true)
# `rev-parse` answers even on a repo whose objects are all missing — it reads
# the layout, not the contents — but it answers RELATIVE to the repo, so this
# has to be resolved from there and not from wherever this was invoked.
#
# `>/dev/null` ON THE `cd`, WHICH IS NOT DECORATION: with CDPATH set — it is,
# in this owner's shell — `cd` to a relative directory ECHOES the directory it
# landed in, and that line lands in the command substitution ahead of `pwd`.
# `$gitdir` then holds two lines, every path built on it is nonsense, and the
# error message prints the first line only, so it reads as a repo with no
# object store rather than as a shell setting.
case "${gitdir:-}" in
    "")  echo "not a git repository: $repo" >&2; exit 2 ;;
    /*)  ;;
    *)   gitdir=$(cd -- "$repo" >/dev/null && cd -- "$gitdir" >/dev/null && pwd) ;;
esac

objects=$gitdir/objects
[ -d "$objects" ] || { echo "no object store at $objects" >&2; exit 2; }

found=0
restored=0
skipped=0

# -print0/-d are not in POSIX sh's vocabulary and object paths cannot contain a
# newline (they are hex, or `pack-<sha>.<ext>`), so a plain read is honest here.
find "$objects" -name '.syncthing.*.tmp' -type f | while read -r tmp; do
    dir=$(dirname "$tmp")
    base=$(basename "$tmp")
    name=${base#.syncthing.}
    name=${name%.tmp}
    target=$dir/$name
    found=$((found + 1))
    if [ -e "$target" ]; then
        skipped=$((skipped + 1))
        echo "skip    ${target#"$gitdir"/} (already there)"
        continue
    fi
    if [ "$write" -eq 1 ]; then
        cp -p "$tmp" "$target"
        chmod 444 "$target"
        restored=$((restored + 1))
        echo "restore ${target#"$gitdir"/}"
    else
        echo "would   ${target#"$gitdir"/}"
    fi
done

# The loop above runs in a subshell of the pipe, so its counters do not survive
# it — count again rather than report a zero that is a shell detail.
#
# AND COUNT WHAT IS MISSING, NOT WHAT IS STRANDED. The temporaries are COPIED,
# so they are all still there after a successful run: a tally of `.tmp` files
# would read as "nothing was fixed" on the run that fixed everything.
missing=$(find "$objects" -name '.syncthing.*.tmp' -type f | while read -r tmp; do
    name=$(basename "$tmp"); name=${name#.syncthing.}; name=${name%.tmp}
    [ -e "$(dirname "$tmp")/$name" ] || echo x
done | wc -l | tr -d ' ')
echo
echo "objects still missing their real name: $missing"
if [ "$write" -eq 1 ]; then
    echo "now run:  git -C ${repo} fsck --connectivity-only && git -C ${repo} status"
elif [ "$missing" != "0" ]; then
    echo "nothing written — pass --write to restore them"
fi

outside=$(cd "$repo" && find . -name '*.sync-conflict-*' -not -path './.git/*' \
          2>/dev/null | wc -l | tr -d ' ')
[ "$outside" = "0" ] || echo "note: $outside Syncthing CONFLICT file(s) in the working tree, untouched"
