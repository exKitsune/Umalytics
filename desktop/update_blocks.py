"""Signed content-defined block maps for portable desktop releases."""
from __future__ import annotations

import hashlib
import mmap
import struct

# A two-byte marker occurs roughly once per 64 KiB of packed data. Searching
# in native code cheaply resynchronizes after insertions, unlike fixed offsets.
MARKER = b'\xc7\x68'
MIN_BLOCK = 8 * 1024
MAX_BLOCK = 128 * 1024
PREFIX = b'Umalytics-blocks-v1\0'
ENTRY = struct.Struct('<I32s')
HEADER = len(PREFIX) + 32
SIGNATURE = 64


def map_limit(size):
    return HEADER + ((size + MIN_BLOCK - 1) // MIN_BLOCK) * ENTRY.size + SIGNATURE


def chunks(data):
    start = 0
    while start < len(data):
        end = min(start + MAX_BLOCK, len(data))
        marker = data.find(MARKER, start + MIN_BLOCK, end)
        if marker >= 0:
            end = marker + len(MARKER)
        yield start, end - start, hashlib.sha256(data[start:end]).digest()
        start = end


def sign_map(executable, key):
    body = PREFIX + hashlib.sha256(executable).digest() + b''.join(
        ENTRY.pack(size, digest) for _, size, digest in chunks(executable))
    return body + key.sign(body)


def verify_map(raw, manifest, public_key):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    size = manifest['bytes']
    if not HEADER + ENTRY.size + SIGNATURE <= len(raw) <= map_limit(size):
        raise ValueError('Invalid release block map length.')
    body = raw[:-SIGNATURE]
    try:
        Ed25519PublicKey.from_public_bytes(public_key).verify(raw[-SIGNATURE:], body)
    except InvalidSignature as error:
        raise ValueError('Invalid release block map signature.') from error
    if (body[:HEADER] != PREFIX + bytes.fromhex(manifest['sha256'])
            or (len(body) - HEADER) % ENTRY.size):
        raise ValueError('Release block map does not match this update.')
    entries = list(ENTRY.iter_unpack(body[HEADER:]))
    if (sum(n for n, _ in entries) != size or not 1 <= entries[-1][0] <= MAX_BLOCK
            or any(not MIN_BLOCK <= n <= MAX_BLOCK for n, _ in entries[:-1])):
        raise ValueError('Invalid release block sizes.')
    return entries


def plan_download(installed, entries):
    """Return (start, end exclusive, source offset or None for network) in target order."""
    with installed.open('rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        index = {(size, digest): offset for offset, size, digest in chunks(data)}

    # Keep the largest matching runs. Avoid a round trip to save a few KiB
    # and bound request count even if a new packer fragments the whole file.
    local = []
    pos = 0
    for size, digest in entries:
        offset = index.get((size, digest))
        if offset is not None:
            if local and local[-1][1] == pos and local[-1][2] + pos - local[-1][0] == offset:
                local[-1][1] += size
            else:
                local.append([pos, pos + size, offset])
        pos += size
    keep = sorted(local, key=lambda block: block[1] - block[0], reverse=True)[:24]
    plan = []
    cursor = 0
    for start, end, offset in sorted(keep):
        if end - start < 256 * 1024:
            continue
        if cursor < start:
            plan.append((cursor, start, None))
        plan.append((start, end, offset))
        cursor = end
    if cursor < pos:
        plan.append((cursor, pos, None))
    return plan
