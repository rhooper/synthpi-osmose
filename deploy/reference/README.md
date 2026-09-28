# Reference snapshots

`x11-bullseye/` is the hand-made configuration found on the Pi on 2026-07-27, before
`deploy/pi/install.sh` existed. It is kept as a record of the values that were known to work
on this exact panel — in particular the touch transformation matrix, which is the awkward part
to re-derive.

**It is superseded.** The installer writes its own files (`98-osmose-rotate.conf`,
`99-osmose-touch.conf`, `10-osmose-blanking.conf`) and renames these to `.conf.superseded` if
it finds them, because two `Monitor` sections agree only by luck and would fight the moment
`--rotate` changes.

Nothing reads this directory at runtime.
