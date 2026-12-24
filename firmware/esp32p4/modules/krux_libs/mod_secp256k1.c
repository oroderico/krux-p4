// secp256k1: the K210 source, compiled as is. See krux_compat.h.
#include "../compat/krux_compat.h"
#include "../../../MaixPy/components/micropython/port/src/secp256k1-embedded/mpy/libsecp256k1.c"
#include "../compat/krux_compat_end.h"

MP_REGISTER_MODULE(MP_QSTR_secp256k1, secp256k1_user_cmodule);
