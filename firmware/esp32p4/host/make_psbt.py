"""Writes the PSBT that scripts/sign_sd.py signs, and what the device must show
and produce, computed with embit on the PC:
OUT=build/host-out make_psbt.py"""

import json
import os

from embit import bip32, bip39, script
from embit.networks import NETWORKS
from embit.psbt import PSBT, DerivationPath
from embit.transaction import Transaction, TransactionInput, TransactionOutput

NET = NETWORKS["main"]
words = " ".join(["abandon"] * 11 + ["about"])
root = bip32.HDKey.from_seed(bip39.mnemonic_to_seed(words))
account = root.derive("m/84h/0h/0h")


def key_at(branch, index):
    """A key of the account and the path to it"""
    path = "m/84h/0h/0h/%d/%d" % (branch, index)
    key = root.derive(path).to_public().key
    return key, DerivationPath(root.my_fingerprint, bip32.parse_path(path))


def pay(branch, index):
    return script.p2wpkh(key_at(branch, index)[0])


tx = Transaction(
    vin=[TransactionInput(bytes([i + 1]) * 32, i) for i in range(2)],
    vout=[
        TransactionOutput(
            150000, script.p2wpkh(root.derive("m/84h/0h/7h/0/0").to_public().key)
        ),
        TransactionOutput(49000, pay(1, 0)),
    ],
)
psbt = PSBT(tx)
for i in range(2):
    key, path = key_at(0, i)
    psbt.inputs[i].witness_utxo = TransactionOutput(100000, pay(0, i))
    psbt.inputs[i].bip32_derivations[key] = path
key, path = key_at(1, 0)
psbt.outputs[1].bip32_derivations[key] = path

out = os.environ["OUT"]
with open(out + "/tx.psbt", "wb") as f:
    f.write(psbt.serialize())
psbt.sign_with(root)
expected = {
    "zpub": account.to_public().to_base58(NET["zpub"]),
    "address": pay(0, 0).address(NET),
    "psbt": open(out + "/tx.psbt", "rb").read().hex(),
    "signatures": [[s.hex() for s in i.partial_sigs.values()] for i in psbt.inputs],
}
with open(out + "/expected.json", "w") as f:
    json.dump(expected, f)
print(expected["zpub"], expected["address"])
