/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * Krux bitmap fonts, from the header the K210 build of the board with the same
 * font size uses (see KRUX_FONT_HEADER in mpconfigboard.h).
 *
 * Font data: a big endian glyph count, then for each glyph a big endian
 * codepoint followed by its bitmap, one byte column after the other. Glyphs are
 * sorted by codepoint.
 */

#include <stddef.h>
#include <stdint.h>

#include "krux_font.h"
#include "py/mpconfig.h"

enum { Unicode, BuildIn };

// The header declares the glyphs as plain static data, keep them in flash
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdiscarded-qualifiers"
#define static static const
#include KRUX_FONT_HEADER
#undef static
#pragma GCC diagnostic pop

static const uint8_t *find_glyph(const uint8_t *data, size_t glyph_len, uint32_t codepoint) {
    int left = 0;
    int right = ((data[0] << 8) | data[1]) - 1;
    while (left <= right) {
        int mid = left + (right - left) / 2;
        const uint8_t *entry = data + 2 + mid * (2 + glyph_len);
        uint32_t current = (entry[0] << 8) | entry[1];
        if (current == codepoint) {
            return entry + 2;
        }
        if (current < codepoint) {
            left = mid + 1;
        } else {
            right = mid - 1;
        }
    }
    return NULL;
}

int krux_font_height(void) {
    return font_config_wide.high;
}

bool krux_font_is_wide(uint32_t codepoint) {
    return codepoint >= 0x3000 && codepoint <= 0xFFEF;
}

krux_glyph_t krux_font_glyph(uint32_t codepoint) {
    krux_glyph_t glyph;
    const uint8_t *data;
    if (krux_font_is_wide(codepoint)) {
        glyph.width = font_config_wide.width;
        glyph.height = font_config_wide.high;
        data = font_config_wide.this;
    } else {
        glyph.width = font_config.width;
        glyph.height = font_config.high;
        data = font_config.this;
    }
    glyph.bitmap = find_glyph(data, (glyph.width + 7) / 8 * glyph.height, codepoint);
    return glyph;
}
