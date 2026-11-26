# D：响应接收模块
import socket
import time
from parseRes import parse_response

def handle_res(sock, ident: int, deadline: float):
    """
    在 deadline 之前一直收包，返回 (解析结果, 来源 IP)；
    超时返回 None。收到无关报文就丢掉继续等。
    """
    while True:
        remain = deadline - time.time()
        if remain <= 0:
            return None
        sock.settimeout(remain)

        try:
            data, addr = sock.recvfrom(2048)
        except socket.timeout:
            return None

        res = parse_response(data)
        if res is None:
            continue

        # type 8 是自己刚发出去的请求，Windows 的原始套接字会把它也抄一份给我们
        if res["type"] == 8:
            continue

        # Echo Reply：id 必须是我们自己的
        if res["type"] == 0 and res["id"] == ident:
            return res, addr[0]

        # Time Exceeded / Unreachable：原请求的 id 藏在 ICMP 负载里
        if res["type"] in (3, 11) and res["inner_id"] == ident:
            return res, addr[0]