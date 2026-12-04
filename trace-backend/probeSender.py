# 探测报文发送模块
import socket
import struct # py和二进制数据转换
import time

# 校验和
def checksum(data: bytes) -> int:  # 发送和接收方使用相同算法求和
    """ICMP 校验和：16 位反码求和。"""
    if len(data) % 2:
        data += b"\x00"   # 非奇数补字节
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) + data[i + 1]  # 两个字节组成16位整数（第一个要往前移动8位）
    total = (total >> 16) + (total & 0xFFFF)   
    total += total >> 16
    return ~total & 0xFFFF

# 传入标识符+序列号
def build_echo_request(ident: int, seq: int) -> bytes:
    """ICMP Echo Request：type=8 code=0，8 字节 ICMP 头 + 40 字节数据。"""
    # ICMP Header 8字节结构(Type=8,Code=0...)
    header = struct.pack("!BBHHH", 8, 0, 0, ident, seq) # (1,1,2,2,2)
    payload = b"my-traceRT" * 4
    chksum = checksum(header + payload)
    header = struct.pack("!BBHHH", 8, 0, chksum, ident, seq) # 打包成二进制数据
    return header + payload

# ==== 对主循环暴露 ====

# 创建原始套接字并设置 TTL（调用API就行）
def create_probe_socket(ttl: int):
    """创建 ICMP 原始套接字，并设置本次探测的 TTL。"""
    sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, ttl)
    return sock

# 发送探测报文，返回发送时间（交给接收模块算 RTT）
def send_probe(sock, target_ip: str, ident: int, seq: int) -> float:
    """构造 Echo Request 并通过套接字发送。"""
    packet = build_echo_request(ident, seq)
    sent_at = time.time()
    sock.sendto(packet, (target_ip, 0))
    return sent_at