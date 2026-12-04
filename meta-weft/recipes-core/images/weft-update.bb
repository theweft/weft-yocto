# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
SUMMARY = "weft test update: weft-image as an SWUpdate bundle for either slot"
LICENSE = "MIT"
LIC_FILES_CHKSUM = "file://${COMMON_LICENSE_DIR}/MIT;md5=0835ade698e0bcf8506ecda2f7b4f302"

SRC_URI = "file://sw-description"
inherit swupdate

IMAGE_DEPENDS = "weft-image"
SWUPDATE_IMAGES = "weft-image"
SWUPDATE_IMAGES_FSTYPES[weft-image] = ".rootfs.ext4.zst"
SWUPDATE_IMAGES_NOAPPEND_MACHINE[weft-image] = "0"
WEFT_IMAGE_VERSION ??= "1"
