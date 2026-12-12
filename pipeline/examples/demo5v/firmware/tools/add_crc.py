"""Write the image's CRC32 into its last word (the .fw_crc section the linker puts last in flash).

    python tools/add_crc.py build/demo5v_fw.bin build/crc.bin

The firmware's self-test computes the same CRC32 (zlib's) over the flash before that word and compares (U5 line).
Writes the patched .bin in place, and the 4-byte word to crc.bin for objcopy to put into the .elf as well.
"""
import pathlib
import struct
import sys
import zlib

bin_path, word_path = map(pathlib.Path, sys.argv[1:3])
data = bytearray(bin_path.read_bytes())
if len(data) % 4 or data[-4:] != b"\xff\xff\xff\xff":
    sys.exit(f"{bin_path}: the last word is not the 0xFFFFFFFF placeholder; is .fw_crc last in the linker script?")
crc = zlib.crc32(bytes(data[:-4])) & 0xFFFFFFFF
data[-4:] = struct.pack("<I", crc)
bin_path.write_bytes(bytes(data))
word_path.write_bytes(struct.pack("<I", crc))
print(f"crc32 {crc:08x} over {len(data) - 4} bytes")
