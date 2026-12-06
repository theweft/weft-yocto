# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
SUMMARY = "weft-agent (prebuilt static binary) configured for the weft test image"
DESCRIPTION = "Installs a weft-agent binary built outside Yocto (weft needs a newer Rust than \
the layer's), its systemd units and a test trust anchor. scripts/stage-weft copies them to \
${WEFT_STAGE_DIR}."
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

# The kas work directory (KAS_WORK_DIR, /work in kas-container).
WEFT_STAGE_DIR ?= "${TOPDIR}/../weft-stage"
FILESEXTRAPATHS:prepend := "${WEFT_STAGE_DIR}:"
SRC_URI = " \
    file://weft-agent \
    file://weft-executor.service \
    file://weft-decider.service \
    file://root.pub \
    file://executor.env \
    file://decider.env \
    file://decider-data.conf \
    file://executor-data.conf \
    file://weft-tmpfiles.conf \
    file://weft-test-report \
    file://weft-test-report.service \
    file://weft-test-batch.service \
    file://swupdate/ca.pem \
"
S = "${UNPACKDIR}"

inherit systemd useradd
USERADD_PACKAGES = "${PN}"
USERADD_PARAM:${PN} = "--system --no-create-home --home-dir /nonexistent --shell /sbin/nologin --user-group weft"
SYSTEMD_SERVICE:${PN} = "weft-executor.service weft-decider.service weft-test-report.service weft-test-batch.service"

# Statically linked, built and stripped elsewhere.
INSANE_SKIP:${PN} += "already-stripped ldflags"

do_install() {
    install -D -m 0755 ${UNPACKDIR}/weft-agent ${D}${bindir}/weft-agent
    install -D -m 0644 ${UNPACKDIR}/weft-executor.service ${D}${systemd_system_unitdir}/weft-executor.service
    install -D -m 0644 ${UNPACKDIR}/weft-decider.service ${D}${systemd_system_unitdir}/weft-decider.service
    install -D -m 0644 ${UNPACKDIR}/decider-data.conf ${D}${systemd_system_unitdir}/weft-decider.service.d/10-data.conf
    install -D -m 0644 ${UNPACKDIR}/executor-data.conf ${D}${systemd_system_unitdir}/weft-executor.service.d/10-data.conf
    install -D -m 0644 ${UNPACKDIR}/weft-tmpfiles.conf ${D}${nonarch_libdir}/tmpfiles.d/weft.conf
    install -D -m 0644 ${UNPACKDIR}/root.pub ${D}${sysconfdir}/weft/anchors/root.pub
    install -D -m 0640 ${UNPACKDIR}/executor.env ${D}${sysconfdir}/weft/executor.env
    install -D -m 0644 ${UNPACKDIR}/decider.env ${D}${sysconfdir}/weft/decider.env
    install -D -m 0755 ${UNPACKDIR}/weft-test-report ${D}${libexecdir}/weft/weft-test-report
    install -D -m 0644 ${UNPACKDIR}/weft-test-report.service ${D}${systemd_system_unitdir}/weft-test-report.service
    install -D -m 0644 ${UNPACKDIR}/weft-test-batch.service ${D}${systemd_system_unitdir}/weft-test-batch.service
    # SWUpdate's CA, read-only in the image: weft never changes it (docs/24 §3.4).
    install -D -m 0644 ${UNPACKDIR}/swupdate/ca.pem ${D}${sysconfdir}/swupdate/ca.pem
}
# /media/inbox: systemd creates the mount point for the fstab entry.
FILES:${PN} += "${systemd_system_unitdir} ${nonarch_libdir}/tmpfiles.d"
