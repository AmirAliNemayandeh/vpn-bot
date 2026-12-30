"""Small QR encoder (byte mode, error level M, versions 1-20) that writes a PNG.

Written here so the Worker needs no image library. Follows ISO/IEC 18004.
"""
import struct
import zlib

ECC_LEN = (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26)
BLOCKS = (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16)
MASKS = (lambda x, y: (x + y) % 2, lambda x, y: y % 2, lambda x, y: x % 3, lambda x, y: (x + y) % 3,
         lambda x, y: (x // 3 + y // 2) % 2, lambda x, y: x * y % 2 + x * y % 3,
         lambda x, y: (x * y % 2 + x * y % 3) % 2, lambda x, y: ((x + y) % 2 + x * y % 3) % 2)


def _multiply(a, b):
    result = 0
    for i in range(7, -1, -1):
        result = (result << 1) ^ ((result >> 7) * 0x11D)
        result ^= ((b >> i) & 1) * a
    return result


def _divisor(degree):
    result, root = [0] * (degree - 1) + [1], 1
    for _ in range(degree):
        for i in range(degree):
            result[i] = _multiply(result[i], root)
            if i + 1 < degree:
                result[i] ^= result[i + 1]
        root = _multiply(root, 2)
    return result


def _remainder(data, divisor):
    result = [0] * len(divisor)
    for byte in data:
        factor = byte ^ result.pop(0)
        result.append(0)
        result = [r ^ _multiply(d, factor) for r, d in zip(result, divisor)]
    return result


def _raw_codewords(version):
    modules = (16 * version + 128) * version + 64
    if version >= 2:
        count = version // 7 + 2
        modules -= (25 * count - 10) * count - 55
        if version >= 7:
            modules -= 36
    return modules // 8


def _codewords(data):
    for version in range(1, 21):
        ecc, blocks = ECC_LEN[version - 1], BLOCKS[version - 1]
        raw = _raw_codewords(version)
        capacity = raw - ecc * blocks
        count_bits = 8 if version < 10 else 16
        if 4 + count_bits + 8 * len(data) <= capacity * 8:
            break
    else:
        raise ValueError('too long for a QR code')
    bits = '0100' + format(len(data), f'0{count_bits}b') + ''.join(format(b, '08b') for b in data)
    bits += '0' * min(4, capacity * 8 - len(bits))
    bits += '0' * (-len(bits) % 8)
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(capacity - len(words))]
    short_blocks, short_len = blocks - raw % blocks, raw // blocks - ecc
    divisor, parts, start = _divisor(ecc), [], 0
    for i in range(blocks):
        part = words[start:start + short_len + (i >= short_blocks)]
        start += len(part)
        parts.append((part, _remainder(part, divisor)))
    out = [p[0][i] for i in range(short_len + 1) for p in parts if i < len(p[0])]
    out += [p[1][i] for i in range(ecc) for p in parts]
    return version, out


def matrix(text):
    """Rows of booleans, True for a dark module."""
    version, words = _codewords(text.encode('utf-8'))
    size = version * 4 + 17
    grid = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        grid[y][x], fixed[y][x] = bool(dark), True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < size and 0 <= cy + dy < size:
                    put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    if version > 1:
        count = version // 7 + 2
        step = (version * 4 + count * 2 + 1) // (count * 2 - 2) * 2
        places = [6] + sorted(size - 7 - i * step for i in range(count - 1))
        for i, cx in enumerate(places):
            for j, cy in enumerate(places):
                if (i, j) in ((0, 0), (0, count - 1), (count - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        put(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)

    def format_bits(mask):
        rem = mask
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = ((mask << 10) | rem) ^ 0x5412
        bit = lambda i: (bits >> i) & 1
        for i in range(6):
            put(8, i, bit(i))
        put(8, 7, bit(6))
        put(8, 8, bit(7))
        put(7, 8, bit(8))
        for i in range(9, 15):
            put(14 - i, 8, bit(i))
        for i in range(8):
            put(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            put(8, size - 15 + i, bit(i))
        put(8, size - 8, True)

    format_bits(0)
    if version >= 7:
        rem = version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = (version << 12) | rem
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            put(a, b, (bits >> i) & 1)
            put(b, a, (bits >> i) & 1)

    index = 0
    for right in range(size - 1, 0, -2):
        if right <= 6:
            right -= 1
        for vertical in range(size):
            for x in (right, right - 1):
                y = size - 1 - vertical if (right + 1) & 2 == 0 else vertical
                if not fixed[y][x] and index < len(words) * 8:
                    grid[y][x] = bool((words[index >> 3] >> (7 - (index & 7))) & 1)
                    index += 1

    def masked(mask):
        format_bits(mask)
        return [[grid[y][x] ^ (not fixed[y][x] and MASKS[mask](x, y) == 0) for x in range(size)] for y in range(size)]

    def penalty(rows):
        score = 0
        for line in [*rows, *zip(*rows)]:
            run = 1
            for a, b in zip(line, line[1:]):
                run = run + 1 if a == b else 1
                score += 3 if run == 5 else run > 5
        for y in range(size - 1):
            score += 3 * sum(rows[y][x] == rows[y][x + 1] == rows[y + 1][x] == rows[y + 1][x + 1]
                             for x in range(size - 1))
        return score + abs(sum(map(sum, rows)) * 20 // (size * size) - 10) * 10

    best = min(range(8), key=lambda mask: penalty(masked(mask)))
    return masked(best)


def png(text, scale=10, border=4):
    rows = matrix(text)
    width = (len(rows) + border * 2) * scale
    blank = b'\x00' + b'\xff' * width
    lines = [blank] * (border * scale)
    for row in rows:
        pixels = b''.join((b'\x00' if dark else b'\xff') * scale for dark in [False] * border + row + [False] * border)
        lines += [b'\x00' + pixels] * scale
    lines += [blank] * (border * scale)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, width, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(lines), 9)) + chunk(b'IEND', b''))
