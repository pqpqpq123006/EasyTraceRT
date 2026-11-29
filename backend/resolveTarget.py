import socket

def resolve_target(target):
    """可以处理域名和普通IP的socket自带的API"""
    return socket.gethostbyname(target)   # 返回IP str