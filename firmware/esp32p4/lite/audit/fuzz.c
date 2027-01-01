/*
 * Attacks the C code that reads what the camera sees, on a PC, with the address and
 * undefined behaviour sanitizers. fuzz.sh builds and runs it.
 *
 * qr: codes drawn by hand, of any version, level and mask, whose error correction is valid
 *     and whose content is not what a generator would write. Some are damaged after it.
 * ur: UR parts with a valid CRC and any CBOR inside, in any order, to one decoder.
 * cbor: damaged CBOR to each of the readers that Krux calls with a finished UR.
 */
#include "../../../MaixPy/components/micropython/port/src/qrcode/qrcodegen/qrcodegen.c"

#include <signal.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

#include "bytewords.h"
#include "k_quirc.h"
#include "types/bip39.h"
#include "types/bytes_type.h"
#include "types/output.h"
#include "types/psbt.h"
#include "ur_decoder.h"
#include "ur_encoder.h"

static uint64_t state;

static uint32_t rnd(uint32_t below) {
    state ^= state << 13;
    state ^= state >> 7;
    state ^= state << 17;
    return (uint32_t)(state >> 32) % below;
}

static uint8_t odd_byte(void) {
    static const uint8_t bytes[] = {0, 1, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x1F, 0x58, 0x59,
        0x5A, 0x5B, 0x5F, 0x7F, 0x80, 0x9B, 0x9F, 0xBB, 0xBF, 0xD9, 0xFB, 0xFF};
    return rnd(2) ? rnd(256) : bytes[rnd(sizeof(bytes))];
}

/* QR codes */

#define MAX_SIDE (125 * 4 + 40)
static uint8_t code[qrcodegen_BUFFER_LEN_MAX], temp[qrcodegen_BUFFER_LEN_MAX];
static uint8_t view[MAX_SIDE * MAX_SIDE];
static unsigned long decoded, refused, kinds[16];

static void content(uint8_t *data, int size) {
    int bits = 0;
    memset(data, 0, size);
    while (bits < size * 8 - 48) {
        if (rnd(8) == 0) { // anything at all
            while (bits < size * 8 - 8) {
                appendBitsToBuffer(rnd(256), 8, data, &bits);
            }
            break;
        }
        // A segment of any mode, whose length may be more than what follows
        appendBitsToBuffer(rnd(3) ? 1 << rnd(4) : rnd(16), 4, data, &bits);
        const int width = 8 + 2 * rnd(5);
        appendBitsToBuffer(rnd(2) ? rnd(1 << width) : rnd(40), width, data, &bits);
        for (int n = rnd(40); n > 0 && bits < size * 8 - 48; n--) {
            appendBitsToBuffer(rnd(4) ? rnd(256) : 255, 8, data, &bits);
        }
    }
}

static void attack_qr(k_quirc_t *decoder) {
    // Above 25 it is not decoded, but the decoder has to say so
    const int version = 1 + rnd(27), ecc = rnd(4), mask = rnd(8);
    memset(code, 0, sizeof(code));
    content(code, getNumDataCodewords(version, ecc));
    addEccAndInterleave(code, version, ecc, temp);
    initializeFunctionModules(version, code);
    drawCodewords(temp, getNumRawDataModules(version) / 8, code);
    drawWhiteFunctionModules(code, version);
    initializeFunctionModules(version, temp);
    applyMask(temp, code, mask);
    drawFormatBits(ecc, mask, code);

    const int modules = version * 4 + 17, cell = 2 + rnd(3), side = modules * cell + 40;
    const bool inverted = rnd(4) == 0;
    memset(view, 255, side * side);
    for (int n = rnd(4) ? 0 : rnd(60); n > 0; n--) {
        const int x = rnd(modules), y = rnd(modules);
        setModule(code, x, y, !getModule(code, x, y));
    }
    for (int y = 0; y < modules * cell; y++) {
        for (int x = 0; x < modules * cell; x++) {
            view[(y + 20) * side + x + 20] = getModule(code, x / cell, y / cell) ? 0 : 255;
        }
    }
    for (int n = rnd(4) ? 0 : rnd(4000); n > 0; n--) {
        view[rnd(side * side)] = rnd(256);
    }
    int w, h;
    if (k_quirc_resize(decoder, side, side) < 0) {
        abort();
    }
    uint8_t *image = k_quirc_begin(decoder, &w, &h);
    for (int i = 0; i < side * side; i++) {
        image[i] = inverted ? 255 - view[i] : view[i];
    }
    k_quirc_end(decoder, true);
    for (int i = 0; i < k_quirc_count(decoder); i++) {
        static k_quirc_result_t result;
        const k_quirc_error_t error = k_quirc_decode(decoder, i, &result);
        if (error == K_QUIRC_SUCCESS) {
            if (result.data.payload_len < 0 || result.data.payload_len >= K_QUIRC_MAX_PAYLOAD) {
                printf("payload of %d bytes\n", result.data.payload_len);
                abort();
            }
            decoded++;
        } else {
            refused++;
            kinds[error]++;
        }
    }
}

/* CBOR and UR */

static size_t cbor_number(uint8_t *to, uint8_t major, uint64_t value, int width) {
    if (width == 0) {
        to[0] = major << 5 | (value & 31);
        return 1;
    }
    to[0] = major << 5 | (23 + width);
    const int bytes = 1 << (width - 1);
    for (int i = 0; i < bytes; i++) {
        to[1 + i] = value >> 8 * (bytes - 1 - i);
    }
    return 1 + bytes;
}

static uint64_t odd_number(void) {
    switch (rnd(5)) {
        case 0:
            return rnd(24);
        case 1:
            return rnd(4096);
        case 2:
            return (uint64_t)1 << rnd(64);
        case 3:
            return ((uint64_t)1 << rnd(64)) - 1;
        default:
            return (uint64_t)rnd(0xFFFFFFFF) << 32 | rnd(0xFFFFFFFF);
    }
}

static size_t damage(uint8_t *data, size_t len, size_t room) {
    for (int n = rnd(4); n > 0 && len; n--) {
        const size_t at = rnd(len), count = 1 + rnd(16);
        switch (rnd(4)) {
            case 0:
                data[at] = odd_byte();
                break;
            case 1:
                data[at] ^= 1 << rnd(8);
                break;
            case 2:
                len = at;
                break;
            default:
                if (len + count <= room) {
                    memmove(data + at + count, data + at, len - at);
                    len += count;
                }
        }
    }
    return len;
}

// Nested maps, arrays, tags and strings, as in the output and key types
static size_t tree(uint8_t *to, size_t room, int depth) {
    if (room < 24) {
        return cbor_number(to, 0, 1, 0);
    }
    static const uint16_t tags[] = {303, 304, 305, 306, 307, 308, 309, 310, 311, 400, 401,
        402, 403, 404, 405, 406, 407, 408, 409, 410, 37};
    const int kind = depth ? rnd(7) : 0;
    size_t len = 0;
    int items = rnd(6);
    switch (kind) {
        case 2:
        case 3:
            items = rnd(60);
            len = cbor_number(to, kind, rnd(20) ? items : odd_number(), 2);
            for (int i = 0; i < items && len < room; i++) {
                to[len++] = odd_byte();
            }
            return len;
        case 4:
            len = cbor_number(to, 4, rnd(20) ? items : odd_number(), 1);
            break;
        case 5:
            len = cbor_number(to, 5, rnd(20) ? items : odd_number(), 1);
            for (int i = 0; i < items && len + 40 < room; i++) {
                len += cbor_number(to + len, 0, rnd(12), 0);
                len += tree(to + len, room - len, depth - 1);
            }
            return len;
        case 6:
            len = cbor_number(to, 6, rnd(20) ? tags[rnd(21)] : odd_number(), 2);
            return len + tree(to + len, room - len, depth - 1);
        default:
            return cbor_number(to, rnd(2), odd_number(), rnd(5));
    }
    for (int i = 0; i < items && len + 40 < room; i++) {
        len += tree(to + len, room - len, depth - 1);
    }
    return len;
}

// What an honest wallet sends, to be damaged later: 12 words or a key of a wallet
static size_t honest_cbor(uint8_t *to) {
    size_t len;
    if (rnd(2)) {
        static const char *words[] = {"abandon", "about", "zoo", "act"};
        len = cbor_number(to, 5, 2, 0);
        len += cbor_number(to + len, 0, 1, 0);
        len += cbor_number(to + len, 4, 12, 0);
        for (int i = 0; i < 12; i++) {
            const char *word = words[rnd(4)];
            len += cbor_number(to + len, 3, strlen(word), 0);
            memcpy(to + len, word, strlen(word));
            len += strlen(word);
        }
        memcpy(to + len, "\x02\x62" "en", 4);
        return len + 4;
    }
    static const int kinds[][2] = {{404, 0}, {409, 0}, {403, 0}, {400, 404}, {401, 407}};
    const int kind = rnd(5);
    len = rnd(2) ? cbor_number(to, 6, 308, 2) : 0;
    len += cbor_number(to + len, 6, kinds[kind][0], 2);
    if (kinds[kind][1]) {
        len += cbor_number(to + len, 6, kinds[kind][1], 2);
    }
    int keys = 1;
    if (kinds[kind][1] == 407) {
        keys = 1 + rnd(4);
        len += cbor_number(to + len, 5, 2, 0);
        len += cbor_number(to + len, 0, 1, 0);
        len += cbor_number(to + len, 0, 1 + rnd(keys), 0);
        len += cbor_number(to + len, 0, 2, 0);
        len += cbor_number(to + len, 4, keys, 0);
    }
    while (keys--) {
        len += cbor_number(to + len, 6, 303, 2);
        len += cbor_number(to + len, 5, 3, 0);
        len += cbor_number(to + len, 0, 3, 0);
        len += cbor_number(to + len, 2, 33, 1);
        to[len] = 2;
        for (int i = 1; i < 33; i++) {
            to[len + i] = rnd(256);
        }
        len += 33;
        len += cbor_number(to + len, 0, 4, 0);
        len += cbor_number(to + len, 2, 32, 1);
        for (int i = 0; i < 32; i++) {
            to[len + i] = rnd(256);
        }
        len += 32;
        // m/84h/1h/0h from 73c5da0a
        static const uint8_t origin[] = {6, 0xD9, 1, 0x30, 0xA2, 1, 0x86, 0x18, 84, 0xF5, 1, 0xF5,
            0, 0xF5, 2, 0x1A, 0x73, 0xC5, 0xDA, 0x0A};
        memcpy(to + len, origin, sizeof(origin));
        len += sizeof(origin);
    }
    return len;
}

static unsigned long read_cbor[4];

static void attack_cbor(void) {
    uint8_t buffer[2048];
    size_t len;
    if (rnd(3) == 0) {
        len = honest_cbor(buffer);
    } else if (rnd(3)) {
        len = tree(buffer, sizeof(buffer) - 64, 1 + rnd(rnd(10) ? 6 : 60));
    } else {
        const size_t size = rnd(600);
        len = cbor_number(buffer, 2, size, 2);
        for (size_t i = 0; i < size; i++) {
            buffer[len++] = rnd(256);
        }
    }
    len = damage(buffer, len, sizeof(buffer));
    // On the heap and of the exact size, to notice one byte too many
    uint8_t *data = malloc(len ? len : 1);
    memcpy(data, buffer, len);
    psbt_data_t *psbt = psbt_from_cbor(data, len);
    bytes_data_t *bytes = bytes_from_cbor(data, len);
    bip39_data_t *words = bip39_from_cbor(data, len);
    output_data_t *output = output_from_cbor(data, len);
    read_cbor[0] += psbt != NULL;
    read_cbor[1] += bytes != NULL;
    read_cbor[2] += words != NULL;
    read_cbor[3] += output != NULL;
    if (psbt) {
        size_t size;
        volatile uint8_t sum = 0;
        const uint8_t *in = psbt_get_data(psbt, &size);
        for (size_t i = 0; i < size; i++) {
            sum += in[i];
        }
        psbt_free(psbt);
    }
    if (bytes) {
        bytes_free(bytes);
    }
    if (words) {
        bip39_free(words);
    }
    if (output) {
        char *text = output_descriptor(output, true);
        free(text);
        output_free(output);
    }
    free(data);
}

static unsigned long parts, finished, wrong;
static bool whole; // the attacker sent a message of its own, in one part

static void attack_ur(void) {
    ur_decoder_t *decoder = ur_decoder_new();
    uint8_t message[3000];
    const size_t size = 1 + rnd(rnd(2) ? 200 : sizeof(message) - 8);
    size_t len = cbor_number(message, 2, size, 2);
    for (size_t i = 0; i < size; i++) {
        message[len++] = rnd(256);
    }
    ur_encoder_t *encoder = ur_encoder_new("crypto-psbt", message, len, 10 + rnd(200), 0, 10);
    const int honest = rnd(10); // out of ten
    whole = false;
    for (int n = rnd(120); n > 0 && encoder; n--) {
        char *part = NULL;
        if ((int)rnd(10) < honest) {
            if (!ur_encoder_next_part(encoder, &part)) {
                break;
            }
            if (rnd(20) == 0) {
                part[rnd(strlen(part))] = 32 + rnd(95);
            }
        } else {
            uint8_t cbor[600];
            const uint64_t total = rnd(3) ? 1 + rnd(30) : odd_number();
            const uint64_t seq = rnd(3) ? 1 + rnd(200) : odd_number();
            size_t at = 0, piece = rnd(300);
            cbor[at++] = rnd(30) ? 0x85 : odd_byte();
            at += cbor_number(cbor + at, 0, seq, 3 + rnd(2));
            at += cbor_number(cbor + at, 0, total, 3 + rnd(2));
            at += cbor_number(cbor + at, 0, rnd(3) ? total * piece : odd_number(), 3 + rnd(2));
            at += cbor_number(cbor + at, 0, rnd(0xFFFFFFFF), 3);
            at += cbor_number(cbor + at, 2, rnd(10) ? piece : odd_number(), 2 + rnd(3));
            for (size_t i = 0; i < piece; i++) {
                cbor[at++] = rnd(256);
            }
            at = damage(cbor, at, sizeof(cbor));
            char *words = NULL;
            if (!at || !bytewords_encode(cbor, at, &words)) {
                continue;
            }
            const size_t room = strlen(words) + 100;
            part = malloc(room);
            if (rnd(10)) {
                snprintf(part, room, "ur:crypto-psbt/%llu-%llu/%s", (unsigned long long)seq,
                    (unsigned long long)total, words);
            } else {
                snprintf(part, room, "ur:crypto-psbt/%s", words);
                whole = true;
            }
            free(words);
        }
        // Exact size again
        char *exact = strdup(part);
        ur_decoder_receive_part(decoder, exact);
        ur_decoder_estimated_percent_complete(decoder);
        ur_decoder_estimated_percent_complete_weighted(decoder);
        free(exact);
        free(part);
        parts++;
        if (ur_decoder_state_is_terminal(ur_decoder_get_state(decoder))) {
            break;
        }
    }
    ur_result_t *result = ur_decoder_get_result(decoder);
    if (result) {
        finished++;
        if (honest == 9 && !whole && (result->cbor_len != len || memcmp(result->cbor_data, message, len))) {
            wrong++; // false parts mixed with the ones of an honest wallet
        }
    }
    if (encoder) {
        ur_encoder_free(encoder);
    }
    ur_decoder_free(decoder);
}

static void too_long(int signal) {
    (void)signal;
    static const char text[] = "one input took more than 20 seconds\n";
    if (write(1, text, sizeof(text) - 1)) {
        abort();
    }
}

int main(int argc, char **argv) {
    const char *what = argc > 1 ? argv[1] : "qr";
    const time_t end = time(NULL) + (argc > 2 ? atoi(argv[2]) : 10);
    const uint64_t seed = argc > 3 ? strtoull(argv[3], NULL, 0) : (uint64_t)time(NULL) << 20 ^ getpid();
    unsigned long count = 0;
    signal(SIGALRM, too_long);
    k_quirc_t *decoder = k_quirc_new();
    // One seed for each input, which it prints before it if asked for one only
    for (uint64_t n = argc > 4 ? strtoull(argv[4], NULL, 0) : 0; time(NULL) < end; n++, count++) {
        state = (seed + n + 1) * 0x9E3779B97F4A7C15u | 1;
        alarm(20);
        rnd(2);
        if (what[0] == 'q') {
            attack_qr(decoder);
        } else if (what[0] == 'u') {
            attack_ur();
        } else {
            attack_cbor();
        }
        if (argc > 4) {
            break;
        }
    }
    k_quirc_destroy(decoder);
    printf("%s, seed %llu: %lu inputs", what, (unsigned long long)seed, count);
    if (what[0] == 'q') {
        printf(", %lu codes read, %lu refused (", decoded, refused);
        for (int i = 0; i < 16; i++) {
            if (kinds[i]) {
                printf(" %s: %lu", k_quirc_strerror(i), kinds[i]);
            }
        }
        printf(" )");
    } else if (what[0] == 'u') {
        printf(", %lu parts, %lu messages complete, %lu of them wrong", parts, finished, wrong);
    } else {
        printf(", read as psbt %lu, bytes %lu, bip39 %lu, output %lu", read_cbor[0],
            read_cbor[1], read_cbor[2], read_cbor[3]);
    }
    printf("\n");
}
