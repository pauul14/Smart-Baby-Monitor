"""prepare_image.py: ELF flash-range parsing and STM32F407 sector mapping (synthetic ELF bytes)."""
import pathlib
import struct
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "build"))
import prepare_image as pi  # noqa: E402


def _elf(segments):
    """Minimal 32-bit LE ELF: header + program headers (type, offset, vaddr, paddr, filesz, memsz, flags, align)."""
    phoff, phentsize = 52, 32
    hdr = bytearray(52)
    hdr[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<I", hdr, 28, phoff)
    struct.pack_into("<HH", hdr, 42, phentsize, len(segments))
    ph = b"".join(struct.pack("<8I", *s) for s in segments)
    return bytes(hdr) + ph


def test_sector_span_boundaries():
    assert pi.sector_span(0x08000000, 0x0800FFFF) == [0, 1, 2, 3]
    assert pi.sector_span(0x08000000, 0x08010000) == [0, 1, 2, 3, 4]
    assert pi.sector_span(0x08000000, 0x08027EC3) == [0, 1, 2, 3, 4, 5]
    assert pi.sector_span(0x08000000, 0x08040000)[-1] == 6


def test_flash_segments_ignore_ram_and_bss():
    elf = _elf([
        (1, 0x10000, 0x08000000, 0x08000000, 0x27CC0, 0x27CC0, 7, 0x10000),   # text in flash
        (1, 0x40000, 0x20000000, 0x08027CC0, 0x204, 0x10628, 6, 0x10000),     # .data LMA in flash
        (1, 0x40628, 0x20010628, 0x08027EC4, 0, 0x1000, 6, 0x10000),          # bss: no file bytes
        (1, 0x50000, 0x10000000, 0x10000000, 0, 0xC000, 6, 0x10000),          # CCM
    ])
    segs = pi.flash_segments(elf)
    assert segs == [(0x08000000, 0x27CC0), (0x08027CC0, 0x204)]
    assert max(s + n for s, n in segs) - 1 == 0x08027EC3


def test_rejects_non_elf():
    import pytest
    with pytest.raises(ValueError):
        pi.flash_segments(b"not an elf at all" * 4)
