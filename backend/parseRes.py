# E:响应解析模块
import struct

def parse_response(data: bytes):
    """
    收到的数据 = IP 头 + ICMP 报文。
    先按 IHL 跳过 IP 头，再取 ICMP 的 type/code/id/seq。
    """
    # 原理：IP头部第一个字节（两个信息，各4bit，第二个IHL是IP首部长度）
    # 取IHL需要与0x0F（00001111）与运算丢掉前4位的版本号。
    # *4是因为IHL的单位是4字节
    ip_header_len = (data[0] & 0x0F) * 4
    icmp = data[ip_header_len:]
    if len(icmp) < 8:
        return None

    icmp_type, icmp_code = icmp[0], icmp[1]
    icmp_id, icmp_seq = struct.unpack("!HH", icmp[4:8])

    # 差错报文（type 3/11）的负载 = 原始 IP 头 + 原始 ICMP 头（前 8 字节）
    inner_id = None
    inner_seq = None
    if icmp_type in (3, 11) and len(icmp) >= 28:
        inner_ip_len = (icmp[8] & 0x0F) * 4  # 取原始IP头IHL
        inner = icmp[8 + inner_ip_len:]      # ICMP头+原始IP头
        if len(inner) >= 8:   
            inner_id, inner_seq = struct.unpack("!HH", inner[4:8])

    return {
        "type": icmp_type,
        "code": icmp_code,
        "id": icmp_id,
        "seq": icmp_seq,
        "inner_id": inner_id,
        "inner_seq": inner_seq,
    }

# 返回给前端的业务状态码
TARGET_REACHED = "TARGET_REACHED"            # 目标主机回复 Echo Reply
HOP_REACHED = "HOP_REACHED"                  # 中途路由器回复 Time Exceeded
DESTINATION_UNREACHABLE = "DESTINATION_UNREACHABLE"  # 目标不可达
TIMEOUT = "TIMEOUT"                          # 本次探测没有收到任何响应
RECEIVE_ERROR = "RECEIVE_ERROR"              # 接收过程发生异常
INVALID_RESPONSE = "INVALID_RESPONSE"        # 收到了，但不是上面这几种

def interpret(icmp_type: int):
    """把 ICMP type 翻译成给前端的业务码和文案。"""
    if icmp_type == 0:
        return TARGET_REACHED, "目标已响应"
    if icmp_type == 11:
        return HOP_REACHED, "中转路由响应（TTL 用完）"
    if icmp_type == 3:
        return DESTINATION_UNREACHABLE, "目标不可达"
    return INVALID_RESPONSE, "未知响应"