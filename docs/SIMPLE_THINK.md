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

## 整体调用关系

```text
FastAPI
   │
   ▼
B. 路由追踪控制模块
   │
   ├── A. 域名解析
   │
   ├── C. 探测报文发送
   │       └── 原始 Socket（C 创建后交给 D）
   │
   ├── D. 响应接收
   │       └── E. 响应解析（由 D 调用）
   │
   └── F. 结果管理
           │
           ▼
       FastAPI 返回 / SSE 实时推送
```

## 前后端通信：流式事件链路（自梳理-不一定对）

后端：请求 -> 任务 -> 流式事件 -> SSE接口

首先是请求：TraceRequest(打包了target,max_hop,ttl等追踪的配置)
然后是任务：将请求的**信息**和asyncio事件**循环**(get_running_loop)记录到任务里(说白了就是给拿了事件循环的对象，好给后面用)

一个重要的参数on_hop:默认none
但是可以在被调用时传入一个函数对象：main.run里面调用traceRT主循环，它的on_hop=lambda hop: self.emit({"type": "hop", "hop": hop})，然后主循环里出现on_hop(build_hop(...))——这个时候的**on_hop是一个emit函数对象，会触发回调(就是向事件循环告知得到了event这个事件数据字典)**，而build_hop是一个构造前端数据格式的处理函数，这就是探测信息从后端向前端的出口

然后是流式事件到暴露给前端的SSE接口：流式事件sse_events就是在不出现错误时持续await event(这里的数据就是来自事件循环的async.queue.get取事件数据，取不到就等待)然后yield data持续产生数据(sse_events：异步生成器，在迭代器的基础上加上了yield来自动管理如暂停之类的状态)
最后就是@app.get("...")stream_trace，这里主要是FastAPI框架处理HTTP通信
