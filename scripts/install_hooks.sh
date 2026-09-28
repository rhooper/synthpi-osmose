#!/bin/sh
#
# install_hooks.sh — link this repository's tracked git hooks into .git/hooks.
#
#   scripts/install_hooks.sh          # install (idempotent)
#   scripts/install_hooks.sh --check   # is it installed? exit 1 if not
#
# `.git/` is not tracked, so a hook committed to the repository does nothing
# until something puts it where git looks. This is that something, and it
# SYMLINKS rather than copies: a copy is a second version of the file that
# drifts, and the whole failure this repository keeps re-finding is two
# accounts of one thing disagreeing.
#
# `core.hooksPath` would be the tidier mechanism and is deliberately NOT used:
# it replaces the hooks directory wholesale, so setting it would silently
# disable anything already in `.git/hooks` — which is empty here today and is
# not guaranteed to be tomorrow.
#
# Created 2026-08-05.

set -eu

root=$(git rev-parse --show-toplevel)
common=$(git rev-parse --git-common-dir)
case "$common" in /*) ;; *) common="$root/$common" ;; esac
dest="$common/hooks"

check=0
[ "${1:-}" = "--check" ] && check=1

status=0
for src in "$root"/scripts/hooks/*; do
    name=$(basename "$src")
    link="$dest/$name"
    if [ "$check" -eq 1 ]; then
        if [ -L "$link" ] && [ "$(readlink "$link")" = "$src" ]; then
            echo "ok      $name"
        else
            echo "MISSING $name"
            status=1
        fi
        continue
    fi
    mkdir -p "$dest"
    chmod +x "$src"
    ln -sf "$src" "$link"
    echo "linked  $name -> $src"
done

exit $status
