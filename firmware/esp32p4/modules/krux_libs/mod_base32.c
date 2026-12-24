// base32: the K210 source, compiled as is. See krux_compat.h.
#include "../compat/krux_compat.h"
#include "../../../MaixPy/components/micropython/port/src/base32/base32.c"
#include "../compat/krux_compat_end.h"

MP_REGISTER_MODULE(MP_QSTR_base32, base32_user_cmodule);
