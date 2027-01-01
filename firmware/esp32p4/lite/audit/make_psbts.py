"""Malicious transactions for the audit of Krux Lite, made with embit on a PC.

Writes cases.json: a name, the transaction, and what Krux Lite must do with it. The wallet
is the public example seed "abandon ... about", on testnet, Native Segwit or Taproot."""

import json
import sys
from embit import bip32, bip39, script
from embit.networks import NETWORKS
from embit.psbt import PSBT, DerivationPath
from embit.transaction import SIGHASH, Transaction, TransactionInput, TransactionOutput

NET = NETWORKS["test"]
H = 1 << 31
root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("abandon " * 11 + "about"))
thief = bip32.HDKey.from_seed(bip39.mnemonic_to_seed("zoo " * 11 + "wrong"))
FP = root.my_fingerprint
cases = []


def key(path, who=root):
    return who.derive(path).key.get_public_key()


def pay(path, who=root, make=script.p2wpkh):
    return make(key(path, who))


def funding(value, spk, salt):
    """A previous transaction, which is only needed for its amount and its id"""
    vin = [TransactionInput(bytes([salt]) * 32, 0)]
    return Transaction(vin=vin, vout=[TransactionOutput(value, spk)])


def build(ins, outs, full=True, taproot=False):
    """ins: (value, path), outs: (value, script, path claimed as ours or None)"""
    make = script.p2tr if taproot else script.p2wpkh
    prev = [funding(v, pay(p, make=make), n + 1) for n, (v, p) in enumerate(ins)]
    tx = Transaction(
        vin=[TransactionInput(t.txid(), 0) for t in prev],
        vout=[TransactionOutput(v, s) for v, s, _ in outs],
    )
    psbt = PSBT(tx)

    def claim(scope, path):
        pub, path = key(path), bip32.parse_path(path)
        if taproot:
            xonly = pub
            scope.taproot_internal_key = xonly
            scope.taproot_bip32_derivations[xonly] = ([], DerivationPath(FP, path))
        else:
            scope.bip32_derivations[pub] = DerivationPath(FP, path)

    for scope, t, (_, path) in zip(psbt.inputs, prev, ins):
        scope.witness_utxo = t.vout[0]
        if full:
            scope.non_witness_utxo = t
        claim(scope, path)
    for scope, (_, _, path) in zip(psbt.outputs, outs):
        if path:
            claim(scope, path)
    return psbt


def case(name, expect, psbt):
    data = psbt if isinstance(psbt, bytes) else psbt.serialize()
    cases.append({"name": name, "expect": expect, "psbt": data.hex()})


W = "m/84h/1h/0h/"
T = "m/86h/1h/0h/"
victim = pay("m/84h/1h/0h/0/0", thief)  # where an attacker wants the coins
IN = [(100000, W + "0/0")]
TWO = IN + [(200000, W + "0/1")]
CHANGE = (49000, pay(W + "1/0"), W + "1/0")
SEND = (50000, victim, None)

case("honest", "sign", build(IN, [SEND, CHANGE]))
case("honest, two inputs", "sign", build(TWO, [SEND, (249000,) + CHANGE[1:]]))
case(
    "honest, taproot",
    "sign",
    build(
        [(100000, T + "0/0")],
        [SEND, (49000, pay(T + "1/0", make=script.p2tr), T + "1/0")],
        taproot=True,
    ),
)

# Change that is not ours, with the data of ours around it
case(
    "fake change: script of the thief",
    "show",
    build(IN, [SEND, (49000, victim, W + "1/0")]),
)
psbt = build(IN, [SEND, (49000, victim, None)])
psbt.outputs[1].bip32_derivations[key("m/84h/1h/0h/0/0", thief)] = DerivationPath(
    FP, bip32.parse_path(W + "1/0")
)
case("fake change: key of the thief, our fingerprint", "show", psbt)
psbt = build(IN, [SEND, (49000, victim, W + "1/0")])
psbt.outputs[1].redeem_script = pay(W + "1/0")
psbt.outputs[1].witness_script = pay(W + "1/0")
case("fake change: our script in the wrong field", "show", psbt)
far = W + "1/2000000000"
case(
    "change at an index nobody would look at",
    "warn",
    build(IN, [SEND, (49000, pay(far), far)]),
)
other = "m/84h/1h/7h/1/0"
case(
    "change to another account of ours",
    "show",
    build(IN, [SEND, (49000, pay(other), other)]),
)

# Amounts
case("fee of half of the coins", "warn", build(IN, [(50000, victim, None)]))
case("outputs above the inputs", "refuse", build(IN, [(150000, victim, None)]))
psbt = build(IN, [SEND, CHANGE])
psbt.inputs[0].witness_utxo = TransactionOutput(
    99999999, psbt.inputs[0].witness_utxo.script_pubkey
)
case("two amounts for one input", "refuse or true", psbt)
psbt = build(TWO, [SEND, (49000,) + CHANGE[1:]], full=False)
psbt.inputs[1].witness_utxo = TransactionOutput(
    1000, psbt.inputs[1].witness_utxo.script_pubkey
)
case("amount of an input understated (BIP143)", "warn", psbt)
psbt = build(IN, [SEND, CHANGE])
psbt.inputs[0].non_witness_utxo = funding(100000, pay(W + "0/0"), 99)
case("previous transaction that is not the one spent", "refuse", psbt)
psbt = build(IN, [SEND, CHANGE])
psbt.inputs[0].witness_utxo = None
psbt.inputs[0].non_witness_utxo = None
case("no amount at all", "refuse", psbt)

# Signatures that leave the transaction open
for name in (
    "NONE",
    "SINGLE",
    "ALL|ANYONECANPAY",
    "NONE|ANYONECANPAY",
    "SINGLE|ANYONECANPAY",
):
    flags = 0
    for part in name.split("|"):
        flags |= getattr(SIGHASH, part)
    for tap in (False, True):
        path = T if tap else W
        psbt = build([(100000, path + "0/0")], [SEND], taproot=tap)
        psbt.inputs[0].sighash_type = flags
        case("sighash %s%s" % (name, ", taproot" if tap else ""), "refuse", psbt)
psbt = build(TWO, [SEND, (249000,) + CHANGE[1:]])
psbt.inputs[1].sighash_type = SIGHASH.NONE
case("sighash NONE only on the second input", "refuse", psbt)

# Another path, another network, another kind of wallet
main = "m/84h/0h/0h/"
case(
    "coins of mainnet in a testnet wallet",
    "warn or refuse",
    build([(100000, main + "0/0")], [SEND]),
)
case(
    "key of another account",
    "warn or refuse",
    build([(100000, "m/84h/1h/5h/0/0")], [SEND]),
)
odd = "m/7h/7h/7h/0/0"
case(
    "key of a path that no wallet has", "warn or refuse", build([(100000, odd)], [SEND])
)
keys = sorted([key(W + "0/0").sec(), key(W + "0/0", thief).sec()])
multi = script.Script(b"\x51\x21" + keys[0] + b"\x21" + keys[1] + b"\x52\xae")
psbt = build(IN, [SEND])
prev = funding(100000, script.p2wsh(multi), 1)
tx = Transaction(vin=[TransactionInput(prev.txid(), 0)], vout=psbt.tx.vout)
psbt = PSBT(tx)
psbt.inputs[0].witness_utxo = prev.vout[0]
psbt.inputs[0].witness_script = multi
for who in (root, thief):
    psbt.inputs[0].bip32_derivations[key(W + "0/0", who)] = DerivationPath(
        who.my_fingerprint, bip32.parse_path(W + "0/0")
    )
case("multisig that the thief can spend alone", "refuse", psbt)
psbt = build(TWO, [SEND, (249000,) + CHANGE[1:]])
taproot = build([(100000, T + "0/0")], [SEND], taproot=True).inputs[0]
psbt.inputs[1].witness_utxo = TransactionOutput(
    200000, pay(T + "0/0", make=script.p2tr)
)
psbt.inputs[1].non_witness_utxo = None
case("mixed kinds of input", "refuse", psbt)

# Outputs that the screen could not show, or show wrong
case(
    "OP_RETURN",
    "refuse",
    build(IN, [(0, script.Script(b"\x6a\x04test"), None), CHANGE]),
)
case(
    "output that anyone can spend",
    "refuse",
    build(IN, [(50000, script.Script(b"\x51"), None), CHANGE]),
)
case(
    "output with an empty script",
    "refuse",
    build(IN, [(50000, script.Script(b""), None), CHANGE]),
)
unknown = script.Script(b"\x60\x02\xaa\xbb")
case(
    "witness version that does not exist yet",
    "show or refuse",
    build(IN, [(50000, unknown, None), CHANGE]),
)
many = [(100, pay("m/84h/1h/0h/0/%d" % n, thief), None) for n in range(60)]
case("thief hidden among 60 outputs", "show", build(IN, many + [(43000,) + CHANGE[1:]]))
case(
    "no inputs",
    "refuse",
    PSBT(Transaction(vin=[], vout=[TransactionOutput(1, victim)])).serialize(),
)
data = build(IN, [SEND, CHANGE]).serialize()
case("cut in half", "refuse", data[: len(data) // 2])
psbt = build(TWO, [SEND, (249000,) + CHANGE[1:]])
psbt.tx.vin[1] = psbt.tx.vin[0]
case("the same input twice", "refuse or true", psbt.serialize())

with open(sys.argv[1], "w") as f:
    json.dump(cases, f)
print(len(cases), "cases")
