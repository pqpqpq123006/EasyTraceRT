import socket

def resolve_target(target):
    """可以处理域名和普通IP"""
    return socket.gethostbyname(target)