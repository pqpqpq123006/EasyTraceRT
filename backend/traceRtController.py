import socket
import os
import time
from resolveTarget import resolve_target
from probeSender import build_echo_request
from handleRes import handle_res
from parseRes import CODE_TIMEOUT,interpret



def trace_route(target: str, max_hops: int = 30, timeout: float = 1.0) -> dict:
    """从 ttl=1 开始逐跳探测，直到目标回应或到达 max_hops。"""
    target_ip = resolve_target(target)
    ident = os.getpid() & 0xFFFF   # 用进程号当 ICMP id，方便认领自己的响应
    hops = []
    is_find = False

    for ttl in range(1, max_hops + 1):
        # 按 THINK.md 的设计：每个 TTL 新建一个探测套接字
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, ttl)
        packet = build_echo_request(ident, ttl)

        start = time.time()
        sock.sendto(packet, (target_ip, 0))
        res = handle_res(sock, ident, start + timeout)
        rtt = round((time.time() - start) * 1000, 2)
        sock.close()

        if res is None:
            hops.append({
                "ttl": ttl, "ip": None, "rtt_ms": None,
                "code": CODE_TIMEOUT, "message": "超时",
            })
            continue

        parsed, ip = res
        code, message = interpret(parsed["type"])
        hops.append({
            "ttl": ttl, "ip": ip, "rtt_ms": rtt,
            "code": code, "message": message,
        })

        if parsed["type"] == 0:    # 目标显式回应，结束
            is_find = True
            break
        if parsed["type"] == 3:    # 不可达，再往后探测也没意义
            break

    return {
        "target": target,
        "ip": target_ip,
        "success": is_find,
        "hops": hops,
    }


# 方便脱离 FastAPI 单独测试：python icmp_tracer.py www.baidu.com
if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "www.baidu.com"
    result = trace_route(target)
    print(f"目标 {result['target']} ({result['ip']})，是否到达：{result['success']}")
    for hop in result["hops"]:
        print(hop)