# Sourced by build.sh and host/build.sh.

# The commit shown in the About page of Krux Lite: the last one that changed what goes in the
# firmware, with a + when there are changes that are not in it.
build_stamp() { # folder of this port
    local id paths=(src vendor firmware/MaixPy firmware/esp32p4/{boards,lite,modules,shims}
        firmware/esp32p4/{manifest.py,manifest_lite.py,CMakeLists.txt,build.sh}
        ':!*.md' ':!firmware/esp32p4/lite/audit')
    id="$(git -C "$1/../.." log -1 --abbrev=8 --format=%h -- "${paths[@]}" 2>/dev/null)" || true
    if [ -z "$id" ]; then
        id=unknown
    elif [ -n "$(git -C "$1/../.." status --porcelain --ignore-submodules=untracked -- "${paths[@]}")" ]; then
        id+=+
    fi
    mkdir -p "$1/build/lite"
    if [ "BUILD = \"$id\"" != "$(cat "$1/build/lite/lite_build.py" 2>/dev/null)" ]; then
        printf 'BUILD = "%s"\n' "$id" > "$1/build/lite/lite_build.py"
    fi
}

# MicroPython compiles a Python file again only when
# it is newer than the last result, so a file that takes the place of another, or stops
# doing it, could be left out. A change in the list of files, or in the manifests that
# choose from it, starts that part again.
frozen_stamp() { # folder of this port, build folder
    local list
    list="$(cd "$1" && find ../../src lite shims boards/*/py -name '*.py' | LC_ALL=C sort
        cd "$1" && cksum manifest*.py host/manifest*.py boards/*/manifest.py)"
    if [ "$list" != "$(cat "$2/python-files.txt" 2>/dev/null)" ]; then
        rm -rf "$2/frozen_mpy" "$2/frozen_content.c"
        mkdir -p "$2"
        printf '%s\n' "$list" > "$2/python-files.txt"
    fi
}
