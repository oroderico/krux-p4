// shannon: the K210 source, compiled as is. See krux_compat.h.
#include "../compat/krux_compat.h"

// It defines its own log2() and raises OSError with a string
#undef log2
#define log2 krux_shannon_log2
#define mp_raise_OSError(msg) mp_raise_OSError(MP_ENOMEM)
#include "../../../MaixPy/components/micropython/port/src/shannon/shannon.c"
#include "../compat/krux_compat_end.h"

MP_REGISTER_MODULE(MP_QSTR_shannon, shannon_module);
