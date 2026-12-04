# SPDX-FileCopyrightText: 2026 The weft authors
# SPDX-License-Identifier: MIT
# weft runs SWUpdate one-shot (swupdate -i ... -m); no daemon may hold its sockets.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
SYSTEMD_AUTO_ENABLE = "disable"
