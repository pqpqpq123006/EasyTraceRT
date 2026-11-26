import struct

# ---------- B. 构造 ICMP Echo Request ----------
def checksum(data: bytes) -> int:
    """ICMP 校验和：16 位反码求和。"""
    if len(data) % 2:
        data += b"\x00"
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) + data[i + 1]
    total = (total >> 16) + (total & 0xFFFF)
    total += total >> 16
    return ~total & 0xFFFF


def build_echo_request(ident: int, seq: int) -> bytes:
    """ICMP Echo Request：type=8 code=0，8 字节 ICMP 头 + 40 字节数据。"""
    header = struct.pack("!BBHHH", 8, 0, 0, ident, seq)
    payload = b"my-traceRT" * 4
    chksum = checksum(header + payload)
    header = struct.pack("!BBHHH", 8, 0, chksum, ident, seq)
    return header + payload