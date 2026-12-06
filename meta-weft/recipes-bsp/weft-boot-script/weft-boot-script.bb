# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
SUMMARY = "U-Boot script for weft's A/B slots"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://boot.cmd"
S = "${UNPACKDIR}"
DEPENDS = "u-boot-mkimage-native"
inherit deploy nopackages

do_compile() {
    mkimage -A riscv -T script -C none -n "weft A/B" -d ${UNPACKDIR}/boot.cmd boot.scr
}
# Deployed as weft-boot.scr: a BSP's U-Boot recipe may deploy its own boot.scr (meta-mchp
# does); the image installs ours as boot.scr (IMAGE_BOOT_FILES).
do_deploy() {
    install -m 0644 boot.scr ${DEPLOYDIR}/weft-boot.scr
}
addtask deploy after do_compile before do_build
