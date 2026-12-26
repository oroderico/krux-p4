/*
 * The MIT License (MIT)
 * Copyright (c) 2021-2026 Krux contributors
 *
 * _system: the way to restart without leaving secrets in the external RAM, which
 * keeps its contents. The images of the camera, which may show a seed or be what one
 * was made from, the picture on the screen, where the panel has no memory of its own,
 * and the Python heap, where Krux has its keys, are wiped first.
 *
 * It also takes the place of the Python console. The firmware has no compiler, so
 * MicroPython leaves these functions out, and still calls them if Krux ever ends.
 */

#include <string.h>

#include "camera_hw.h"
#include "esp_cache.h"
#include "esp_system.h"
#include "panel.h"
#include "py/mpstate.h"
#include "py/obj.h"
#include "py/runtime.h"
#include "shared/runtime/pyexec.h"

// No Python code can run after this starts, in any thread: it holds the GIL
static MP_NORETURN void wipe_and_restart(void) {
    krux_panel_wipe(); // first, as it may turn the screen off
    krux_camera_wipe(); // needs the heap as it is, for the interrupts meanwhile
    for (mp_state_mem_area_t *area = &MP_STATE_MEM(area); area != NULL; area = area->next) {
        const size_t size = area->gc_pool_end - area->gc_pool_start;
        memset(area->gc_pool_start, 0, size);
        // Out of the cache and into the RAM. It has no effect on internal RAM.
        esp_cache_msync(area->gc_pool_start, size,
            ESP_CACHE_MSYNC_FLAG_DIR_C2M | ESP_CACHE_MSYNC_FLAG_UNALIGNED);
    }
    esp_restart();
}

#if !MICROPY_ENABLE_COMPILER
int pyexec_raw_repl(void) {
    wipe_and_restart();
}

int pyexec_friendly_repl(void) {
    wipe_and_restart();
}
#endif

static mp_obj_t system_restart(void) {
    wipe_and_restart();
}
static MP_DEFINE_CONST_FUN_OBJ_0(system_restart_obj, system_restart);

static const mp_rom_map_elem_t system_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR__system) },
    { MP_ROM_QSTR(MP_QSTR_restart), MP_ROM_PTR(&system_restart_obj) },
};
static MP_DEFINE_CONST_DICT(system_globals, system_globals_table);

const mp_obj_module_t krux_system_module = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&system_globals,
};
MP_REGISTER_MODULE(MP_QSTR__system, krux_system_module);
