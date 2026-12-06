# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
SUMMARY = "weft A/B device configuration: bootloader environment and mounts"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://fw_env.config file://hwrevision file://swupdate.cfg"
S = "${UNPACKDIR}"

do_install() {
    install -d ${D}${sysconfdir} ${D}/uboot ${D}/data
    install -m 0644 ${UNPACKDIR}/fw_env.config ${D}${sysconfdir}/fw_env.config
    install -m 0644 ${UNPACKDIR}/hwrevision ${D}${sysconfdir}/hwrevision
    install -m 0644 ${UNPACKDIR}/swupdate.cfg ${D}${sysconfdir}/swupdate.cfg
}
FILES:${PN} = "${sysconfdir}/fw_env.config ${sysconfdir}/hwrevision ${sysconfdir}/swupdate.cfg /uboot /data"
