# weft-yocto

Yocto layer (`meta-weft`) and end-to-end tests for weft's A/B OS updates: SWUpdate writes the
inactive slot, weft-agent arms it, U-Boot boots it, weft confirms after a health check or the
boot counter falls back (weft-design
[docs/24](https://github.com/theweft/weft-design/blob/main/docs/24-l2-os-updates.md)).

> [!NOTE]
> Test image, not a product image: it bakes in a test trust anchor and a console status line.

## What is in the layer

| Path | What |
|---|---|
| `kas/qemuriscv64.yml` | Layers pinned to commits (Yocto 6.0 wrynose, meta-swupdate), QEMU RISC-V, systemd |
| `meta-weft/recipes-bsp/u-boot` | U-Boot: environment in a FAT file, boot counter, our boot script |
| `meta-weft/recipes-bsp/weft-boot-script` | `boot.scr`: slot from `weft_slot`, `ustate` 1 → 2 on the first boot, `altbootcmd` falls back |
| `meta-weft/recipes-support/swupdate` | SWUpdate 2026.05.2, one-shot only: no daemon, no Lua, no shell handlers |
| `meta-weft/recipes-core/images` | `weft-image` (A/B disk) and `weft-update` (`.swu`, no slot switch in `sw-description`) |
| `meta-weft/recipes-weft/weft-agent-test` | A prebuilt static `weft-agent`, its units, state on `/data`, the test anchor |
| `meta-weft/files/wic/weft-ab.wks` | boot (FAT), root A, root B, data |
| `tests/e2e.py` | The end-to-end test under QEMU |

The device keeps weft's state on `/data`: the verifier's anti-rollback marks must survive a slot
switch.

## Build and test

The build runs in `kas-container` (Docker or Podman); `nix develop` has the test tools.

```sh
export KAS_WORK_DIR=~/yocto-build              # tens of GB
weft key new root                              # once, in $KAS_WORK_DIR/weft-test/keys
scripts/stage-weft ../weft-agent $KAS_WORK_DIR/weft-stage $KAS_WORK_DIR/weft-test/keys/root.pub
scripts/build-test-artifacts $KAS_WORK_DIR/weft-test/artifacts
nix develop -c python3 -I tests/e2e.py --scenario good \
  --artifacts $KAS_WORK_DIR/weft-test/artifacts --weft ../weft-cli/target/release/weft \
  --key $KAS_WORK_DIR/weft-test/keys/root.key
```

Scenarios: `good` (confirmed), `broken` (fails the health check, rolled back), `hang` (never
starts systemd; the harness acts as the watchdog until U-Boot falls back), `cuts` (power cuts at
random points of a good update, `--seed`), `window` and `inhibit` (the update waits for its
activation gate: a UTC window that opens a few minutes later, or a test unit holding a shutdown
inhibitor lock; it must never be armed before), `held` (a rolled-back update is not tried again)
and `foreign` (weft authorizes a bundle signed by another CA; SWUpdate's own signature check
refuses it and it is not tried again).

The bundles are signed (CMS) with a test PKI that `scripts/make-test-pki` creates once in
`$KAS_WORK_DIR/weft-stage/swupdate`; the image carries its CA certificate read-only, and
`weft-agent` refuses OS updates without it (weft-design docs/24 §3.4).

## Hardware: PolarFire SoC Discovery Kit

`kas/mpfs-disco-kit.yml` builds the same A/B image on Microchip's BSP (meta-mchp: HSS, U-Boot,
kernel). The board needs the reference design v2026.04 or later in its FPGA. The SD card holds
boot (FAT: our `boot.scr` and `uboot.env`), the HSS payload (U-Boot), root A, root B, data, and
for a test run a `weft-inbox` partition with the deployment and the bundle:

```sh
./kas-container build kas/mpfs-disco-kit.yml          # v1; v2 bundles like build-test-artifacts
deploy=$KAS_WORK_DIR/build/tmp/deploy/images/mpfs-disco-kit
scripts/make-sd-image $deploy/weft-image-mpfs-disco-kit.rootfs.wic good.swu \
  ../weft-cli/target/release/weft $KAS_WORK_DIR/weft-test/keys/root.key sd.img
# Write sd.img to the card: in HSS's console (ttyUSB-FlashPro5C) run `usbdmsc`, then
# bmaptool copy --nobmap sd.img /dev/sdX   (or dd), and reset.
nix develop -c python3 -I tests/hw.py --scenario good --log console.log [--cuts 3]
```

`tests/hw.py` reads the console and decides like the QEMU test; for `--cuts` it asks you to pull
the USB-C cable at random moments (a real power cut).

## Licence

MIT, like all weft repositories; `kas-container` is kas's own (MIT). See [REUSE.toml](REUSE.toml).
