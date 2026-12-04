# F：结果管理模块
from parseRes import (
    TARGET_REACHED, DESTINATION_UNREACHABLE, HOP_REACHED,
    RECEIVE_ERROR, INVALID_RESPONSE, TIMEOUT,
)

# 同一跳多次探测结果不一致时，按这个顺序取第一个出现过的状态
STATUS_PRIORITY = [
    TARGET_REACHED, DESTINATION_UNREACHABLE, HOP_REACHED,
    RECEIVE_ERROR, INVALID_RESPONSE, TIMEOUT,
]


class ResultManager:
    """按 TTL 保存每次探测结果，并生成最终返回给 FastAPI 的数据。"""

    def __init__(self):
        self.hops = {}

    def add_probe(self, ttl: int, result: dict):
        """记录一次探测结果。"""
        self.hops.setdefault(ttl, []).append(result)

    def build_hop(self, ttl: int) -> dict:
        """把某一跳的多条探测结果聚合成一条。"""
        probes = self.hops[ttl]

        ip = next((p["source_ip"] for p in probes if p["source_ip"]), None)
        rtts = [p["rtt"] for p in probes]
        valid = [rtt for rtt in rtts if rtt is not None]
        avg_rtt = round(sum(valid) / len(valid), 2) if valid else None

        status = next(s for s in STATUS_PRIORITY if any(p["status"] == s for p in probes))
        message = next(p["message"] for p in probes if p["status"] == status)

        return {
            "hop": ttl,
            "ip": ip,
            "rtts": rtts,
            "avg_rtt": avg_rtt,
            "status": status,
            "message": message,
        }

    def build(self, target: str, target_ip: str, reached: bool) -> dict:
        """把每一跳的多条探测结果聚合成前端要的格式。"""
        hops = [self.build_hop(ttl) for ttl in sorted(self.hops)]
        return {
            "target": target,
            "ip": target_ip,
            "success": reached,
            "hops": hops,
        }
