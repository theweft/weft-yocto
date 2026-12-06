# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
"""End-to-end test of weft's A/B OS updates on QEMU RISC-V (weft-design docs/24).

A fresh copy of the v1 disk boots through OpenSBI and U-Boot. A second disk, labelled
weft-inbox, plays the USB stick: a signed deployment of component "os" and the .swu artifact.
The device's weft-agent decides, the executor installs through SWUpdate, arms the other slot
and reboots; after the reboot it runs the health check and confirms or rejects.

The harness reads the serial console:
  U-Boot:  "weft: booting slot b (vda3), ustate=2 bootcount=1"
  device:  "WEFT-TEST version=2 slot=b ustate=0 report={...}"   (every 5 s)
and acts as the board's watchdog: no status line within --boot-timeout after a (re)start means
the image hangs, so the VM is reset, as a hardware watchdog would. Power cuts kill QEMU
(a VM crash, not a process kill inside the guest) at seeded random times.

    python3 -I tests/e2e.py --scenario good --artifacts DIR --weft BIN --key root.key

Activation gates and failed installs (docs/24 §3.5, §3.8):
  window   the deployment may activate only in a UTC window starting --gate-delay seconds after
           the start: the device reports waiting, never arms before the window, then updates.
  inhibit  the deployment activates when nothing inhibits shutdown; a test batch unit holds a
           lock for --gate-delay seconds after boot (inhibit-seconds on the stick).
  held     a broken update rolls back, then the device must not try it again (--hold seconds).
  foreign  weft authorizes a bundle signed by a foreign CA; SWUpdate refuses it (its own
           signature check), nothing is armed, and the device does not try it again.
"""

import argparse
import datetime
import hashlib
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

UBOOT = re.compile(r"weft: booting slot (\w)")
STATUS = re.compile(r"WEFT-TEST version=(\S*) slot=(\S*) ustate=(\S*) report=(.*)$")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Vm:
    def __init__(self, args, disk, inbox, log):
        self.args, self.disk, self.inbox, self.log = args, disk, inbox, log
        self.proc = None
        self.lines = queue.Queue()

    def start(self):
        a = self.args.artifacts / "base"
        drives = [self.disk, self.inbox]
        if self.args.swap_disks:
            drives.reverse()
        cmd = [
            "qemu-system-riscv64", "-machine", "virt", "-smp", "2", "-m", "1024",
            "-nographic", "-bios", str(a / "fw_dynamic.bin"), "-kernel", str(a / "u-boot.bin"),
        ]
        for i, d in enumerate(drives):
            ro = ",readonly=on" if d == self.inbox else ""
            cmd += ["-drive", f"file={d},format=raw,if=none,id=d{i}{ro}",
                    "-device", f"virtio-blk-device,drive=d{i}"]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT)
        proc = self.proc

        def pump():
            for raw in proc.stdout:
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                self.log.write(line + "\n")
                self.log.flush()
                self.lines.put((proc, line))
            self.lines.put((proc, None))

        threading.Thread(target=pump, daemon=True).start()

    def kill(self):
        """Power cut: the whole VM stops at once, the guest's page cache is lost."""
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()

    def next_line(self, timeout):
        """The next console line of the current VM, or None on timeout or exit."""
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            try:
                proc, line = self.lines.get(timeout=left)
            except queue.Empty:
                return None
            if proc is self.proc:
                return line


def utc_window(start, minutes):
    """`HH:MM-HH:MM` (UTC) from the minute after `start` (a UTC datetime), `minutes` long."""
    first = (start + datetime.timedelta(minutes=1)).replace(second=0, microsecond=0)
    last = first + datetime.timedelta(minutes=minutes)
    return f"{first:%H:%M}-{last:%H:%M}", first


def make_inbox(work, args, swu, gate=None, inhibit_seconds=None):
    """The "USB stick": a signed deployment of `os` and the artifact named by its digest;
    `gate` adds activation options to the deployment, `inhibit_seconds` makes the image's test
    batch unit hold a shutdown inhibitor lock."""
    stick = work / "stick"
    shutil.rmtree(stick, ignore_errors=True)
    (stick / "artifacts").mkdir(parents=True)
    digest = sha256_file(swu)
    shutil.copy(swu, stick / "artifacts" / f"{digest}.swu")
    subprocess.run([str(args.weft), "deploy", "--tenant", "weft-test", "--key", str(args.key),
                    "--out", str(stick / "deploy-os.cose"), "--priority", "fleet",
                    "--component", "os", "--version", "2", "--artifact", f"@{swu}",
                    *(gate or [])],
                   check=True)
    if inhibit_seconds is not None:
        (stick / "inhibit-seconds").write_text(f"{inhibit_seconds}\n")
    image = work / "inbox.img"
    size_mb = swu.stat().st_size // (1 << 20) * 2 + 32
    image.unlink(missing_ok=True)
    subprocess.run(["mkfs.ext4", "-q", "-L", "weft-inbox", "-d", str(stick), str(image),
                    f"{size_mb}M"], check=True)
    return image, digest


def waiting(report, why):
    """Whether the report says the update waits for its activation gate, for reason `why`."""
    return any("waiting for activation" in f.get("error", "") and why in f.get("error", "")
               for f in report.get("failed", []))


def run(args):
    image = {"cuts": "good", "window": "good", "inhibit": "good", "held": "broken"}
    swu = args.artifacts / "updates" / f"{image.get(args.scenario, args.scenario)}.swu"
    work = args.work / f"{args.scenario}-{args.seed}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    disk = work / "disk.img"
    subprocess.run(["cp", "--sparse=always", str(args.artifacts / "base" / "weft-image.wic"),
                    str(disk)], check=True)
    gate, inhibit, opens = None, None, None
    if args.scenario == "window":
        window, opens = utc_window(datetime.datetime.now(datetime.timezone.utc)
                                   + datetime.timedelta(seconds=args.gate_delay), 30)
        gate = ["--window", window]
        print(f"activation window {window} UTC", flush=True)
    elif args.scenario == "inhibit":
        gate, inhibit = ["--when-not-inhibited"], int(args.gate_delay)
    inbox, digest = make_inbox(work, args, swu, gate, inhibit)
    saw_waiting = False
    rolled_back_at = None
    rng = random.Random(args.seed)
    cuts_left = args.cuts if args.scenario == "cuts" else 0
    log = open(work / "console.log", "w")
    vm = Vm(args, disk, inbox, log)
    deadline = time.monotonic() + args.timeout
    boots = watchdog_resets = power_cuts = 0
    expect_good = args.scenario in ("good", "cuts", "window", "inhibit")
    last = None

    while time.monotonic() < deadline:
        vm.start()
        boots += 1
        cut_at = None
        if cuts_left:
            # Somewhere in boot, decide, install (SWUpdate writes the slot), arm or the check.
            cut_at = time.monotonic() + rng.uniform(5, args.cut_window)
        seen_status = False
        boots_in_vm = 0
        boot_deadline = time.monotonic() + args.boot_timeout
        while time.monotonic() < deadline:
            now = time.monotonic()
            if cut_at and now >= cut_at:
                vm.kill()
                power_cuts += 1
                cuts_left -= 1
                print(f"power cut {power_cuts} after boot {boots}", flush=True)
                break
            if not seen_status and now >= boot_deadline:
                vm.kill()
                watchdog_resets += 1
                print(f"watchdog reset after boot {boots} (no status line)", flush=True)
                break
            line = vm.next_line(timeout=1.0)
            if line is None:
                if vm.proc.poll() is not None:  # the guest rebooted QEMU? (-no-reboot not set)
                    break
                continue
            if m := UBOOT.search(line):
                # A reboot inside the guest stays in the same QEMU process: a new boot.
                if seen_status or boots_in_vm:
                    boots += 1
                boots_in_vm += 1
                print(f"boot {boots}: U-Boot boots slot {m.group(1)}", flush=True)
                if m.group(1) == "b" and opens and datetime.datetime.now(
                        datetime.timezone.utc) < opens:
                    print("the new slot booted before its activation window", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                if m.group(1) == "b" and rolled_back_at is not None:
                    print("the rolled-back update was tried again", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                if boots > args.max_boots:
                    print(f"more than {args.max_boots} boots: a reboot loop", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                seen_status = False
                boot_deadline = time.monotonic() + args.boot_timeout
                continue
            if m := STATUS.search(line):
                seen_status = True
                version, slot, ustate, report = m.groups()
                try:
                    report = json.loads(report)
                except json.JSONDecodeError:
                    report = {}
                last = (version, slot, ustate, report)
                installed = report.get("installed", {}).get("os")
                failed = [f.get("error", "") for f in report.get("failed", [])]
                why = {"window": "outside the window", "inhibit": "inhibited by weft test batch"}
                if args.scenario in why and waiting(report, why[args.scenario]):
                    if not saw_waiting:
                        print(f"waiting: {failed}", flush=True)
                    saw_waiting = True
                    if ustate == "1" or slot != "a":
                        print("armed while the gate is closed", flush=True)
                        vm.kill()
                        return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                if expect_good and installed == digest and version == "2" and slot == "b" \
                        and ustate == "0" and not cuts_left:
                    vm.kill()
                    if args.scenario in why and not saw_waiting:
                        print("the update never waited for its gate", flush=True)
                        return finish(False, args, boots, watchdog_resets, power_cuts, last,
                                      work)
                    return finish(True, args, boots, watchdog_resets, power_cuts, last, work)
                held_os = [h for h in report.get("held", []) if h.get("install") == "os"]
                if expect_good and held_os:
                    print(f"the good update failed for good and is held: {held_os}", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                if expect_good and any("rolled-back" in e for e in failed):
                    print("the good image was rolled back", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                rolled_back = any("rolled-back" in e for e in failed)
                held = [h for h in report.get("held", []) if h.get("install") == "os"]
                if args.scenario == "foreign" and ustate == "1":
                    print("a foreign bundle was armed", flush=True)
                    vm.kill()
                    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)
                gave_up = rolled_back if args.scenario == "held" else any(
                    "install failed" in e for e in failed)
                if args.scenario in ("held", "foreign") and version == "1" and slot == "a":
                    if gave_up and rolled_back_at is None:
                        rolled_back_at = time.monotonic()
                        print(f"gave up ({failed}); watching that it is not tried again",
                              flush=True)
                    if rolled_back_at is not None and held and not failed \
                            and time.monotonic() - rolled_back_at >= args.hold:
                        print(f"held for {args.hold:.0f} s: {held}", flush=True)
                        vm.kill()
                        return finish(True, args, boots, watchdog_resets, power_cuts, last,
                                      work)
                    continue
                if not expect_good and version == "1" and slot == "a" and rolled_back:
                    vm.kill()
                    return finish(True, args, boots, watchdog_resets, power_cuts, last, work)
    vm.kill()
    return finish(False, args, boots, watchdog_resets, power_cuts, last, work)


def finish(ok, args, boots, resets, cuts, last, work):
    verdict = "PASS" if ok else "FAIL"
    print(f"E2E {verdict}: scenario={args.scenario} seed={args.seed} boots={boots} "
          f"watchdog_resets={resets} power_cuts={cuts} last={last[:3] if last else None} "
          f"console={work / 'console.log'}", flush=True)
    if ok and not args.keep:
        for name in ("disk.img", "inbox.img"):
            (work / name).unlink(missing_ok=True)
    return 0 if ok else 1


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--scenario", choices=["good", "broken", "hang", "cuts", "window", "inhibit",
                                          "held", "foreign"], required=True)
    p.add_argument("--artifacts", type=Path, required=True,
                   help="base/{weft-image.wic,u-boot.bin,fw_dynamic.bin}, updates/{good,broken,hang}.swu")
    p.add_argument("--weft", type=Path, required=True, help="weft-cli binary")
    p.add_argument("--key", type=Path, required=True, help="the image's trust anchor secret key")
    p.add_argument("--work", type=Path, default=Path(os.environ.get("TMPDIR", "/tmp")) / "weft-e2e")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--cuts", type=int, default=3, help="power cuts in the cuts scenario")
    p.add_argument("--cut-window", type=float, default=150.0, help="seconds after start")
    p.add_argument("--boot-timeout", type=float, default=300.0, help="watchdog, seconds")
    p.add_argument("--timeout", type=float, default=3600.0)
    p.add_argument("--max-boots", type=int, default=15, help="more means a reboot loop")
    p.add_argument("--swap-disks", action="store_true", help="if QEMU orders virtio disks reversed")
    p.add_argument("--keep", action="store_true", help="keep disk images of passing runs")
    p.add_argument("--gate-delay", type=float, default=240.0,
                   help="window, inhibit: seconds until the gate opens")
    p.add_argument("--hold", type=float, default=90.0,
                   help="held: seconds the rolled-back update must stay untried")
    sys.exit(run(p.parse_args()))


if __name__ == "__main__":
    main()
