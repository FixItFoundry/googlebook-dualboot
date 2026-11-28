"""Build the Moonstone Android-once ramdisk from the owner's .286.R2 images."""
import hashlib
import struct
import subprocess
import zlib
from pathlib import Path

FIRMWARE = "Google_Moonstone.16650.163.0"
PARTITIONS = {13: "boot_a", 14: "boot_b", 15: "vbmeta_a", 16: "vbmeta_b",
              18: "init_boot_a", 19: "init_boot_b", 20: "vendor_boot_a",
              21: "vendor_boot_b", 22: "pvmfw_a", 23: "pvmfw_b"}
# The boot-success behavior and the stock archive layout were verified on this build.
STOCK_A = {
    "boot_a": "747814c50a4256559a33ab5170d8cc5c2b76116a40c127b8ee1d2661dd0475d2",
    "vbmeta_a": "413aba7144380a9f32c4c92307866487488b526679fc72526846c607e90a4145",
    "init_boot_a": "3d3c43cbb4e5ed7b18e2d9ba54268a41210473dcf1bae47c129d8b5316c8770f",
    "vendor_boot_a": "8009c62eed4b4359ec12a544f08b6303b8464189645c454be520f353d2c487d7",
    "pvmfw_a": "fa2072b0ef707c27a738bc03949d086639768877e99fc7b57cb1eebbbebe549d",
}
A_ATTR = 14 * 128 + 48
BASE = 0x101
ARMED = 0x01F
IDLE_SNAPSHOT = bytes.fromhex("02b00a745600")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_baseline(tables, sectors):
    primary, backup = tables
    entries = primary[1024:]
    require(len(primary) == 34 * 512 and len(backup) == 33 * 512 and
            entries == backup[:-512], "GPT entry copies differ")
    for header, current, other, array in [(primary[512:1024], 1, sectors-1, 2),
                                          (backup[-512:], sectors-1, 1, sectors-33)]:
        size, crc = struct.unpack_from("<II", header, 12)
        require(header[:8] == b"EFI PART" and 92 <= size <= 512 and
                zlib.crc32(header[:16] + bytes(4) + header[20:size]) == crc, "invalid GPT header")
        require(struct.unpack_from("<QQ", header, 24) == (current, other) and
                struct.unpack_from("<QIII", header, 72) == (array, 128, 128, zlib.crc32(entries)),
                "unsupported GPT geometry or entry CRC")
    for index, label in {**PARTITIONS, 24: "misc"}.items():
        start = (index - 1) * 128
        require(entries[start+56:start+128].decode("utf-16le").rstrip("\0") == label,
                f"partition {index} is not {label}")
    a = struct.unpack_from("<Q", entries, A_ATTR)[0]
    b = struct.unpack_from("<Q", entries, A_ATTR + 128)[0]
    require((a >> 48) & 0x1ff == BASE and (b >> 48) & 0x1ff == 0x10e,
            "expected successful slots A=1 and B=14, both with zero tries")


def trial_tables(baseline, flags, menu=False):
    result = []
    for original, entries, header in [(baseline[0], 1024, 512), (baseline[1], 0, 16384)]:
        data = bytearray(original)
        if menu:
            # googleboot-menu mirrors its selections onto boot_a, boot_b and vbmeta_b.
            for number, value in ((13, ARMED), (14, 0x10e), (16, 0x10e)):
                struct.pack_into("<Q", data, entries + (number-1)*128 + 48, value << 48)
        pos = entries + A_ATTR
        original_attrs, = struct.unpack_from("<Q", data, pos)
        preserved = 0 if menu else original_attrs & ~(0x1ff << 48)
        struct.pack_into("<Q", data, pos, preserved | (flags << 48))
        struct.pack_into("<I", data, header + 88, zlib.crc32(data[entries:entries+16384]))
        size, = struct.unpack_from("<I", data, header + 12)
        struct.pack_into("<I", data, header + 16, 0)
        struct.pack_into("<I", data, header + 16, zlib.crc32(data[header:header+size]))
        result.append(bytes(data))
    return tuple(result)


def overlay(files):
    archive = bytearray()

    def entry(name, mode, payload=b""):
        fields = (len(archive)+1, mode, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name)+1, 0)
        archive.extend(b"070701" + "".join(f"{n:08x}" for n in fields).encode() + name.encode() + b"\0")
        archive.extend(bytes(-len(archive) % 4))
        archive.extend(payload)
        archive.extend(bytes(-len(archive) % 4))

    entry("init", 0o120777, b"/gb/start")
    entry("gb", 0o40700)
    for name, data in sorted(files.items()):
        if data is None:
            entry("gb/" + name, 0o40700)
        else:
            mode = 0o100700 if name in ("start", "busybox", "cgpt", "lib/ld.so") else 0o100600
            entry("gb/" + name, mode, data)
    entry("TRAILER!!!", 0)
    return archive


def build(stock, tables, sectors, serial, hashes, token, tools):
    require(hashlib.sha256(stock).hexdigest() == STOCK_A["init_boot_a"], "unknown stock init_boot_a")
    validate_baseline(tables, sectors)
    size, = struct.unpack_from("<I", stock, 12)
    archive = subprocess.check_output(["lz4", "-dc"], input=stock[4096:4096+size])
    # The pinned stock newc archive has a single regular init at this name.
    tag = b"000500000000init\0"
    require(archive.count(tag) == 1, "unexpected stock init entry")
    archive = archive.replace(tag, b"000500000000aini\0", 1)
    files = dict(tools, start=Path(__file__).with_name("init").read_bytes(), token=token)
    files.update({"lib": None, "proc": None, "sys": None, "request": None,
                  "serial.expected": serial, "sectors": f"{sectors}\n".encode(),
                  "idle-command": bytes(32), "idle-snapshot": IDLE_SNAPSHOT,
                  "images.sha256": "".join(f"{hashes[label]}  nvme0n1p{n}\n"
                                          for n, label in PARTITIONS.items() if n != 18).encode()})
    for state, flags in [("spent", 0), ("armed", ARMED), ("spent-ready", 1), ("armed-ready", 0x11)]:
        files[state+".primary"], files[state+".backup"] = trial_tables(tables, flags)
        files["menu-"+state+".primary"], files["menu-"+state+".backup"] = trial_tables(tables, flags, menu=True)
    packed = subprocess.check_output(["lz4", "-l", "-9", "-c"], input=archive + overlay(files))
    header = bytearray(stock[:4096])
    struct.pack_into("<I", header, 12, len(packed))
    require(len(header) + len(packed) <= len(stock), "ramdisk exceeds init_boot_a")
    return bytes(header + packed).ljust(len(stock), b"\0")
