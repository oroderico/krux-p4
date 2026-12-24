// Same options as secp256k1-embedded/mpy/config/libsecp256k1-config.h, which
// must match its precomputed ecmult_static_context.h. Without the redirection
// of malloc() to MicroPython's heap: the module only uses a preallocated
// context, so the library never allocates.
#ifndef SECP256K1_CONFIG_H
#define SECP256K1_CONFIG_H

#define ENABLE_MODULE_ECDH 1
#define ENABLE_MODULE_RECOVERY 1
#define ENABLE_MODULE_EXTRAKEYS 1
#define ENABLE_MODULE_SCHNORRSIG 1

#define USE_NUM_NONE 1
#define USE_FIELD_INV_BUILTIN 1
#define USE_SCALAR_INV_BUILTIN 1
#define USE_FIELD_10X26 1
#define USE_SCALAR_8X32 1

#define USE_ECMULT_STATIC_PRECOMPUTATION 1
#define ECMULT_GEN_PREC_BITS 4
#define ECMULT_WINDOW_SIZE 4

#define HAVE_STDINT_H 1
#define HAVE_STDLIB_H 1
#define HAVE_STRING_H 1

#define USE_EXTERNAL_DEFAULT_CALLBACKS

#endif
