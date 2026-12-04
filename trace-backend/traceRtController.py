import os
from resolveTarget import resolve_target
from probeSender import create_probe_socket, send_probe
from handleRes import handle_res
from resultManager import ResultManager
from parseRes import TARGET_REACHED, DESTINATION_UNREACHABLE



def trace_route(target: str, max_hops: int = 30, timeout: float = 1.0,
                probes_per_hop: int = 3, on_hop=None, stop_event=None) -> dict:
    """从 ttl=1 开始逐跳探测，直到目标回应或到达 max_hops。"""
    target_ip = resolve_target(target)
    ident = os.getpid() & 0xFFFF   # 用进程号当 ICMP id，方便认领自己的响应
    manager = ResultManager()
    is_finished = False
    reached = False
    seq = 0

    for ttl in range(1, max_hops + 1):
        if stop_event is not None and stop_event.is_set():
            is_finished = True
            break
        # 按 THINK.md 的设计：每个 TTL 新建一个探测套接字
        sock = create_probe_socket(ttl)
        for _ in range(probes_per_hop):
            if stop_event is not None and stop_event.is_set():
                is_finished = True
                break
            seq += 1
            sent_at = send_probe(sock, target_ip, ident, seq)
            result = handle_res(sock, ident, seq, sent_at, timeout)
            manager.add_probe(ttl, result)

            if result["status"] == TARGET_REACHED:    # 目标显式回应，结束
                reached = True
                is_finished = True
                break
            if result["status"] == DESTINATION_UNREACHABLE:    # 不可达，再往后探测也没意义
                is_finished = True
                break
        if ttl in manager.hops and on_hop is not None:
            on_hop(manager.build_hop(ttl))
        sock.close()
        if is_finished:
            break

    return manager.build(target, target_ip, reached)


# 方便脱离 FastAPI 单独测试：python icmp_tracer.py www.baidu.com
if __name__ == "__main__":
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else "www.baidu.com"
    result = trace_route(target)
    print(f"目标 {result['target']} ({result['ip']})，是否到达：{result['success']}")
    for hop in result["hops"]:
        print(hop)
