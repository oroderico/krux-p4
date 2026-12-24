/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * image: the part of the MaixPy image module that Krux uses. What happens to
 * the pixels follows OpenMV's imlib (MIT), as compiled for the K210.
 */

#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "k_quirc.h"
#include "mbedtls/platform_util.h"
#include "mod_image.h"
#include "py/mperrno.h"
#include "py/objstr.h"
#include "py/stream.h"
#include "py/runtime.h"
#include "py/unicode.h"

#define MAX_SIDE (1024)
#define GRAY(img) ((uint8_t *)(img)->pixels)
#define RGB(img) ((uint16_t *)(img)->pixels)

// From the K210 firmware, indexed by pixels in the byte order of the panel
extern const int8_t lab_table[196608];

/****************************** Helpers ******************************/

typedef struct {
    int x, y, w, h;
} rect_t;

static size_t image_size(const krux_image_t *self) {
    return (size_t)self->w * self->h * (self->gray ? 1 : 2);
}

static void set_pixel(krux_image_t *img, int x, int y, int color) {
    if (x < 0 || y < 0 || x >= img->w || y >= img->h) {
        return;
    }
    if (img->gray) {
        GRAY(img)[y * img->w + x] = color;
    } else {
        RGB(img)[y * img->w + x] = color;
    }
}

// The roi argument cut to the image, or the whole image without one
static rect_t get_roi(const krux_image_t *img, mp_obj_t roi) {
    if (roi == mp_const_none) {
        return (rect_t){ 0, 0, img->w, img->h };
    }
    mp_obj_t *items;
    mp_obj_get_array_fixed_n(roi, 4, &items);
    int v[4];
    for (int i = 0; i < 4; i++) {
        v[i] = mp_obj_get_int(items[i]);
        if (v[i] < -MAX_SIDE || v[i] > MAX_SIDE) {
            mp_raise_ValueError(MP_ERROR_TEXT("bad roi"));
        }
    }
    const int x0 = MAX(v[0], 0), y0 = MAX(v[1], 0);
    const int x1 = MIN(v[0] + v[2], img->w), y1 = MIN(v[1] + v[3], img->h);
    if (x1 <= x0 || y1 <= y0) {
        mp_raise_ValueError(MP_ERROR_TEXT("roi is outside the image"));
    }
    return (rect_t){ x0, y0, x1 - x0, y1 - y0 };
}

static void need_gray(const krux_image_t *img) {
    if (!img->gray) {
        mp_raise_ValueError(MP_ERROR_TEXT("needs a grayscale image"));
    }
}

static void count_levels(const krux_image_t *img, rect_t r, uint32_t bins[256]) {
    memset(bins, 0, 256 * sizeof(bins[0]));
    for (int y = r.y; y < r.y + r.h; y++) {
        const uint8_t *row = GRAY(img) + y * img->w;
        for (int x = r.x; x < r.x + r.w; x++) {
            bins[row[x]]++;
        }
    }
}

/****************************** QR codes ******************************/

typedef struct {
    mp_obj_base_t base;
    mp_obj_t payload;
} qrcode_obj_t;

static mp_obj_t qrcode_payload(mp_obj_t self) {
    return ((qrcode_obj_t *)MP_OBJ_TO_PTR(self))->payload;
}
static MP_DEFINE_CONST_FUN_OBJ_1(qrcode_payload_obj, qrcode_payload);

static const mp_rom_map_elem_t qrcode_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_payload), MP_ROM_PTR(&qrcode_payload_obj) },
};
static MP_DEFINE_CONST_DICT(qrcode_locals, qrcode_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(qrcode_type, MP_QSTR_qrcode, MP_TYPE_FLAG_NONE, locals_dict, &qrcode_locals);

// Kept between frames: it adapts its threshold to the ones before
static k_quirc_t *decoder;

void krux_image_release_decoder(void) {
    k_quirc_destroy(decoder);
    decoder = NULL;
}

// find_qrcodes(roi=None, find_inverted=False). Always scans the whole image.
static mp_obj_t image_find_qrcodes(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    const krux_image_t *self = MP_OBJ_TO_PTR(pos_args[0]);
    const mp_map_elem_t *inverted = mp_map_lookup(kw_args, MP_OBJ_NEW_QSTR(MP_QSTR_find_inverted), MP_MAP_LOOKUP);
    mp_obj_t found = mp_obj_new_list(0, NULL);

    if (self->luma == NULL) {
        mp_raise_ValueError(MP_ERROR_TEXT("not a camera image"));
    }
    if (decoder == NULL) {
        decoder = k_quirc_new();
    }
    uint8_t *pixels = NULL;
    if (decoder != NULL && k_quirc_resize(decoder, self->luma_w, self->luma_h) == 0) {
        pixels = k_quirc_begin(decoder, NULL, NULL);
    }
    if (pixels == NULL) {
        mp_raise_OSError(MP_ENOMEM);
    }
    memcpy(pixels, self->luma, self->luma_w * self->luma_h);
    k_quirc_end(decoder, inverted != NULL && mp_obj_is_true(inverted->value));

    k_quirc_result_t *result = m_new_obj(k_quirc_result_t); // too big for the stack
    const int count = k_quirc_count(decoder);
    for (int i = 0; i < count; i++) {
        if (k_quirc_decode(decoder, i, result) != K_QUIRC_SUCCESS || !result->valid) {
            continue;
        }
        const char *data = (const char *)result->data.payload;
        const size_t len = result->data.payload_len;
        qrcode_obj_t *code = mp_obj_malloc(qrcode_obj_t, &qrcode_type);
        // MaixPy always makes a str, even an invalid one, and Krux turns those
        // into bytes. Here a str has to be valid, so they are bytes already.
        code->payload = unicode_encoding_check(MP_ENCODING_UTF8, (const byte *)data, len) ? mp_obj_new_str(data, len) : mp_obj_new_bytes((const byte *)data, len);
        mp_obj_list_append(found, MP_OBJ_FROM_PTR(code));
    }
    mbedtls_platform_zeroize(result, sizeof(*result));
    m_del_obj(k_quirc_result_t, result);
    return found;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_find_qrcodes_obj, 1, image_find_qrcodes);

/****************************** Statistics ******************************/

typedef struct {
    mp_obj_base_t base;
    int stdev[3]; // L, A and B channels, of colour images
    int median;   // of grayscale images
} statistics_obj_t;

static mp_obj_t statistics_l_stdev(mp_obj_t self) {
    return mp_obj_new_int(((statistics_obj_t *)MP_OBJ_TO_PTR(self))->stdev[0]);
}
static MP_DEFINE_CONST_FUN_OBJ_1(statistics_l_stdev_obj, statistics_l_stdev);

static mp_obj_t statistics_a_stdev(mp_obj_t self) {
    return mp_obj_new_int(((statistics_obj_t *)MP_OBJ_TO_PTR(self))->stdev[1]);
}
static MP_DEFINE_CONST_FUN_OBJ_1(statistics_a_stdev_obj, statistics_a_stdev);

static mp_obj_t statistics_b_stdev(mp_obj_t self) {
    return mp_obj_new_int(((statistics_obj_t *)MP_OBJ_TO_PTR(self))->stdev[2]);
}
static MP_DEFINE_CONST_FUN_OBJ_1(statistics_b_stdev_obj, statistics_b_stdev);

static mp_obj_t statistics_median(mp_obj_t self) {
    return mp_obj_new_int(((statistics_obj_t *)MP_OBJ_TO_PTR(self))->median);
}
static MP_DEFINE_CONST_FUN_OBJ_1(statistics_median_obj, statistics_median);

static const mp_rom_map_elem_t statistics_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_median), MP_ROM_PTR(&statistics_median_obj) },
    { MP_ROM_QSTR(MP_QSTR_l_stdev), MP_ROM_PTR(&statistics_l_stdev_obj) },
    { MP_ROM_QSTR(MP_QSTR_a_stdev), MP_ROM_PTR(&statistics_a_stdev_obj) },
    { MP_ROM_QSTR(MP_QSTR_b_stdev), MP_ROM_PTR(&statistics_b_stdev_obj) },
};
static MP_DEFINE_CONST_DICT(statistics_locals, statistics_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(statistics_type, MP_QSTR_statistics, MP_TYPE_FLAG_NONE, locals_dict, &statistics_locals);

// get_statistics(roi=None)
static mp_obj_t image_get_statistics(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_roi, MP_ARG_KW_ONLY | MP_ARG_OBJ, { .u_rom_obj = MP_ROM_NONE } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args - 1, pos_args + 1, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    const krux_image_t *self = MP_OBJ_TO_PTR(pos_args[0]);
    const rect_t r = get_roi(self, args[0].u_obj);
    const int total = r.w * r.h;
    statistics_obj_t *stats = mp_obj_malloc(statistics_obj_t, &statistics_type);
    memset(stats->stdev, 0, sizeof(stats->stdev));
    stats->median = 0;
    if (self->gray) {
        uint32_t bins[256];
        count_levels(self, r, bins);
        for (int below = bins[0]; below * 2 < total; below += bins[stats->median]) {
            stats->median++;
        }
        return MP_OBJ_FROM_PTR(stats);
    }
    int64_t sum[3] = { 0 }, squares[3] = { 0 };
    for (int y = r.y; y < r.y + r.h; y++) {
        const uint16_t *row = RGB(self) + y * self->w;
        for (int x = r.x; x < r.x + r.w; x++) {
            const int8_t *lab = &lab_table[row[x] * 3];
            for (int c = 0; c < 3; c++) {
                sum[c] += lab[c];
                squares[c] += lab[c] * lab[c];
            }
        }
    }
    for (int c = 0; c < 3; c++) {
        const double mean = (double)sum[c] / total;
        stats->stdev[c] = (int)(sqrt(fmax((double)squares[c] / total - mean * mean, 0)) + 0.5);
    }
    return MP_OBJ_FROM_PTR(stats);
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_get_statistics_obj, 1, image_get_statistics);

/****************************** Threshold ******************************/

// Both the histogram and its threshold: only their final value matters
typedef struct {
    mp_obj_base_t base;
    int value;
} threshold_obj_t;

static mp_obj_t threshold_value(mp_obj_t self) {
    return MP_OBJ_NEW_SMALL_INT(((threshold_obj_t *)MP_OBJ_TO_PTR(self))->value);
}
static MP_DEFINE_CONST_FUN_OBJ_1(threshold_value_obj, threshold_value);

static mp_obj_t histogram_get_threshold(mp_obj_t self) {
    return self;
}
static MP_DEFINE_CONST_FUN_OBJ_1(histogram_get_threshold_obj, histogram_get_threshold);

static const mp_rom_map_elem_t threshold_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_get_threshold), MP_ROM_PTR(&histogram_get_threshold_obj) },
    { MP_ROM_QSTR(MP_QSTR_value), MP_ROM_PTR(&threshold_value_obj) },
};
static MP_DEFINE_CONST_DICT(threshold_locals, threshold_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(threshold_type, MP_QSTR_histogram, MP_TYPE_FLAG_NONE, locals_dict, &threshold_locals);

// The level that best splits the pixels in two groups (Otsu)
static int otsu(const uint32_t bins[256], int total) {
    double all = 0, below = 0, weighted = 0, best = 0;
    int level = 0;
    for (int i = 0; i < 256; i++) {
        all += (double)i * bins[i];
    }
    for (int i = 0; i < 255; i++) {
        below += bins[i];
        weighted += (double)i * bins[i];
        if (below == 0 || below == total) {
            continue;
        }
        const double d = below * all - total * weighted;
        const double variance = d * d / (below * (total - below));
        if (variance > best) {
            best = variance;
            level = i;
        }
    }
    return level;
}

// get_histogram(roi=None)
static mp_obj_t image_get_histogram(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_roi, MP_ARG_KW_ONLY | MP_ARG_OBJ, { .u_rom_obj = MP_ROM_NONE } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args - 1, pos_args + 1, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    const krux_image_t *self = MP_OBJ_TO_PTR(pos_args[0]);
    need_gray(self);
    const rect_t r = get_roi(self, args[0].u_obj);
    uint32_t bins[256];
    count_levels(self, r, bins);
    threshold_obj_t *result = mp_obj_malloc(threshold_obj_t, &threshold_type);
    result->value = otsu(bins, r.w * r.h);
    return MP_OBJ_FROM_PTR(result);
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_get_histogram_obj, 1, image_get_histogram);

/****************************** Blobs ******************************/

typedef struct {
    mp_obj_base_t base;
    rect_t rect;
} blob_obj_t;

static mp_obj_t blob_rect(mp_obj_t self_in) {
    const rect_t *r = &((blob_obj_t *)MP_OBJ_TO_PTR(self_in))->rect;
    const mp_obj_t items[4] = {
        MP_OBJ_NEW_SMALL_INT(r->x), MP_OBJ_NEW_SMALL_INT(r->y), MP_OBJ_NEW_SMALL_INT(r->w), MP_OBJ_NEW_SMALL_INT(r->h)
    };
    return mp_obj_new_tuple(4, items);
}
static MP_DEFINE_CONST_FUN_OBJ_1(blob_rect_obj, blob_rect);

static const mp_rom_map_elem_t blob_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_rect), MP_ROM_PTR(&blob_rect_obj) },
};
static MP_DEFINE_CONST_DICT(blob_locals, blob_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(blob_type, MP_QSTR_blob, MP_TYPE_FLAG_NONE, locals_dict, &blob_locals);

// thresholds is [(low, high)], with a single range
static void get_range(mp_obj_t thresholds, int *low, int *high) {
    mp_obj_t *ranges, *limits;
    mp_obj_get_array_fixed_n(thresholds, 1, &ranges);
    mp_obj_get_array_fixed_n(ranges[0], 2, &limits);
    *low = mp_obj_get_int(limits[0]);
    *high = mp_obj_get_int(limits[1]);
}

// find_blobs(thresholds, x_stride=2, y_stride=1, area_threshold=10,
// pixels_threshold=10): areas of touching pixels within the threshold. Only
// those that cover one of the points visited, x_stride and y_stride apart, are
// seen.
static mp_obj_t image_find_blobs(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_thresholds, ARG_x_stride, ARG_y_stride, ARG_area_threshold, ARG_pixels_threshold };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_thresholds, MP_ARG_REQUIRED | MP_ARG_OBJ, { .u_obj = MP_OBJ_NULL } },
        { MP_QSTR_x_stride, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 2 } },
        { MP_QSTR_y_stride, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 1 } },
        { MP_QSTR_area_threshold, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 10 } },
        { MP_QSTR_pixels_threshold, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 10 } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args - 1, pos_args + 1, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    const krux_image_t *self = MP_OBJ_TO_PTR(pos_args[0]);
    need_gray(self);
    const int x_stride = args[ARG_x_stride].u_int, y_stride = args[ARG_y_stride].u_int;
    if (x_stride < 1 || y_stride < 1) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad stride"));
    }
    int low, high;
    get_range(args[ARG_thresholds].u_obj, &low, &high);

    // Pixels still to visit. Each one enters the queue once, when it is cleared.
    const int w = self->w, h = self->h;
    uint8_t *wanted = m_new(uint8_t, w * h);
    uint32_t *queue = m_new(uint32_t, w * h);
    for (int i = 0; i < w * h; i++) {
        wanted[i] = GRAY(self)[i] >= low && GRAY(self)[i] <= high;
    }
    mp_obj_t found = mp_obj_new_list(0, NULL);
    for (int y = 0; y < h; y += y_stride) {
        for (int x = y % x_stride; x < w; x += x_stride) {
            if (!wanted[y * w + x]) {
                continue;
            }
            int x1 = x, y1 = y, x2 = x, y2 = y, head = 0, tail = 0;
            wanted[y * w + x] = 0;
            queue[tail++] = y * w + x;
            while (head < tail) {
                const int at = queue[head++], px = at % w, py = at / w;
                x1 = MIN(x1, px);
                x2 = MAX(x2, px);
                y1 = MIN(y1, py);
                y2 = MAX(y2, py);
                #define VISIT(inside, next) \
                    if ((inside) && wanted[next]) { \
                        wanted[next] = 0; \
                        queue[tail++] = (next); \
                    }
                VISIT(px > 0, at - 1);
                VISIT(px < w - 1, at + 1);
                VISIT(py > 0, at - w);
                VISIT(py < h - 1, at + w);
                #undef VISIT
            }
            const rect_t rect = { x1, y1, x2 - x1, y2 - y1 };
            if (rect.w * rect.h >= args[ARG_area_threshold].u_int && tail >= args[ARG_pixels_threshold].u_int) {
                blob_obj_t *blob = mp_obj_malloc(blob_obj_t, &blob_type);
                blob->rect = rect;
                mp_obj_list_append(found, MP_OBJ_FROM_PTR(blob));
            }
        }
    }
    m_del(uint32_t, queue, w * h);
    m_del(uint8_t, wanted, w * h);
    return found;
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_find_blobs_obj, 2, image_find_blobs);

/****************************** Drawing ******************************/

// Shapes take their coordinates one by one or in a tuple, and then color=white,
// thickness=1 and, the rectangle, fill=False. A color is a number as in the lcd
// module, of which grayscale images take the lowest byte.
typedef struct {
    int at[4], color, thickness;
    bool fill;
} shape_t;

static shape_t get_shape(size_t n_args, const mp_obj_t *args, mp_map_t *kw_args) {
    shape_t shape = { .color = 0xFFFF, .thickness = 1 };
    mp_obj_t *items = (mp_obj_t *)args + 1;
    size_t used = 5;
    if (mp_obj_is_type(args[1], &mp_type_tuple) || mp_obj_is_type(args[1], &mp_type_list)) {
        mp_obj_get_array_fixed_n(args[1], 4, &items);
        used = 2;
    } else if (n_args < used) {
        mp_raise_TypeError(MP_ERROR_TEXT("needs 4 coordinates"));
    }
    for (int i = 0; i < 4; i++) {
        shape.at[i] = mp_obj_get_int(items[i]);
        if (shape.at[i] < -MAX_SIDE || shape.at[i] > MAX_SIDE) {
            mp_raise_ValueError(MP_ERROR_TEXT("too far from the image"));
        }
    }
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_color, MP_ARG_INT, { .u_int = 0xFFFF } },
        { MP_QSTR_thickness, MP_ARG_INT, { .u_int = 1 } },
        { MP_QSTR_fill, MP_ARG_BOOL, { .u_bool = false } },
    };
    mp_arg_val_t rest[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args - used, args + used, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, rest);
    shape.color = rest[0].u_int;
    shape.thickness = MIN(rest[1].u_int, MAX_SIDE);
    shape.fill = rest[2].u_bool;
    return shape;
}

static void fill(krux_image_t *img, int x0, int y0, int x1, int y1, int color) {
    for (int y = MAX(y0, 0); y <= MIN(y1, img->h - 1); y++) {
        for (int x = MAX(x0, 0); x <= MIN(x1, img->w - 1); x++) {
            set_pixel(img, x, y, color);
        }
    }
}

static mp_obj_t image_draw_rectangle(size_t n_args, const mp_obj_t *args, mp_map_t *kw_args) {
    krux_image_t *self = MP_OBJ_TO_PTR(args[0]);
    const shape_t s = get_shape(n_args, args, kw_args);
    const int x0 = s.at[0], y0 = s.at[1], x1 = x0 + s.at[2] - 1, y1 = y0 + s.at[3] - 1;
    if (s.fill) {
        fill(self, x0, y0, x1, y1, s.color);
    } else if (s.thickness > 0) {
        const int out = s.thickness / 2, in = (s.thickness - 1) / 2;
        fill(self, x0 - out, y0 - out, x1 + in, y0 + in, s.color);
        fill(self, x0 - out, y1 - out, x1 + in, y1 + in, s.color);
        fill(self, x0 - out, y0 - out, x0 + in, y1 + in, s.color);
        fill(self, x1 - out, y0 - out, x1 + in, y1 + in, s.color);
    }
    return args[0];
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_draw_rectangle_obj, 2, image_draw_rectangle);

static mp_obj_t image_draw_line(size_t n_args, const mp_obj_t *args, mp_map_t *kw_args) {
    krux_image_t *self = MP_OBJ_TO_PTR(args[0]);
    const shape_t s = get_shape(n_args, args, kw_args);
    int x = s.at[0], y = s.at[1];
    const int x1 = s.at[2], y1 = s.at[3];
    const int out = s.thickness / 2, in = (s.thickness - 1) / 2;
    const int dx = abs(x1 - x), sx = x < x1 ? 1 : -1;
    const int dy = abs(y1 - y), sy = y < y1 ? 1 : -1;
    int err = (dx > dy ? dx : -dy) / 2;
    while (s.thickness > 0) {
        fill(self, x - out, y - out, x + in, y + in, s.color);
        if (x == x1 && y == y1) {
            break;
        }
        const int e2 = err;
        if (e2 > -dx) {
            err -= dy;
            x += sx;
        }
        if (e2 < dy) {
            err += dx;
            y += sy;
        }
    }
    return args[0];
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_draw_line_obj, 2, image_draw_line);

// draw_image(other, x, y, x_scale=1, y_scale=1), for images of the same kind
static mp_obj_t image_draw_image(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_image, ARG_x, ARG_y, ARG_x_scale, ARG_y_scale };
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_image, MP_ARG_REQUIRED | MP_ARG_OBJ, { .u_obj = MP_OBJ_NULL } },
        { MP_QSTR_x, MP_ARG_REQUIRED | MP_ARG_INT, { .u_int = 0 } },
        { MP_QSTR_y, MP_ARG_REQUIRED | MP_ARG_INT, { .u_int = 0 } },
        { MP_QSTR_x_scale, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 1 } },
        { MP_QSTR_y_scale, MP_ARG_KW_ONLY | MP_ARG_INT, { .u_int = 1 } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all(n_args - 1, pos_args + 1, kw_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    krux_image_t *self = MP_OBJ_TO_PTR(pos_args[0]);
    if (!mp_obj_is_type(args[ARG_image].u_obj, &krux_image_type)) {
        mp_raise_TypeError(MP_ERROR_TEXT("not an image"));
    }
    const krux_image_t *other = MP_OBJ_TO_PTR(args[ARG_image].u_obj);
    const int sx = args[ARG_x_scale].u_int, sy = args[ARG_y_scale].u_int;
    if (other->gray != self->gray || sx < 1 || sy < 1 || sx > MAX_SIDE || sy > MAX_SIDE) {
        mp_raise_ValueError(MP_ERROR_TEXT("cannot draw this image"));
    }
    const int x0 = MAX(MIN(args[ARG_x].u_int, MAX_SIDE), 0), y0 = MAX(MIN(args[ARG_y].u_int, MAX_SIDE), 0);
    for (int y = y0; y < MIN(y0 + other->h * sy, self->h); y++) {
        for (int x = x0; x < MIN(x0 + other->w * sx, self->w); x++) {
            const int from = (y - y0) / sy * other->w + (x - x0) / sx;
            set_pixel(self, x, y, other->gray ? GRAY(other)[from] : RGB(other)[from]);
        }
    }
    return pos_args[0];
}
static MP_DEFINE_CONST_FUN_OBJ_KW(image_draw_image_obj, 1, image_draw_image);

static mp_obj_t image_clear(mp_obj_t self_in) {
    krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    memset(self->pixels, 0, image_size(self));
    return self_in;
}
static MP_DEFINE_CONST_FUN_OBJ_1(image_clear_obj, image_clear);

// set_pixel((x, y), color)
static mp_obj_t image_set_pixel(mp_obj_t self, mp_obj_t point, mp_obj_t color) {
    mp_obj_t *xy;
    mp_obj_get_array_fixed_n(point, 2, &xy);
    set_pixel(MP_OBJ_TO_PTR(self), mp_obj_get_int(xy[0]), mp_obj_get_int(xy[1]), mp_obj_get_int(color));
    return self;
}
static MP_DEFINE_CONST_FUN_OBJ_3(image_set_pixel_obj, image_set_pixel);

// get_pixel(x, y): None outside the image, as in MaixPy
static mp_obj_t image_get_pixel(mp_obj_t self_in, mp_obj_t x_in, mp_obj_t y_in) {
    const krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    const int x = mp_obj_get_int(x_in), y = mp_obj_get_int(y_in);
    need_gray(self);
    if (x < 0 || y < 0 || x >= self->w || y >= self->h) {
        return mp_const_none;
    }
    return MP_OBJ_NEW_SMALL_INT(GRAY(self)[y * self->w + x]);
}
static MP_DEFINE_CONST_FUN_OBJ_3(image_get_pixel_obj, image_get_pixel);

/****************************** Conversion ******************************/

// Both work on the image itself
static mp_obj_t image_to_grayscale(mp_obj_t self_in) {
    krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    if (!self->gray) {
        // The result takes the first half of the same memory
        for (int i = 0; i < self->w * self->h; i++) {
            const uint16_t p = __builtin_bswap16(RGB(self)[i]);
            const int red = (p >> 11) * 255 / 31, green = ((p >> 5) & 0x3F) * 255 / 63, blue = (p & 0x1F) * 255 / 31;
            GRAY(self)[i] = (red * 77 + green * 150 + blue * 29) >> 8;
        }
        self->gray = true;
    }
    return self_in;
}
static MP_DEFINE_CONST_FUN_OBJ_1(image_to_grayscale_obj, image_to_grayscale);

static mp_obj_t image_binary(mp_obj_t self_in, mp_obj_t thresholds) {
    krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    need_gray(self);
    int low, high;
    get_range(thresholds, &low, &high);
    for (int i = 0; i < self->w * self->h; i++) {
        GRAY(self)[i] = GRAY(self)[i] >= low && GRAY(self)[i] <= high ? 255 : 0;
    }
    return self_in;
}
static MP_DEFINE_CONST_FUN_OBJ_2(image_binary_obj, image_binary);

static void put32(uint8_t *out, uint32_t value) {
    for (int i = 0; i < 4; i++) {
        out[i] = value >> (8 * i);
    }
}

// save(path): a BMP file with 16 bits per pixel, as in MaixPy
static mp_obj_t image_save(mp_obj_t self_in, mp_obj_t path) {
    const krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    const uint32_t row_bytes = (self->w * 2 + 3) & ~3, data_size = row_bytes * self->h;
    uint8_t header[14 + 40 + 12] = { 'B', 'M' };
    put32(header + 2, sizeof(header) + data_size);
    put32(header + 10, sizeof(header));
    put32(header + 14, 40);
    put32(header + 18, self->w);
    put32(header + 22, -self->h); // from the top down
    header[26] = 1;
    header[28] = 16;
    put32(header + 30, 3); // the bit masks below tell the color format
    put32(header + 34, data_size);
    put32(header + 54, 0x1F << 11);
    put32(header + 58, 0x3F << 5);
    put32(header + 62, 0x1F);

    uint8_t *row = m_new0(uint8_t, row_bytes);
    mp_obj_t open_args[2] = { path, MP_OBJ_NEW_QSTR(MP_QSTR_wb) };
    mp_obj_t file = mp_call_function_n_kw(mp_load_global(MP_QSTR_open), 2, 0, open_args);
    int err = 0;
    mp_stream_rw(file, header, sizeof(header), &err, MP_STREAM_RW_WRITE);
    for (int y = 0; y < self->h && err == 0; y++) {
        for (int x = 0; x < self->w; x++) {
            const int at = y * self->w + x;
            const uint16_t p = self->gray ? krux_gray_to_rgb565(GRAY(self)[at]) : RGB(self)[at];
            row[2 * x] = p >> 8; // the panel has the high byte first, the file last
            row[2 * x + 1] = p;
        }
        mp_stream_rw(file, row, row_bytes, &err, MP_STREAM_RW_WRITE);
    }
    mp_stream_close(file);
    m_del(uint8_t, row, row_bytes);
    if (err != 0) {
        mp_raise_OSError(err);
    }
    return self_in;
}
static MP_DEFINE_CONST_FUN_OBJ_2(image_save_obj, image_save);

/****************************** Image ******************************/

// Image(size=(w, h)): a black colour image. copy_to_fb is accepted for MaixPy.
static mp_obj_t image_make_new(const mp_obj_type_t *type, size_t n_args, size_t n_kw, const mp_obj_t *all_args) {
    static const mp_arg_t allowed_args[] = {
        { MP_QSTR_size, MP_ARG_REQUIRED | MP_ARG_KW_ONLY | MP_ARG_OBJ, { .u_obj = MP_OBJ_NULL } },
        { MP_QSTR_copy_to_fb, MP_ARG_KW_ONLY | MP_ARG_BOOL, { .u_bool = false } },
    };
    mp_arg_val_t args[MP_ARRAY_SIZE(allowed_args)];
    mp_arg_parse_all_kw_array(n_args, n_kw, all_args, MP_ARRAY_SIZE(allowed_args), allowed_args, args);
    mp_obj_t *size;
    mp_obj_get_array_fixed_n(args[0].u_obj, 2, &size);
    const int w = mp_obj_get_int(size[0]), h = mp_obj_get_int(size[1]);
    if (w < 1 || h < 1 || w > MAX_SIDE || h > MAX_SIDE) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad image size"));
    }
    krux_image_t *self = mp_obj_malloc(krux_image_t, type);
    self->w = w;
    self->h = h;
    self->gray = false;
    self->luma = NULL;
    self->luma_w = self->luma_h = 0;
    self->pixels = NULL;
    self->pixels = m_new0(uint16_t, w * h);
    return MP_OBJ_FROM_PTR(self);
}

static mp_obj_t image_width(mp_obj_t self) {
    return MP_OBJ_NEW_SMALL_INT(((krux_image_t *)MP_OBJ_TO_PTR(self))->w);
}
static MP_DEFINE_CONST_FUN_OBJ_1(image_width_obj, image_width);

static mp_obj_t image_height(mp_obj_t self) {
    return MP_OBJ_NEW_SMALL_INT(((krux_image_t *)MP_OBJ_TO_PTR(self))->h);
}
static MP_DEFINE_CONST_FUN_OBJ_1(image_height_obj, image_height);

static mp_obj_t image_to_bytes(mp_obj_t self_in) {
    const krux_image_t *self = MP_OBJ_TO_PTR(self_in);
    return mp_obj_new_bytes(self->pixels, image_size(self));
}
static MP_DEFINE_CONST_FUN_OBJ_1(image_to_bytes_obj, image_to_bytes);

static const mp_rom_map_elem_t image_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_width), MP_ROM_PTR(&image_width_obj) },
    { MP_ROM_QSTR(MP_QSTR_height), MP_ROM_PTR(&image_height_obj) },
    { MP_ROM_QSTR(MP_QSTR_to_bytes), MP_ROM_PTR(&image_to_bytes_obj) },
    { MP_ROM_QSTR(MP_QSTR_find_qrcodes), MP_ROM_PTR(&image_find_qrcodes_obj) },
    { MP_ROM_QSTR(MP_QSTR_get_statistics), MP_ROM_PTR(&image_get_statistics_obj) },
    { MP_ROM_QSTR(MP_QSTR_get_histogram), MP_ROM_PTR(&image_get_histogram_obj) },
    { MP_ROM_QSTR(MP_QSTR_find_blobs), MP_ROM_PTR(&image_find_blobs_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_rectangle), MP_ROM_PTR(&image_draw_rectangle_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_line), MP_ROM_PTR(&image_draw_line_obj) },
    { MP_ROM_QSTR(MP_QSTR_draw_image), MP_ROM_PTR(&image_draw_image_obj) },
    { MP_ROM_QSTR(MP_QSTR_clear), MP_ROM_PTR(&image_clear_obj) },
    { MP_ROM_QSTR(MP_QSTR_set_pixel), MP_ROM_PTR(&image_set_pixel_obj) },
    { MP_ROM_QSTR(MP_QSTR_get_pixel), MP_ROM_PTR(&image_get_pixel_obj) },
    { MP_ROM_QSTR(MP_QSTR_to_grayscale), MP_ROM_PTR(&image_to_grayscale_obj) },
    { MP_ROM_QSTR(MP_QSTR_binary), MP_ROM_PTR(&image_binary_obj) },
    { MP_ROM_QSTR(MP_QSTR_save), MP_ROM_PTR(&image_save_obj) },
};
static MP_DEFINE_CONST_DICT(image_locals, image_locals_table);

MP_DEFINE_CONST_OBJ_TYPE(krux_image_type, MP_QSTR_Image, MP_TYPE_FLAG_NONE, make_new, image_make_new, locals_dict, &image_locals);

static const mp_rom_map_elem_t image_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_image) },
    { MP_ROM_QSTR(MP_QSTR_Image), MP_ROM_PTR(&krux_image_type) },
};
static MP_DEFINE_CONST_DICT(image_globals, image_globals_table);

const mp_obj_module_t krux_image_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&image_globals,
};
MP_REGISTER_MODULE(MP_QSTR_image, krux_image_module);
