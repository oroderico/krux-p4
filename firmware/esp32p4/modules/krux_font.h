#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t width;
    uint8_t height;
    const uint8_t *bitmap; // NULL when the font has no such glyph
} krux_glyph_t;

int krux_font_height(void);
bool krux_font_is_wide(uint32_t codepoint);
krux_glyph_t krux_font_glyph(uint32_t codepoint);

static inline bool krux_glyph_pixel(const krux_glyph_t *glyph, int x, int y) {
    return glyph->bitmap[y + (x / 8) * glyph->height] & (0x80 >> (x % 8));
}
