// base43: the K210 source, compiled as is. See krux_compat.h.
#include "../compat/krux_compat.h"
#include "../../../MaixPy/components/micropython/port/src/base43/base43.c"
#include "../compat/krux_compat_end.h"

MP_REGISTER_MODULE(MP_QSTR_base43, base43_user_cmodule);
