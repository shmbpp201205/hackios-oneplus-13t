/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Copyright (c) 2026, UniXNU contributors. All rights reserved.
 * See WifiPmic.h for the sources this follows. */
#include "WifiPmic.h"

enum {kCmd = 0x00, kStatus = 0x08, kWdata0 = 0x10, kRdata0 = 0x18, kObsStride = 0x20, kOpWrite = 0, kOpRead = 1, kPolls = 1000};

int pw_spmi_find(const PwSpmiIo *io, unsigned ppid, int *owner)
{
    if (!io || !io->core || !io->cnfg || ppid > 0xfff) return PwSpmiArgument;
    const uint32_t version = io->core(io->ctx, 0), count = io->core(io->ctx, 4) & 0x7ffu;
    if (version < 0x70000000u || version >= 0x80000000u || !count || count > 1024) return PwSpmiLayout;
    int found = PwSpmiNotFound, found_owner = -1;
    for (unsigned i = 0; i < count; ++i) {
        const uint32_t map = io->core(io->ctx, 0x2000 + 4 * i);
        if (!map || ((map >> 8) & 0xfffu) != ppid) continue;
        const int o = (int)(io->cnfg(io->ctx, 4 * i) & 7u);
        if (found < 0 || o == 0) {found = (int)i; found_owner = o;}
    }
    if (owner) *owner = found_owner;
    return found;
}

int pw_spmi_read8(const PwSpmiIo *io, int apid, uint8_t reg, uint8_t *value)
{
    if (!io || !io->obs_read || !io->obs_write || apid < 0 || (uint32_t)apid * kObsStride + kRdata0 >= PW_SPMI_OBS_BYTES || !value)
        return PwSpmiArgument;
    const uint32_t ch = (uint32_t)apid * kObsStride;
    io->obs_write(io->ctx, ch + kCmd, (uint32_t)kOpRead << 27 | (uint32_t)reg << 4);
    for (unsigned n = 0; n < kPolls; ++n) {
        const uint32_t status = io->obs_read(io->ctx, ch + kStatus);
        if (status & 0xeu) return PwSpmiIoError;
        if (status & 1u) {
            *value = (uint8_t)io->obs_read(io->ctx, ch + kRdata0);
            return PwSpmiOk;
        }
        io->delay_us(io->ctx, 1);
    }
    return PwSpmiTimeout;
}

int pw_pmic_rail(const PwSpmiIo *io, unsigned ppid, uint8_t *status, uint8_t *enable, uint8_t *mode, uint16_t *millivolts)
{
    int owner = -1;
    const int apid = pw_spmi_find(io, ppid, &owner);
    if (apid < 0) return apid;
    uint8_t st = 0, en = 0, lo = 0, hi = 0;
    int rc = pw_spmi_read8(io, apid, 0x08, &st);
    if (!rc) rc = pw_spmi_read8(io, apid, 0x46, &en);
    if (!rc) rc = pw_spmi_read8(io, apid, 0x40, &lo);
    if (!rc) rc = pw_spmi_read8(io, apid, 0x41, &hi);
    if (rc) return rc;
    uint8_t md = 0xee;
    if (pw_spmi_read8(io, apid, 0x45, &md)) md = 0xee;
    if (status) *status = st;
    if (enable) *enable = en;
    if (mode) *mode = md;
    if (millivolts) *millivolts = (uint16_t)(hi << 8 | lo);
    return PwSpmiOk;
}

