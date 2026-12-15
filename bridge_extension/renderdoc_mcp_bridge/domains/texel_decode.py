"""Decode a texture subresource into rows of texel values.

The replay API has no format conversion: ``GetTextureData`` returns the storage
bytes, so the component layout is unpacked here. Supported: uncompressed
``Regular`` formats, the packed UNorm/float types (R10G10B10A2, R11G11B10,
R5G6B5, R5G5B5A1, R9G9B9E5, R4G4B4A4, R4G4, A8), the depth/stencil pairs
D24S8 and D32S8, and block-compressed BC1-BC5. Anything else (BC6/BC7, ETC,
ASTC, YUV, PVRTC, D16S8) raises ``UnsupportedFormat`` named after the format
rather than guessing at raw bytes.

Components come out in the format's own channel order, interpreted by its
component type: Float/Depth stay floats, UNorm/UNormSRGB and SNorm are scaled to
0..1 / -1..1, UInt/SInt stay integers, Typeless stays raw unsigned integers.
Compressed colour blocks always decode to 0..1 floats (BC4/BC5 follow UNorm vs
SNorm from the format).
"""

import struct

# rd.ResourceFormatType
REGULAR = 0
UNDEFINED = 1
BC1, BC2, BC3, BC4, BC5, BC6, BC7 = 2, 3, 4, 5, 6, 7, 8
ETC2, EAC, ASTC = 9, 10, 11
R10G10B10A2 = 12
R11G11B10 = 13
R5G6B5 = 14
R5G5B5A1 = 15
R9G9B9E5 = 16
R4G4B4A4 = 17
R4G4 = 18
D16S8, D24S8, D32S8 = 19, 20, 21
S8 = 22
YUV8, YUV10, YUV12, YUV16 = 23, 24, 25, 26
PVRTC = 27
A8 = 28

# rd.CompType
TYPELESS, FLOAT, UNORM, SNORM, UINT, SINT, USCALED, SSCALED, DEPTH, UNORMSRGB = range(10)

_FORMAT_TYPE_NAMES = {
    "regular": REGULAR, "undefined": UNDEFINED, "bc1": BC1, "bc2": BC2, "bc3": BC3,
    "bc4": BC4, "bc5": BC5, "bc6": BC6, "bc7": BC7, "etc2": ETC2, "eac": EAC,
    "astc": ASTC, "r10g10b10a2": R10G10B10A2, "r11g11b10": R11G11B10, "r5g6b5": R5G6B5,
    "r5g5b5a1": R5G5B5A1, "r9g9b9e5": R9G9B9E5, "r4g4b4a4": R4G4B4A4, "r4g4": R4G4,
    "d16s8": D16S8, "d24s8": D24S8, "d32s8": D32S8, "s8": S8, "yuv8": YUV8, "yuv10": YUV10,
    "yuv12": YUV12, "yuv16": YUV16, "pvrtc": PVRTC, "a8": A8,
}
_COMP_TYPE_NAMES = {
    "typeless": TYPELESS, "float": FLOAT, "unorm": UNORM, "snorm": SNORM, "uint": UINT,
    "sint": SINT, "uscaled": USCALED, "sscaled": SSCALED, "depth": DEPTH, "unormsrgb": UNORMSRGB,
}

# format type -> (block bytes, block width, block height)
_BLOCKED = {
    BC1: (8, 4, 4), BC2: (16, 4, 4), BC3: (16, 4, 4), BC4: (8, 4, 4), BC5: (16, 4, 4),
}
_UNSUPPORTED_BLOCKED = {
    BC6: "BC6", BC7: "BC7", ETC2: "ETC2", EAC: "EAC", ASTC: "ASTC", PVRTC: "PVRTC",
    YUV8: "YUV8", YUV10: "YUV10", YUV12: "YUV12", YUV16: "YUV16",
}
_TEXEL_BYTES = {
    R10G10B10A2: 4, R11G11B10: 4, R5G6B5: 2, R5G5B5A1: 2, R9G9B9E5: 4,
    R4G4B4A4: 2, R4G4: 1, D24S8: 4, D32S8: 8, S8: 1, A8: 1,
}


class UnsupportedFormat(ValueError):
    """The storage format has no decoder here; refused, not guessed."""

    def __init__(self, name):
        super().__init__("read_texture cannot decode format " + name)
        self.format_name = name


class IncompleteData(ValueError):
    """Replay returned fewer bytes than the rectangle needs."""


def _enum_int(value, names):
    if isinstance(value, bool):
        raise ValueError("bool is not an enum")
    if isinstance(value, int):
        return value
    try:
        return int(value)
    except Exception:
        pass
    text = str(value).split(".")[-1].split("::")[-1].strip().lower()
    if text in names:
        return names[text]
    raise ValueError("unknown enum value: " + str(value))


def format_info(fmt):
    """Plain-int view of a ``ResourceFormat`` (or a stand-in with the same fields)."""

    name = None
    getter = getattr(fmt, "Name", None)
    if callable(getter):
        try:
            name = str(getter())
        except Exception:
            name = None
    ftype = _enum_int(getattr(fmt, "type", REGULAR), _FORMAT_TYPE_NAMES)
    comp_type = _enum_int(getattr(fmt, "compType", TYPELESS), _COMP_TYPE_NAMES)
    return {
        "name": name or "Unknown",
        "type": ftype,
        "comp_type": comp_type,
        "comp_count": int(getattr(fmt, "compCount", 0) or 0),
        "comp_byte_width": int(getattr(fmt, "compByteWidth", 0) or 0),
    }


def _round(value):
    rounded = round(float(value), 6)
    return 0.0 if rounded == 0.0 else rounded


def _scaled(raw, bits, comp_type):
    if comp_type in (FLOAT, DEPTH):
        return _round(raw)
    if comp_type in (UNORM, UNORMSRGB):
        return _round(raw / float((1 << bits) - 1))
    if comp_type == SNORM:
        signed = raw - (1 << bits) if raw >= (1 << (bits - 1)) else raw
        return _round(max(signed / float((1 << (bits - 1)) - 1), -1.0))
    if comp_type in (UINT, USCALED):
        return int(raw)
    if comp_type in (SINT, SSCALED):
        return int(raw - (1 << bits) if raw >= (1 << (bits - 1)) else raw)
    return int(raw)  # Typeless: raw unsigned components


def _regular_texel(info, raw):
    comp_type = info["comp_type"]
    comp_count = info["comp_count"]
    byte_width = info["comp_byte_width"]
    if comp_count <= 0 or byte_width not in (1, 2, 4):
        raise UnsupportedFormat(info["name"])
    bits = byte_width * 8
    is_float = comp_type in (FLOAT, DEPTH)
    values = []
    for index in range(comp_count):
        chunk = raw[index * byte_width:(index + 1) * byte_width]
        if is_float:
            if byte_width == 4:
                value = struct.unpack("<f", chunk)[0]
            elif byte_width == 2:
                value = struct.unpack("<e", chunk)[0]
            else:
                raise UnsupportedFormat(info["name"])
            values.append(_round(value))
        else:
            unsigned = int.from_bytes(chunk, "little")
            values.append(_scaled(unsigned, bits, comp_type))
    return values


def _packed_texel(info, raw):
    ftype = info["type"]
    comp_type = info["comp_type"]
    if ftype == R11G11B10:
        packed = int.from_bytes(raw[:4], "little")
        return [
            _round(_unsigned_float(packed & 0x7FF, 6)),
            _round(_unsigned_float((packed >> 11) & 0x7FF, 6)),
            _round(_unsigned_float((packed >> 22) & 0x3FF, 5)),
        ]
    if ftype == R10G10B10A2:
        packed = int.from_bytes(raw[:4], "little")
        parts = ((packed & 0x3FF, 10), ((packed >> 10) & 0x3FF, 10),
                 ((packed >> 20) & 0x3FF, 10), ((packed >> 30) & 0x3, 2))
        return [_scaled(value, bits, comp_type) for value, bits in parts]
    if ftype == R5G6B5:
        packed = int.from_bytes(raw[:2], "little")
        parts = ((packed & 0x1F, 5), ((packed >> 5) & 0x3F, 6), ((packed >> 11) & 0x1F, 5))
        return [_scaled(value, bits, comp_type or UNORM) for value, bits in parts]
    if ftype == R5G5B5A1:
        packed = int.from_bytes(raw[:2], "little")
        parts = ((packed & 0x1F, 5), ((packed >> 5) & 0x1F, 5),
                 ((packed >> 10) & 0x1F, 5), ((packed >> 15) & 0x1, 1))
        return [_scaled(value, bits, comp_type or UNORM) for value, bits in parts]
    if ftype == R4G4B4A4:
        packed = int.from_bytes(raw[:2], "little")
        parts = tuple(((packed >> shift) & 0xF, 4) for shift in (0, 4, 8, 12))
        return [_scaled(value, bits, comp_type or UNORM) for value, bits in parts]
    if ftype == R4G4:
        packed = raw[0]
        return [_scaled(packed & 0xF, 4, comp_type or UNORM),
                _scaled(packed >> 4, 4, comp_type or UNORM)]
    if ftype == R9G9B9E5:
        packed = int.from_bytes(raw[:4], "little")
        exponent = (packed >> 27) & 0x1F
        scale = 0.0 if exponent == 0 else (2.0 ** (exponent - 15)) / 512.0
        return [_round(((packed >> shift) & 0x1FF) * scale) for shift in (0, 9, 18)]
    if ftype == D24S8:
        packed = int.from_bytes(raw[:4], "little")
        return [_round((packed & 0xFFFFFF) / 16777215.0), int((packed >> 24) & 0xFF)]
    if ftype == D32S8:
        depth = struct.unpack("<f", raw[:4])[0]
        return [_round(depth), int(raw[4])]
    if ftype == A8:
        return [_scaled(raw[0], 8, comp_type or UNORM)]
    if ftype == S8:
        return [int(raw[0])]
    raise UnsupportedFormat(info["name"])


def _unsigned_float(bits, mantissa_bits):
    exponent = (bits >> mantissa_bits) & 0x1F
    mantissa = bits & ((1 << mantissa_bits) - 1)
    if exponent == 0:
        return (mantissa / float(1 << mantissa_bits)) * (2.0 ** -14)
    if exponent == 31:
        return float("inf") if mantissa else float("nan")
    return (1.0 + mantissa / float(1 << mantissa_bits)) * (2.0 ** (exponent - 15))


def _rgb565(value):
    r = ((value >> 11) & 0x1F) / 31.0
    g = ((value >> 5) & 0x3F) / 63.0
    b = (value & 0x1F) / 31.0
    return r, g, b


def _bc1_colors(block):
    c0 = int.from_bytes(block[0:2], "little")
    c1 = int.from_bytes(block[2:4], "little")
    p0 = _rgb565(c0) + (1.0,)
    p1 = _rgb565(c1) + (1.0,)
    if c0 > c1:
        p2 = tuple((2 * a + b) / 3.0 for a, b in zip(p0, p1))
        p3 = tuple((a + 2 * b) / 3.0 for a, b in zip(p0, p1))
    else:
        p2 = tuple((a + b) / 2.0 for a, b in zip(p0, p1))
        p3 = (0.0, 0.0, 0.0, 0.0)
    return [p0, p1, p2, p3]


def _bc1_texels(block, base=0):
    palette = _bc1_colors(block[base:base + 4])
    indices = int.from_bytes(block[base + 4:base + 8], "little")
    texels = []
    for pixel in range(16):
        color = palette[(indices >> (2 * pixel)) & 0x3]
        texels.append([_round(v) for v in color])
    return texels


def _bc4_channel(block, snorm):
    a0, a1 = block[0], block[1]
    if snorm:
        l0 = max((a0 - 256 if a0 > 127 else a0) / 127.0, -1.0)
        l1 = max((a1 - 256 if a1 > 127 else a1) / 127.0, -1.0)
    else:
        l0, l1 = a0 / 255.0, a1 / 255.0
    palette = [l0, l1]
    if a0 > a1:
        palette += [((7 - i) * l0 + i * l1) / 7.0 for i in range(1, 7)]
    else:
        palette += [((5 - i) * l0 + i * l1) / 5.0 for i in range(1, 5)]
        palette += [-1.0, 1.0] if snorm else [0.0, 1.0]
    bits = int.from_bytes(block[2:8], "little")
    return [palette[(bits >> (3 * pixel)) & 0x7] for pixel in range(16)]


def _decode_block(info, block):
    ftype = info["type"]
    comp_type = info["comp_type"]
    if ftype == BC1:
        return _bc1_texels(block, 0)
    if ftype == BC2:
        texels = _bc1_texels(block, 8)
        alphas = block[0:8]
        for pixel in range(16):
            nibble = (alphas[pixel // 2] >> (4 * (pixel % 2))) & 0xF
            texels[pixel][3] = _round(nibble / 15.0)
        return texels
    if ftype == BC3:
        texels = _bc1_texels(block, 8)
        alpha = _bc4_channel(block[0:8], snorm=False)
        for pixel in range(16):
            texels[pixel][3] = _round(alpha[pixel])
        return texels
    if ftype == BC4:
        snorm = comp_type == SNORM
        return [[_round(v)] for v in _bc4_channel(block[0:8], snorm)]
    if ftype == BC5:
        snorm = comp_type == SNORM
        r = _bc4_channel(block[0:8], snorm)
        g = _bc4_channel(block[8:16], snorm)
        return [[_round(r[pixel]), _round(g[pixel])] for pixel in range(16)]
    raise UnsupportedFormat(info["name"])


def read_region(fmt, data, width, height, depth, x, y, region_width, region_height, plane=0):
    """Decode the ``region_width`` x ``region_height`` rectangle at (x, y).

    ``width``/``height``/``depth`` are the mip-level dimensions; ``plane`` is
    the array slice, cubemap face or 3D z plane the rectangle lives on.
    Returns rows of texel value lists (top row first, left to right).
    """

    info = format_info(fmt)
    ftype = info["type"]
    if ftype in _UNSUPPORTED_BLOCKED:
        raise UnsupportedFormat(info["name"])
    if ftype == UNDEFINED:
        raise UnsupportedFormat(info["name"])

    if ftype in _BLOCKED:
        block_bytes, block_w, block_h = _BLOCKED[ftype]
        blocks_x = (width + block_w - 1) // block_w
        blocks_y = (height + block_h - 1) // block_h
        plane_bytes = blocks_x * blocks_y * block_bytes
        plane_base = plane * plane_bytes
        rows = [[None] * region_width for _ in range(region_height)]
        first_by = y // block_h
        last_by = (y + region_height - 1) // block_h
        first_bx = x // block_w
        last_bx = (x + region_width - 1) // block_w
        for by in range(first_by, last_by + 1):
            for bx in range(first_bx, last_bx + 1):
                offset = plane_base + (by * blocks_x + bx) * block_bytes
                block = data[offset:offset + block_bytes]
                if len(block) < block_bytes:
                    raise IncompleteData("replay returned fewer bytes than the requested rectangle needs")
                texels = _decode_block(info, block)
                for py in range(block_h):
                    gy = by * block_h + py
                    if gy < y or gy >= y + region_height:
                        continue
                    for px in range(block_w):
                        gx = bx * block_w + px
                        if gx < x or gx >= x + region_width:
                            continue
                        rows[gy - y][gx - x] = texels[py * block_w + px]
        return rows

    if ftype == REGULAR:
        if info["comp_count"] <= 0 or info["comp_byte_width"] not in (1, 2, 4):
            raise UnsupportedFormat(info["name"])
        texel_bytes = info["comp_count"] * info["comp_byte_width"]
    else:
        texel_bytes = _TEXEL_BYTES.get(ftype)
        if texel_bytes is None:
            raise UnsupportedFormat(info["name"])

    plane_base = plane * width * height * texel_bytes
    rows = []
    for row in range(region_height):
        gy = y + row
        line = []
        for column in range(region_width):
            gx = x + column
            offset = plane_base + (gy * width + gx) * texel_bytes
            raw = data[offset:offset + texel_bytes]
            if len(raw) < texel_bytes:
                raise IncompleteData("replay returned fewer bytes than the requested rectangle needs")
            if ftype == REGULAR:
                line.append(_regular_texel(info, raw))
            else:
                line.append(_packed_texel(info, raw))
        rows.append(line)
    return rows
