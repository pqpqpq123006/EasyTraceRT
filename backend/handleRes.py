# D：响应接收模块
import socket
import time
from parseRes import parse_response, interpret, TIMEOUT, RECEIVE_ERROR


def handle_res(sock, ident: int, seq: int, sent_at: float, timeout: float):
    """
    在 deadline 之前一直收包，匹配到本次探测就返回结果；
    等不到返回 TIMEOUT，收包异常返回 RECEIVE_ERROR。
    """
    deadline = sent_at + timeout
    while True:
        remain = deadline - time.time()
        if remain <= 0:
            break
        sock.settimeout(remain)

        try:
            data, addr = sock.recvfrom(2048)
        except socket.timeout:
            break
        except OSError:
            return {
                "status": RECEIVE_ERROR, "source_ip": None,
                "icmp_type": None, "icmp_code": None,
                "rtt": None, "message": "接收异常",
            }

        # 真正的解析逻辑
        res = parse_response(data)
        if res is None:
            continue

        # type 8 是自己刚发出去的请求，Windows 的原始套接字会把它也抄一份给我们
        if res["type"] == 8:
            continue

        # Echo Reply：id 必须是我们自己的
        if res["type"] == 0:
            matched = res["id"] == ident and res["seq"] == seq
        # Time Exceeded / Unreachable：原请求的 id 藏在 ICMP 负载里
        elif res["type"] in (3, 11):
            matched = res["inner_id"] == ident and res["inner_seq"] == seq
        else:
            matched = False

        if not matched:
            continue

        status, message = interpret(res["type"])
        return {
            "status": status,
            "source_ip": addr[0],
            "icmp_type": res["type"],
            "icmp_code": res["code"],
            "rtt": round((time.time() - sent_at) * 1000, 2),
            "message": message,
        }

    return {
        "status": TIMEOUT, "source_ip": None,
        "icmp_type": None, "icmp_code": None,
        "rtt": None, "message": "超时",
    }
