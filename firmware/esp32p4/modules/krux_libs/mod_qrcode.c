// qrcode: the K210 source, compiled as is. See krux_compat.h.
#include "../compat/krux_compat.h"
#include "../../../MaixPy/components/micropython/port/src/qrcode/qrcode.c"
#include "../compat/krux_compat_end.h"

MP_REGISTER_MODULE(MP_QSTR_qrcode, qrcode_user_cmodule);
