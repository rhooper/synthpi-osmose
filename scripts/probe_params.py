#!/usr/bin/env python3
"""Phase 0: find out which tier-B parameters actually do anything on an Osmose.

Runs on the Pi, with the Osmose connected and audible:

    python3 scripts/probe_params.py --list
    python3 scripts/probe_params.py recitype
    python3 scripts/probe_params.py all

Every test plays notes and makes one change, so the answer is something you
HEAR rather than something the code infers. **The verdict is a pair of ears and
nothing else**, which is what decides everything about the ports below.

Notes go out as MPE. The Osmose ignores velocity entirely and takes its attack
from channel pressure, so a note on with no pressure alongside it is silent —
which looks exactly like a broken connection if you do not know.

Results belong in probe_results.yaml, which the app reads to decide whether a
tier-B control is shown at all.

─── WHICH PORT, AND WHY THIS ONE OPENS NO INPUT AT ALL ──────────────────────

**Everything is sent to the HAKEN port**, output only, and there is no `--port`
flag. Two separate reasons, and both are measured rather than assumed:

  * the tier-B pokes are `ccStream`/`sData` on channel 16, which is the
    configuration protocol and exists on the Haken wire and nowhere else; and
  * **the play port does not accept MIDI in.** Four plain notes at velocity
    100 and again at 127, in classic keyboard mode, with somebody listening:
    silence, on 2026-08-02. The play port is the KEYBED'S OUTPUT and the Haken
    port is where the ENGINE LISTENS. Offering to send there would offer a
    guaranteed negative dressed as an experiment.

**No input port is opened, and the "listen on both ports" rule does not apply
here.** That rule exists because a reply on a port nobody opened reads exactly
like silence — it is about WIRE silence, and this probe never reads the wire.
Its negatives are ACOUSTIC: "I did not hear the reverb change" is a fact about
a room, and no listener on any port makes it sharper.

WHAT COULD CHANGE THAT, since it is now known and was not when this was
written: the Haken port ECHOES an injected note back as a full MPE gesture on a
member channel the engine allocates, so a note we send confirms itself in six
messages. That would let this script prove the STIMULUS occurred — that the
sound it is asking about was actually made — which is worth having, because
CLAUDE.md's standing rule is to confirm the stimulus before concluding from
silence and here nothing does. It would still not judge the RESULT. Deliberately
not built: `probe_standard_midi.py notes --to haken` already asks exactly that
question, and duplicating it here would put a second answer to one question in
two files.

Created 2026-07-27. Ports stated 2026-08-02.
"""

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mido  # noqa: E402

from osmose.wire import haken  # noqa: E402
from osmose.wire.ports import OSMOSE_HAKEN  # noqa: E402

# MPE member channels are 2..14 (0-based 1..13); channel 1 is the master and
# 15/16 are reserved for editor traffic. Successive notes MUST rotate through
# them — reusing one channel makes the voice allocator treat a new note as a
# retrigger of the old one, and notes silently vanish. Sending four notes on
# channel 2 produced two audible notes, which is what led to this.
MEMBER_CHANNELS = list(range(1, 14))
PRESSURE = 90           # the Osmose takes attack from this, not velocity


class Link:
    """OUTPUT ONLY, to the Haken port. Nothing is ever read — see the docstring."""

    def __init__(self) -> None:
        import rtmidi

        self.out = rtmidi.MidiOut()
        names = self.out.get_ports()
        target = OSMOSE_HAKEN.match(names)
        if target is None:
            raise SystemExit(f"no Osmose Haken port found in: {names}")
        self.out.open_port(names.index(target), name="probe")
        # WHICH PORT, IN FULL, BEFORE A NOTE IS PLAYED — and which direction,
        # because "output only" is the reason there is no wire-side verdict
        # below and somebody reading the transcript needs to know that.
        print(f"port haken  out : {target}   <- everything is sent here")
        print("port        in  : none opened — the verdict is EARS, and this "
              "probe reads no wire\n")

    _next_channel = 0

    def _channel(self) -> int:
        channel = MEMBER_CHANNELS[self._next_channel % len(MEMBER_CHANNELS)]
        self._next_channel += 1
        return channel

    def send(self, *messages: mido.Message) -> None:
        for message in messages:
            self.out.send_message(message.bytes())

    def cc(self, number: int, value: int, channel: int = 0) -> None:
        self.send(haken.control(number, value, channel=channel))

    def poke(self, poke_id: int, value: int) -> None:
        self.send(*haken.mat_poke(poke_id, value))

    def note(self, pitch: int = 60, seconds: float = 1.2) -> None:
        """One MPE note on its own member channel. Pressure is what sounds it."""
        channel = self._channel()
        try:
            self.send(mido.Message("note_on", channel=channel, note=pitch, velocity=127))
            self.send(mido.Message("aftertouch", channel=channel, value=PRESSURE))
            time.sleep(seconds)
        finally:
            # Always release, even on Ctrl-C — a stuck note on a synth you are
            # standing next to is genuinely unpleasant.
            self.send(mido.Message("aftertouch", channel=channel, value=0))
            self.send(mido.Message("note_off", channel=channel, note=pitch, velocity=0))
            time.sleep(0.2)

    def phrase(self, pitches=(60, 64, 67), seconds: float = 0.5) -> None:
        for pitch in pitches:
            self.note(pitch, seconds)

    def reset(self) -> None:
        """Put the device somewhere neutral before a test.

        Tests used to inherit whatever the previous one left behind — the FX
        test finished with long reverb at mix 32, which smeared every later
        A/B into one continuous wash and made the drive test unreadable. Each
        test now sets up the state it needs instead of assuming it.
        """
        self.cc(haken.CC.RECI_MIX, 0)        # no reverb tail across the gaps
        self.cc(haken.CC.CO_TH_MIX, 0)
        self.cc(haken.CC.PRE, 64)
        self.cc(haken.CC.POST, 64)
        self.cc(haken.CC.THR_DRV, 64)
        self.poke(haken.Mat.COMP_OPT, 0)
        time.sleep(0.4)

    def close(self) -> None:
        self.out.close_port()


def banner(title: str, listen_for: str) -> None:
    print(f"\n{'=' * 68}\n{title}\n{'-' * 68}\nlisten for: {listen_for}\n")


def step(label: str) -> None:
    print(f"  >> {label}", flush=True)


def gap(seconds: float = 1.6) -> None:
    """Silence between stages. Without a clear gap the ear smears one setting
    into the next and every A/B sounds like one continuous phrase."""
    time.sleep(seconds)


def ab_against_reference(link: Link, cc_number: int, values, *,
                         stage: int = 1, pregain: int = 72, pitch: int = 60,
                         repeats: int = 1, note_len: float = 1.2) -> None:
    """Alternate a bypassed reference note with the stage engaged at each value.

    The reference is what makes this readable. Without a fixed anchor between
    them, successive notes at different settings are near-impossible to compare
    by ear, and the earlier attempts at this were unreadable for exactly that
    reason.
    """
    link.reset()
    link.poke(haken.Mat.COMP_OPT, stage)
    link.cc(haken.CC.PRE, pregain)
    time.sleep(0.4)

    for value in values:
        step("   REF  (stage bypassed)")
        link.cc(haken.CC.CO_TH_MIX, 0)
        time.sleep(0.2)
        for _ in range(repeats):
            link.note(pitch, note_len)
        gap(1.2)

        step(f"   TEST (CC {int(cc_number)} = {value})")
        link.cc(haken.CC.CO_TH_MIX, 127)
        link.cc(cc_number, value)
        time.sleep(0.2)
        for _ in range(repeats):
            link.note(pitch, note_len)
        gap(1.6)

    link.reset()


# ── Tests ─────────────────────────────────────────────────────────────────────

def t_note(link: Link) -> None:
    banner("BASELINE — can we make a sound at all?",
           "three notes. If you hear nothing, nothing below will mean anything.")
    step("playing C, E, G on MPE channel 2 with channel pressure")
    link.phrase()


def t_macro1(link: Link) -> None:
    banner("TIER A CONTROL — macro 1 (CC 12)",
           "the same note changing character as the macro sweeps 0 -> 127.")
    for value in (0, 42, 85, 127):
        step(f"macro 1 = {value}")
        link.cc(haken.CC.I, value)
        link.note(60, 1.0)
        gap(1.0)
    link.reset()
    link.cc(haken.CC.I, 64)


def t_recitype(link: Link) -> None:
    banner("TIER B POKE — FX algorithm (ch16 stream 20, id 62)",
           "the reverb/echo character changing. This one test decides whether "
           "the whole channel-16 poke mechanism works — if it does, CompOpt, "
           "BendRange and the pedal assignments all become reachable too.")
    link.reset()
    link.cc(haken.CC.RECI_MIX, 110)          # make the effect obvious
    for name, value in (("short reverb", 0), ("analog echo", 3), ("long reverb", 6)):
        step(f"ReciType = {value} ({name})")
        link.poke(haken.Mat.RECI_TYPE, value)
        time.sleep(0.4)
        link.phrase((60, 67), 0.6)
        gap()
    link.cc(haken.CC.RECI_MIX, 32)


def t_compopt(link: Link) -> None:
    banner("TIER B POKE — output stage (ch16 stream 20, id 16)",
           "compressor vs drive. Drive is tanh saturation, so it should sound "
           "dirtier or louder at the same input level.")
    link.reset()
    link.cc(haken.CC.PRE, 110)               # push the stage harder
    link.cc(haken.CC.CO_TH_MIX, 127)         # fully wet, so the stage is audible
    # A/B/A/B: two passes, because one comparison is easy to talk yourself into.
    for name, value in (("compressor", 0), ("DRIVE", 1),
                        ("compressor", 0), ("DRIVE", 1)):
        step(f"CompOpt = {value} ({name})")
        link.poke(haken.Mat.COMP_OPT, value)
        time.sleep(0.4)
        link.phrase((48, 55), 0.8)
        gap()
    link.poke(haken.Mat.COMP_OPT, 0)
    link.cc(haken.CC.PRE, 64)
    link.cc(haken.CC.CO_TH_MIX, 0)


def t_comp90(link: Link) -> None:
    banner("TIER B CC — 90 (compressor threshold / drive amount)",
           "compression clamping down as the value falls. Expressive E omit "
           "this CC while documenting CC 93 from the same block, which is why "
           "it needs an ear rather than an assumption.")
    link.reset()
    link.cc(haken.CC.CO_TH_MIX, 127)         # fully wet, so the effect shows
    for value in (127, 64, 0):
        step(f"CC 90 = {value}")
        link.cc(haken.CC.THR_DRV, value)
        link.phrase((48, 60), 0.6)
        gap()
    link.cc(haken.CC.THR_DRV, 64)
    link.cc(haken.CC.CO_TH_MIX, 0)


def t_drive90(link: Link) -> None:
    banner("TIER B CC — 90 as DRIVE amount (output stage = drive)",
           "a clean reference C, then the same C through the drive stage, "
           "alternating. Same CC as the compressor threshold, but the header "
           "names it 'Compressor Thresh / Master tanh Drive', and drive is far "
           "easier to hear than a threshold.\n\n"
           "            REF = stage bypassed (comp mix 0) — always identical\n"
           "            TEST = stage engaged at the stated drive amount")
    link.reset()
    link.poke(haken.Mat.COMP_OPT, 1)         # drive stage
    link.cc(haken.CC.PRE, 72)                # headroom: at 120 everything is
    time.sleep(0.4)                          # already saturated and the A/B dies

    def reference() -> None:
        step("   REF  (stage bypassed)")
        link.cc(haken.CC.CO_TH_MIX, 0)
        time.sleep(0.2)
        link.note(60, 1.2)
        gap(1.2)

    for value in (0, 127, 40, 110):
        reference()
        step(f"   TEST (drive = {value})")
        link.cc(haken.CC.CO_TH_MIX, 127)
        link.cc(haken.CC.THR_DRV, value)
        time.sleep(0.2)
        link.note(60, 1.2)
        gap(1.6)

    link.reset()


def t_comp91(link: Link) -> None:
    banner("TIER B CC — 91 (compressor attack)",
           "how sharply each note starts. Tested in COMPRESSOR mode, since the "
           "header says this control is unused by the drive stage. Three short "
           "notes per setting, because attack shows on note onsets rather than "
           "on a sustained tone.")
    ab_against_reference(link, haken.CC.ATK_CUT, (0, 127, 0, 127),
                         stage=0, pregain=100, pitch=60,
                         repeats=3, note_len=0.35)


def t_comp92(link: Link) -> None:
    banner("TIER B CC — 92 (compressor ratio / drive makeup)",
           "level and squash. Tested in DRIVE mode, where the header names it "
           "'Master tanh Makeup' — a gain change is far easier to hear than a "
           "compression ratio.")
    ab_against_reference(link, haken.CC.RAT_MKP, (0, 127, 40, 110),
                         stage=1, pregain=72, pitch=60)


def t_reci56(link: Link) -> None:
    banner("TIER B CC — 95 and 96 (FX dials 5 and 6)",
           "any change in the reverb between the two settings of each dial. "
           "These are ccReci5/ccReci6 in Haken's header but absent from "
           "Expressive E's published list. Reference note is fully dry.")
    link.reset()
    link.poke(haken.Mat.RECI_TYPE, 6)        # long reverb: most to move
    time.sleep(0.4)

    for number in (haken.CC.RECI_5, haken.CC.RECI_6):
        for value in (0, 127):
            step("   REF  (fully dry)")
            link.cc(haken.CC.RECI_MIX, 0)
            time.sleep(0.2)
            link.note(60, 1.0)
            gap(1.2)

            step(f"   TEST (CC {int(number)} = {value})")
            link.cc(haken.CC.RECI_MIX, 110)
            link.cc(number, value)
            time.sleep(0.2)
            link.note(60, 1.0)
            gap(1.8)
        link.cc(number, 64)

    link.reset()


TESTS = {
    "note": t_note,
    "macro1": t_macro1,
    "recitype": t_recitype,
    "compopt": t_compopt,
    "comp90": t_comp90,
    "drive90": t_drive90,
    "comp91": t_comp91,
    "comp92": t_comp92,
    "reci56": t_reci56,
}

ORDER = ["note", "macro1", "recitype", "compopt", "drive90", "comp90",
         "comp91", "comp92", "reci56"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("test", nargs="?", default="--list")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()

    if args.list or args.test == "--list":
        print("tests, in the order worth running:\n")
        for name in ORDER:
            doc = (TESTS[name].__doc__ or "").strip()
            print(f"  {name:<10} {doc}")
        print("\n  all        run them in order")
        return 0

    names = ORDER if args.test == "all" else [args.test]
    unknown = [n for n in names if n not in TESTS]
    if unknown:
        print(f"unknown test(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    link = Link()
    try:
        for name in names:
            TESTS[name](link)
    except KeyboardInterrupt:
        print("\ninterrupted")
    finally:
        # Leave the device as we found it rather than mid-experiment.
        for channel in MEMBER_CHANNELS:
            link.send(mido.Message("aftertouch", channel=channel, value=0))
            for pitch in range(36, 85):
                link.send(mido.Message("note_off", channel=channel, note=pitch, velocity=0))
        link.close()
    print("\ndone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
