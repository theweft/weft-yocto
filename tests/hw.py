# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
"""weft's A/B OS update test on real hardware: the PolarFire SoC Discovery Kit (docs/24 §7 step 4).

The board runs the image from scripts/make-sd-image; this harness only reads its serial console
(the same lines as tests/e2e.py):
  U-Boot:  "weft: booting slot b (mmcblk0p4), ustate=2 bootcount=1"
  device:  "WEFT-TEST version=2 slot=b ustate=0 report={...}"   (every 5 s)
and decides like the QEMU test. It cannot cut the power itself: for --cuts N it asks you to pull
the USB-C cable at random moments (a real power cut, docs: never a process kill) and waits for
the board to come back.

    python3 -I tests/hw.py --serial /dev/ttyUSB-FlashPro5C --scenario good [--cuts 3]

Scenarios: good (updated and confirmed), broken (rolled back), window and inhibit (waited for the
activation gate, then updated; the SD image must carry the matching deployment options), held
and foreign (gave up, and did not try again for --hold seconds).
"""

import argparse
import json
import random
import re
import subprocess
import sys
import time

UBOOT = re.compile(r"weft: booting slot (\w)")
STATUS = re.compile(r"WEFT-TEST version=(\S*) slot=(\S*) ustate=(\S*) report=(.*)$")


def lines(device):
    """Console lines from the serial port at 115200 baud, raw."""
    subprocess.run(["stty", "-F", device, "115200", "raw", "-echo"], check=True)
    with open(device, "rb", buffering=0) as port:
        buf = b""
        while True:
            chunk = port.read(256)
            if not chunk:
                time.sleep(0.05)
                continue
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                yield raw.decode("utf-8", "replace").rstrip("\r")


def errors(report):
    return [f.get("error", "") for f in report.get("failed", [])]


def run(args):
    rng = random.Random(args.seed)
    cuts_left = args.cuts
    cut_at = time.monotonic() + rng.uniform(10, args.cut_window) if cuts_left else None
    expect_good = args.scenario in ("good", "window", "inhibit")
    why = {"window": "outside the window", "inhibit": "inhibited by"}.get(args.scenario)
    saw_waiting = False
    gave_up_at = None
    boots = 0
    deadline = time.monotonic() + args.timeout
    log = open(args.log, "w") if args.log else None
    print(f"reading {args.serial}; power the board on now", flush=True)
    for line in lines(args.serial):
        if log:
            log.write(line + "\n")
            log.flush()
        now = time.monotonic()
        if now > deadline:
            return verdict(False, "timeout", boots)
        if cut_at and now >= cut_at:
            print(">>> CUT THE POWER NOW: unplug the USB-C cable, wait 3 s, plug it back in",
                  flush=True)
            cuts_left -= 1
            cut_at = now + rng.uniform(30, args.cut_window) if cuts_left else None
        if m := UBOOT.search(line):
            boots += 1
            print(f"boot {boots}: slot {m.group(1)}", flush=True)
            if boots > args.max_boots:
                return verdict(False, "a reboot loop", boots)
            if m.group(1) == "b" and gave_up_at is not None:
                return verdict(False, "the update was tried again", boots)
            continue
        m = STATUS.search(line)
        if not m:
            continue
        version, slot, ustate, report = m.groups()
        try:
            report = json.loads(report)
        except json.JSONDecodeError:
            continue
        failed = errors(report)
        if why and any("waiting for activation" in e and why in e for e in failed):
            if not saw_waiting:
                print(f"waiting: {failed}", flush=True)
            saw_waiting = True
            if ustate == "1" or slot != "a":
                return verdict(False, "armed while the gate is closed", boots)
        if expect_good and version == "2" and slot == "b" and ustate == "0" \
                and "os" in report.get("installed", {}) and not cuts_left:
            if why and not saw_waiting:
                return verdict(False, "the update never waited for its gate", boots)
            return verdict(True, "updated and confirmed", boots)
        if args.scenario == "broken" and version == "1" and slot == "a" \
                and any("rolled-back" in e for e in failed):
            return verdict(True, "rolled back", boots)
        if args.scenario in ("held", "foreign") and version == "1" and slot == "a":
            marker = "rolled-back" if args.scenario == "held" else "install failed"
            if gave_up_at is None and any(marker in e for e in failed):
                gave_up_at = now
                print(f"gave up ({failed}); watching that it is not tried again", flush=True)
            held = [h for h in report.get("held", []) if h.get("install") == "os"]
            if gave_up_at is not None and held and not failed and now - gave_up_at >= args.hold:
                return verdict(True, f"held for {args.hold:.0f} s", boots)
    return verdict(False, "the console closed", boots)


def verdict(ok, why, boots):
    print(f"HW {'PASS' if ok else 'FAIL'}: {why} (boots={boots})", flush=True)
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--serial", default="/dev/ttyUSB-FlashPro5C")
    p.add_argument("--scenario", required=True,
                   choices=["good", "broken", "window", "inhibit", "held", "foreign"])
    p.add_argument("--cuts", type=int, default=0, help="power cuts you make when asked")
    p.add_argument("--cut-window", type=float, default=180.0)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--hold", type=float, default=90.0)
    p.add_argument("--max-boots", type=int, default=15)
    p.add_argument("--timeout", type=float, default=3600.0)
    p.add_argument("--log", help="write the console here")
    sys.exit(run(p.parse_args()))


if __name__ == "__main__":
    main()
