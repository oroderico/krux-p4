# Starts with a storage that does not mount, which has to stay as it is. Then the other
# ways it can be found.
import crash
import esp32
import hostsim
import vfs

ADDR = 0xD00000
BLOCK = 4096

part = esp32.Partition.find(1, label="vfs")[0]
read = esp32.Partition.readblocks
shown = []
show = crash.show


def contents():
    data = bytearray(4 * BLOCK)
    hostsim.flash_readinto(ADDR, data)
    return data


def on_show(text):
    crash.SHOW_MS = 1
    show(text)
    user.shot("told")
    shown.append(text)


def failing(times):
    """The next reads of the flash fail"""
    left = [times]

    def readblocks(self, block, buf, offset=0):
        if left[0]:
            left[0] -= 1
            raise OSError(5)
        return read(self, block, buf, offset)

    esp32.Partition.readblocks = readblocks


crash.show = on_show
vfs.VfsLfs2.mkfs(part)
vfs.mount(vfs.VfsLfs2(part), "/flash")
with open("/flash/seeds.json", "w") as f:
    f.write("kept")
vfs.umount("/flash")
good = contents()
for number in (0, 1):
    # Past the name, within what the checksum covers
    hostsim.flash_write(ADDR + number * BLOCK + 20, bytes(4))
damaged = contents()
assert damaged != good


def steps():
    import os
    import sys

    boot = sys.modules["_boot"]
    assert len(shown) == 1 and "Nothing was erased" in shown[0], shown
    assert contents() == damaged, "a damaged storage was changed"
    # Krux works without it, but says that it cannot save
    from krux.encryption import MnemonicStorage

    assert MnemonicStorage().list_mnemonics() == []
    assert not MnemonicStorage().store_encrypted_kef("test", b"test")
    user.tap(160, 200)
    yield
    user.choose("I understand")
    yield
    user.expect("Load Mnemonic")
    user.shot("login")
    assert contents() == damaged, "a damaged storage was changed"

    # Reads that fail, once or always, on a good storage
    for number in range(4):
        hostsim.flash_erase(ADDR + number * BLOCK, BLOCK)
        hostsim.flash_write(
            ADDR + number * BLOCK, good[number * BLOCK : (number + 1) * BLOCK]
        )
    failing(-1)
    assert not boot.mount_flash()
    assert contents() == good
    failing(1)
    assert boot.mount_flash()
    with open("/flash/seeds.json") as f:
        assert f.read() == "kept"
    vfs.umount("/flash")

    # Blank, as after erasing the user's data, or with what another firmware left
    for left_there in (b"", b"another firmware"):
        for number in range(4):
            hostsim.flash_erase(ADDR + number * BLOCK, BLOCK)
        hostsim.flash_write(ADDR, left_there)
        assert boot.mount_flash()
        assert os.listdir("/flash") == []
        vfs.umount("/flash")
