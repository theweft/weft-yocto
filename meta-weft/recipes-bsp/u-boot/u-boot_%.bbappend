# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SRC_URI:append:qemuriscv64 = " file://weft-ab.cfg"
