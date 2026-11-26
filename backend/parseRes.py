# E:响应解析模块
import struct

def parse_response(data: bytes):
    """
    收到的数据 = IP 头 + ICMP 报文。
    先按 IHL 跳过 IP 头，再取 ICMP 的 type/code/id/seq。
    """
    ip_header_len = (data[0] & 0x0F) * 4
    icmp = data[ip_header_len:]
    if len(icmp) < 8:
        return None

    icmp_type, icmp_code = icmp[0], icmp[1]
    icmp_id, icmp_seq = struct.unpack("!HH", icmp[4:8])

    # 差错报文（type 3/11）的负载 = 原始 IP 头 + 原始 ICMP 头（前 8 字节）
    inner_id = None
    if icmp_type in (3, 11) and len(icmp) >= 28:
        inner_ip_len = (icmp[8] & 0x0F) * 4
        inner = icmp[8 + inner_ip_len:]
        if len(inner) >= 8:
            inner_id = struct.unpack("!H", inner[4:6])[0]

    return {
        "type": icmp_type,
        "code": icmp_code,
        "id": icmp_id,
        "seq": icmp_seq,
        "inner_id": inner_id,
    }

# 返回给前端的业务状态码
CODE_REPLY = 0          # 目标主机回复 Echo Reply
CODE_TTL_EXCEEDED = 1   # 中途路由器回复 Time Exceeded
CODE_UNREACHABLE = 2    # 目标不可达
CODE_TIMEOUT = 3        # 本次探测没有收到任何响应
CODE_UNKNOWN = 9        # 收到了，但不是上面这几种

def interpret(icmp_type: int):
    """把 ICMP type 翻译成给前端的业务码和文案。"""
    if icmp_type == 0:
        return CODE_REPLY, "目标已响应"
    if icmp_type == 11:
        return CODE_TTL_EXCEEDED, "中转路由响应（TTL 用完）"
    if icmp_type == 3:
        return CODE_UNREACHABLE, "目标不可达"
    return CODE_UNKNOWN, "未知响应"