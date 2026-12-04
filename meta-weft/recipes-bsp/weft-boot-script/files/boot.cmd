# weft A/B boot script (weft-design docs/24 §3.4; weft-agent weft-executor::swupdate contract).
# weft_slot: a or b. ustate: SWUpdate's update state (1 armed, 2 testing, 3 failed).
# U-Boot's boot counter runs altbootcmd once bootcount exceeds bootlimit while upgrade_available=1.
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
if test "${weft_slot}" = b; then setenv rootpart 3; else setenv rootpart 2; fi
echo "weft: booting slot ${weft_slot} (vda${rootpart}), ustate=${ustate} bootcount=${bootcount}"
load virtio 0:${rootpart} ${kernel_addr_r} /boot/Image
setenv bootargs "root=/dev/vda${rootpart} rw rootwait console=ttyS0 earlycon=sbi weft.slot=${weft_slot}"
booti ${kernel_addr_r} - ${fdtcontroladdr}
