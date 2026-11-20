"""Decode validated probe PNGs with the bundled Pillow native decoder."""

import io
from pathlib import Path
import struct
import sys
import zlib

import numpy as np

PILLOW_SITE_PACKAGES = Path(
    "C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/Lib/site-packages"
)
sys.path.insert(0, str(PILLOW_SITE_PACKAGES))
from PIL import PngImagePlugin


def scanline_shape(raw):
    """Retain the original decoder's format, chunk CRC and scanline checks."""
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("image_pixels_require_PNG")
    offset, blocks, header = 8, [], None
    while offset < len(raw):
        if offset + 12 > len(raw):
            raise ValueError("truncated_PNG_chunk")
        size = struct.unpack_from(">I", raw, offset)[0]
        kind = raw[offset + 4:offset + 8]
        end = offset + 8 + size
        if end + 4 > len(raw):
            raise ValueError("PNG_chunk_CRC_or_length_mismatch")
        chunk = memoryview(raw)[offset + 4:end]
        if zlib.crc32(chunk) & 0xffffffff != struct.unpack_from(">I", raw, end)[0]:
            raise ValueError("PNG_chunk_CRC_or_length_mismatch")
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", chunk[4:])
        if kind == b"IDAT":
            blocks.append(chunk[4:])
        offset = end + 4
        if kind == b"IEND":
            break
    if header is None or offset != len(raw):
        raise ValueError("PNG_header_or_ending_invalid")
    width, height, bits, color, compression, filtering, interlace = header
    if bits != 8 or color not in (2, 6) or compression or filtering or interlace:
        raise ValueError("PNG_requires_noninterlaced_8bit_RGB_or_RGBA")
    channels = 4 if color == 6 else 3
    stride = width * channels + 1
    scanlines = zlib.decompress(b"".join(blocks))
    if len(scanlines) != height * stride:
        raise ValueError("PNG_scanline_size_mismatch")
    if any(filter_byte > 4 for filter_byte in scanlines[::stride]):
        raise ValueError("PNG_filter_unavailable")
    return height, width, channels


def read_png_rgb(raw):
    """Return straight, untransformed RGB bytes, discarding the fourth channel."""
    height, width, channels = scanline_shape(raw)
    expected_mode = "RGBA" if channels == 4 else "RGB"
    with PngImagePlugin.PngImageFile(io.BytesIO(raw)) as image:
        if image.size != (width, height) or image.mode != expected_mode:
            raise ValueError("native_PNG_decode_does_not_match_validated_header")
        pixels = np.frombuffer(image.tobytes(), dtype=np.uint8)
    return pixels.reshape(height, width, channels)[:, :, :3].copy()

