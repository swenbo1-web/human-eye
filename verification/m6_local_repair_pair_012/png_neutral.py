"""Validate a PNG and retain only its image-critical chunks."""

from collections import Counter
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CRITICAL = frozenset((b"IHDR", b"PLTE", b"IDAT", b"IEND"))
TEXT = frozenset((b"tEXt", b"zTXt", b"iTXt"))


def chunks(raw):
    if not raw.startswith(SIGNATURE):
        raise ValueError("invalid_image_signature")
    offset = len(SIGNATURE)
    while offset + 12 <= len(raw):
        length, kind = struct.unpack_from(">I4s", raw, offset)
        end = offset + 12 + length
        if end > len(raw):
            raise ValueError("invalid_image_chunk_length")
        body = raw[offset + 8:end - 4]
        expected_crc = struct.unpack_from(">I", raw, end - 4)[0]
        if zlib.crc32(kind + body) & 0xffffffff != expected_crc:
            raise ValueError("invalid_image_chunk_checksum")
        yield kind, body, raw[offset:end]
        offset = end
        if kind == b"IEND":
            if body or offset != len(raw):
                raise ValueError("invalid_image_ending")
            return
    raise ValueError("image_ending_missing")


def neutral_png(raw):
    retained = [SIGNATURE]
    counts = Counter()
    for kind, body, encoded in chunks(raw):
        counts[kind] += 1
        if sum(counts.values()) == 1 and (kind != b"IHDR" or len(body) != 13):
            raise ValueError("invalid_image_header")
        if kind in CRITICAL:
            retained.append(encoded)
        elif not kind[0] & 32:
            raise ValueError("unknown_critical_image_chunk")
    if counts[b"IHDR"] != 1 or counts[b"IEND"] != 1 or not counts[b"IDAT"]:
        raise ValueError("invalid_image_required_chunks")
    return b"".join(retained)
