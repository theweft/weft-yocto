# weft A/B boot script for the PolarFire SoC Discovery Kit (weft-design docs/24 §3.4); the same
# contract as the QEMU one. The slot's own FIT image (kernel and device trees) is loaded from its
# root filesystem, so kernel and root always change together. Partitions: 1 boot, 2 HSS payload,
# 3 root A, 4 root B, 5 data.
if test -z "${weft_slot}"; then
    setenv weft_slot a
    setenv bootlimit 3
    setenv altbootcmd 'if test "${weft_slot}" = a; then setenv weft_slot b; else setenv weft_slot a; fi; setenv ustate 3; setenv upgrade_available 0; setenv bootcount 0; saveenv; run bootcmd'
    saveenv
fi
if test "${ustate}" = 1; then
    setenv ustate 2
    saveenv
fi
if test "${weft_slot}" = b; then setenv rootpart 4; else setenv rootpart 3; fi
echo "weft: booting slot ${weft_slot} (mmcblk0p${rootpart}), ustate=${ustate} bootcount=${bootcount}"
setenv bootargs "earlycon root=/dev/mmcblk0p${rootpart} rw rootwait weft.slot=${weft_slot} uio_pdrv_genirq.of_id=generic-uio"
load mmc 0:${rootpart} ${scriptaddr} /boot/fitImage
bootm start ${scriptaddr};
bootm loados ${scriptaddr};
bootm ramdisk;
bootm prep;
run design_overlays;
bootm go;
