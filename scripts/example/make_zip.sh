#!/bin/sh
# make_zip.sh — bundle the ELK blocks example as a standalone zip.
#
# PURPOSE
#   Hand `elk_blocks_example.py` to somebody outside this repository. The
#   bundle is the demo, the two modules it borrows (`blocks_draw.py` measures
#   and `elk_bridge.py` lays out — both stdlib only), and `vendor/`, which is
#   elkjs plus the node bridge that drives it. Python 3 and node 18+ are the
#   only requirements; nothing is fetched.
#
#   The demo inserts BOTH its own directory and its parent on `sys.path`, so
#   the same file runs from the repository and from the flat bundle with no
#   edit. `make_zip.sh` re-runs it inside the staged copy to prove that before
#   zipping anything.
#
# THE LICENCE IS WHY `vendor/` GOES IN WHOLE
#   `elk.bundled.js` is EPL-2.0 OR GPL-3.0-or-later. This project takes the
#   EPL arm, which is satisfied by shipping the file UNMODIFIED with its
#   licence text and its provenance — so `LICENSE-EPL-2.0.md` and the vendor
#   `README.md` (version, tarball, sha256) are part of the bundle, not
#   optional extras. Everything else in it is this project's own code.
#
# USAGE
#   scripts/example/make_zip.sh [DEST.zip]
#
#   DEST defaults to ./elk-blocks-example.zip in the current directory.

set -eu

# CDPATH MAKES `cd` PRINT WHERE IT WENT, so `$(cd X && pwd)` comes back as
# TWO lines and every path built from it is garbage — with `cp` reporting a
# missing file that is plainly there. Clearing it is the fix; the user's
# interactive shell exports one here.
CDPATH=

here=$(cd "$(dirname "$0")" && pwd)
claude=$(dirname "$here")
dest=${1:-$PWD/elk-blocks-example.zip}
case $dest in /*) ;; *) dest=$PWD/$dest ;; esac

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
root=$stage/elk-blocks-example
mkdir -p "$root/vendor"

cp "$here/elk_blocks_example.py" "$here/README.md" "$root/"
cp "$claude/blocks_draw.py" "$claude/elk_bridge.py" "$root/"
cp "$claude/vendor/elk.bundled.js" "$claude/vendor/elk_layout.mjs" \
   "$claude/vendor/LICENSE-EPL-2.0.md" "$claude/vendor/README.md" \
   "$root/vendor/"

# PROVE THE BUNDLE RUNS BEFORE SHIPPING IT. A zip that needs the repository
# it was cut from is the failure this whole script exists to avoid, and it
# cannot be seen by looking at the file list.
# PYTHONDONTWRITEBYTECODE, or the smoke run leaves a `__pycache__` holding
# this machine's own .pyc files in the shipped bundle.
( cd "$root" && PYTHONDONTWRITEBYTECODE=1 python3 elk_blocks_example.py \
    -o "$root/elk-blocks-example.html" >/dev/null )

rm -f "$dest"
( cd "$stage" && zip -qr "$dest" elk-blocks-example )
echo "$dest"
unzip -l "$dest" | tail -n +2
