# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
SUMMARY = "weft test image: A/B root filesystems with U-Boot and SWUpdate"
LICENSE = "MIT"

require recipes-core/images/core-image-minimal.bb

IMAGE_INSTALL:append = " swupdate libubootenv-bin weft-ab-config kernel-image-image weft-agent-test"
IMAGE_FSTYPES = "ext4.zst wic"
WKS_FILE = "weft-ab.wks"
IMAGE_BOOT_FILES = "weft-boot.scr;boot.scr"
# PolarFire SoC Discovery Kit: its HSS payload partition, the FIT image in each slot (from the
# BSP's linux-yocto-fitimage), and the BSP's initial U-Boot environment.
WKS_FILE:mpfs-disco-kit = "weft-ab-mpfs.wks"
IMAGE_INSTALL:remove:mpfs-disco-kit = "kernel-image-image"
IMAGE_INSTALL:append:mpfs-disco-kit = " linux-yocto-fitimage"
IMAGE_BOOT_FILES:mpfs-disco-kit = "weft-boot.scr;boot.scr uboot.env"
do_image_wic[depends] += "weft-boot-script:do_deploy"

# The image's version, visible on the device: build v1 for the disk and v2 for the update.
WEFT_IMAGE_VERSION ??= "1"
weft_image_version() {
    echo "${WEFT_IMAGE_VERSION}" > ${IMAGE_ROOTFS}${sysconfdir}/weft-image-version
    printf 'weft-image %s\n' "${WEFT_IMAGE_VERSION}" > ${IMAGE_ROOTFS}${sysconfdir}/sw-versions
}
ROOTFS_POSTPROCESS_COMMAND += "weft_image_version"

# Every slot's root filesystem mounts the shared partitions (the U-Boot environment and weft's
# state). The inbox "USB stick" of the end-to-end test is found by its label; it may show up late
# (udev on a slow board), so the mount waits for it without a timeout and never blocks boot.
weft_mounts() {
    f=${IMAGE_ROOTFS}${sysconfdir}/fstab
    echo "LABEL=boot /uboot vfat defaults 0 0" >> $f
    echo "LABEL=data /data ext4 defaults 0 2" >> $f
    echo "LABEL=weft-inbox /media/inbox ext4 ro,nofail,x-systemd.device-timeout=0 0 0" >> $f
}
ROOTFS_POSTPROCESS_COMMAND += "weft_mounts"

# Test variants: "broken" fails weft's health check; "hang" never starts systemd (a real board's
# watchdog, the test harness here, resets it until U-Boot's boot counter falls back).
WEFT_IMAGE_VARIANT ??= "good"
weft_image_variant() {
    case "${WEFT_IMAGE_VARIANT}" in
    good) ;;
    broken) touch ${IMAGE_ROOTFS}${sysconfdir}/weft-broken ;;
    hang)
        rm -f ${IMAGE_ROOTFS}/sbin/init
        printf '#!/bin/sh\necho "weft test: hanging init"\nwhile true; do sleep 3600; done\n' > ${IMAGE_ROOTFS}/sbin/init
        chmod 0755 ${IMAGE_ROOTFS}/sbin/init
        ;;
    *) bbfatal "unknown WEFT_IMAGE_VARIANT ${WEFT_IMAGE_VARIANT}" ;;
    esac
}
ROOTFS_POSTPROCESS_COMMAND += "weft_image_variant"
