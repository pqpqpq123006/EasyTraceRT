import ipaddress
import socket

def resolve_target(target):
    """可以处理域名和普通IP的socket自带的API"""
    target = target.strip()
    # 先检查是不是合法 IPv4，不是再交给 DNS
    try:
        ipaddress.IPv4Address(target)
        return target
    except ValueError:
        return socket.gethostbyname(target)   # 返回IP str