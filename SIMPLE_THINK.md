# 模块原理简要

## A.域名解析

调用ipaddress.IPv4Address(ip)保证传入IP正确
调用socket.gethostbyname()返回

## B.主循环

以最大跳数决定最大循环次数（通过TTL++）
每次TTL耗尽，返回ICMP Time Exceeded（超时）报文，recvfrom() 返回的源 IP 就是发出超时报文的路由器 IP

## C.报文发送

校验和：检查数据是否发生意外变化，头部校验和注入checknum
指定协议：创建socket设定socket.SOCK_RAW(使用原始套接字)+socket.IPPROTO_ICMP(处理ICMP协议)

## D.响应接受模块

动态维护过期时间，ddl前持续接收包，处理timeout和receive_err

## E.响应解析

套接字IPPROTO_ICMP：OS创建一个用于接收 IPv4 网络中 ICMP 协议报文的 RAW Socket，所以data会有IP头+ICMP报文
拿IHL跳过IP头，从ICMP里面拿到属性字典（type、seq、code...）
