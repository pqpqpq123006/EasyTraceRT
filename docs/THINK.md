# TraceRT 路由追踪程序设计文档

## 一、项目概述

使用 Python 实现一个网络路由追踪程序，通过 Socket 编程发送 ICMP 探测报文，接收并解析路由器或目标主机返回的 ICMP 响应，逐跳获取数据包经过的路由节点。

前端使用 React 构建可视化界面，后端使用 FastAPI 提供网络请求接口，并实时向前端推送路由追踪结果。

## 二、后端设计

### 2.1 技术选型

| 技术 | 用途 |
|---|---|
| Python | 后端开发语言 |
| FastAPI | HTTP 接口与任务管理 |
| socket | 原始套接字创建、ICMP 报文收发 |
| struct | ICMP 二进制报文解析 |
| asyncio | 异步任务调度 |
| StreamingResponse（Starlette 内置） | 以 SSE 格式向前端实时推送 |
| Pydantic | 请求参数及响应数据校验 |

核心网络通信使用 Python 原生 Socket，不直接调用系统 TraceRT 命令或第三方路由追踪封装。

### 2.2 模块划分

后端分为以下六个核心模块：

#### A. 域名解析模块（resolveTarget.py）

**职责：** 将用户输入的域名或 IP 地址统一转换为目标 IPv4 地址；解析失败时抛出 `socket.gaierror`（同步接口转 400，SSE 任务通过 `error` 事件通知）。

输入：IP 或域名（先用 `ipaddress.IPv4Address` 检查输入是不是合法 IPv4；不是 IP 再走 DNS）

输出：
- 目标 IPv4 地址

函数：`resolve_target(target) -> str`

#### B. 路由追踪控制模块（traceRtController.py）

**职责：** 只负责编排整个追踪过程：调用 A 解析目标、调用 C 发送探测、调用 D 接收并处理响应、调用 F 保存结果；不构造报文、不直接收发 Socket、不解析 ICMP。

核心参数：
- `target`：原始目标（域名或 IP）。
- `target_ip`：解析后的目标 IP。
- `max_hops`：最大跳数。
- `timeout`：单次探测超时时间。
- `probes_per_hop`：每跳探测次数。
- `on_hop`：可选回调，每跳结束时把该跳结果交给调用方（SSE 推送用）。
- `stop_event`：可选 `threading.Event`，外部用来停止追踪。

状态变量：
- `is_finished`：是否结束追踪。
- `reached`：是否已抵达目标。
- `seq`：探测序号，从 0 开始，每发一次报文加 1。

流程：
1. 调用 A 得到 `target_ip`；用 `os.getpid() & 0xFFFF` 作为本次任务的 Identifier。
2. 从 TTL = 1 开始循环：
   1. 若 `stop_event` 被设置，结束追踪。
   2. 调用 C 的 `create_probe_socket(ttl)` 创建套接字并设置 TTL。
   3. 对 `probes_per_hop` 次探测：
      - 若 `stop_event` 被设置，结束本跳。
      - `seq += 1`。
      - 调用 C 的 `send_probe()` 发送报文，得到发送时间。
      - 调用 D 的 `handle_res()` 得到本次探测结果。
      - 把结果交给 F 的 `add_probe()` 记录。
      - 若状态为 `TARGET_REACHED`：`reached = True`、`is_finished = True`，结束本跳。
      - 若状态为 `DESTINATION_UNREACHABLE`：`is_finished = True`，结束本跳。
   4. 若本跳已有探测结果且 `on_hop` 不为空，调用 `on_hop(manager.build_hop(ttl))` 推送本跳结果。
   5. 关闭套接字。
   6. 若 `is_finished` 为真则结束追踪，否则 TTL 加 1。
3. 调用 F 的 `build()` 生成最终返回给 FastAPI 的 JSON。

终止条件：
- 状态为 `TARGET_REACHED`。
- 状态为 `DESTINATION_UNREACHABLE`。
- TTL 达到 `max_hops`。
- `stop_event` 被设置（前端点了停止）。

说明：
- `TIMEOUT`、`RECEIVE_ERROR` 不终止追踪，继续下一次探测 / 下一跳。
- 抵达目标的最后一跳可能不足 `probes_per_hop` 次探测。
- 停止时已经完成的跳仍会通过 `on_hop` 推送，最终结果只包含已经探测到的部分。
- 命令行单独测试时不用传 `on_hop` 和 `stop_event`，保持默认 `None`。

输出：`{target, ip, success, hops}`，由 F 生成。

#### C. 探测报文发送模块（probeSender.py）

**职责：** 创建 ICMP 原始套接字、设置 TTL、构造并发送 Echo Request。只负责“发”，不接收、不解析、不计算 RTT、不保存结果。

设计该模块前置知识：
- 知道ICMP的特征字段确定输入参数，然后注入

输入：
- 目标 IP
- 当前 TTL
- ICMP 标识符（Identifier）- 区分不同的探测任务（如一个查baidu，一个查google）
- 序列号（Sequence Number）- 区分一组任务中的报文（查baidu时Identifier不变，seq递增）

对外函数：

| 函数 | 作用 |
|---|---|
| `create_probe_socket(ttl) -> socket` | 创建原始套接字并设置 `IP_TTL` |
| `send_probe(sock, target_ip, ident, seq) -> float` | 构造 Echo Request、记录发送时间并调用 `sendto()`，返回发送时间 |

处理流程：

1. 创建 ICMP 原始 Socket。
2. 设置当前 IP 数据报的 TTL。
3. 构造 ICMP Echo Request（type=8、code=0、校验和、Identifier、Sequence Number）。
4. 记录发送时间。
5. 通过 `sendto()` 发送报文。

涉及的 Socket API：

| API | 用途 |
|---|---|
| `socket.socket()` | 创建原始套接字 |
| `setsockopt()` | 设置 TTL |
| `sendto()` | 发送 ICMP 报文 |

输出：
- 套接字：交给 D 接收响应。
- 发送时间：交给 D 计算 RTT。

异常：
- 无管理员权限创建原始套接字 → 抛 `PermissionError`（同步接口转 500，SSE 任务通过 `error` 事件通知）。
- `sendto()` 失败 → 抛 `OSError`，向上传递。

#### D. 响应接收模块（handleRes.py）

**职责：** 用 C 返回的套接字收包，按 Identifier + Sequence Number 匹配本次探测，丢弃无关报文，计算 RTT，把报文交给 E 解析，返回本次探测结果；不决定是否结束追踪（由 B 决定）。

输入：
- ICMP 接收 Socket
- 本次探测的 Identifier、Sequence Number
- 发送时间
- 超时时间

处理流程：

1. `deadline = 发送时间 + 超时时间`。
2. 循环调用 `recvfrom()`，每次用剩余时间设置 `settimeout()`。
3. 收到报文后调用 E 的 `parse_response()`；解析失败、Type=8、id/seq 不匹配的报文都丢弃，继续等待。
4. 匹配成功：Echo Reply 比对 `id + seq`；Time Exceeded、Unreachable 比对报文负载中原始请求的 `id + seq`。
5. 接收时间 − 发送时间 = RTT（毫秒，保留 2 位小数）。
6. 调用 E 的 `interpret()` 得到业务状态和文案。
7. 返回本次探测结果。

异常处理：

| 情况 | 处理方式 |
|---|---|
| 接收超时 | 返回 `TIMEOUT` 结果 |
| 接收过程发生 `OSError` | 返回 `RECEIVE_ERROR` 结果 |
| 收到无关报文 | 忽略并继续等待 |

输出（每次探测一条）：

```python
{
    "status": "HOP_REACHED",
    "source_ip": "192.168.1.1",
    "icmp_type": 11,
    "icmp_code": 0,
    "rtt": 12.5,
    "message": "中转路由响应（TTL 用完）"
}
```

超时或接收错误时，`source_ip`、`icmp_type`、`icmp_code`、`rtt` 为 `None`，`status` 分别为 `TIMEOUT`、`RECEIVE_ERROR`。

#### E. 响应解析模块（parseRes.py）

**职责：** 只做两件事：把原始字节解析成字段；把 ICMP Type 映射成业务状态。不碰 Socket、不算 RTT、不保存结果、不决定追踪是否结束。

解析内容：
- IP 首部长度（IHL）
- ICMP Type、Code
- Identifier、Sequence Number
- 差错报文中原始请求的 Identifier、Sequence Number

对外函数：

| 函数 | 作用 |
|---|---|
| `parse_response(data) -> dict` | 跳过 IP 头，取出 ICMP 字段（含差错报文内层的 id/seq） |
| `interpret(icmp_type) -> (status, message)` | Type → 业务状态 + 中文文案 |

主要 ICMP 类型：

| Type | Code | 含义 | 解析结果 |
|---|---|---|---|
| 0 | 0 | Echo Reply | `TARGET_REACHED`（目标响应） |
| 3 | 不同值 | Destination Unreachable | `DESTINATION_UNREACHABLE`（Code 可细分原因，当前统一处理） |
| 8 | 0 | Echo Request | D 在匹配阶段已丢弃；E 兜底为 `INVALID_RESPONSE` |
| 11 | 0 / 1 | Time Exceeded | `HOP_REACHED`（中间路由） |
| 其他 | — | 无法识别 | `INVALID_RESPONSE` |

业务状态（全项目唯一来源，其他模块从这里 import）：

| 状态 | 含义 |
|---|---|
| HOP_REACHED | 收到中间路由器响应 |
| TARGET_REACHED | 确认抵达目标 |
| DESTINATION_UNREACHABLE | 目标或中间节点报告不可达 |
| TIMEOUT | 等待超时（由 D 产生，不是 ICMP 类型） |
| RECEIVE_ERROR | 接收异常（由 D 产生，不是 ICMP 类型） |
| INVALID_RESPONSE | 无效或无法识别的响应 |

E 只输出字段字典和状态，`source_ip`、`rtt` 由 D 产生并写入探测结果。

#### F. 结果管理模块（resultManager.py）

**职责：** 只保存和聚合每跳的探测结果，向 B 提供最终数据。不解析 ICMP、不碰 Socket、不决定追踪是否结束。

对外接口（`ResultManager` 类）：

| 接口 | 作用 |
|---|---|
| `manager = ResultManager()` | 创建结果管理器 |
| `manager.add_probe(ttl, result)` | 记录一次探测结果 |
| `manager.build_hop(ttl)` | 把某一跳的多次探测结果聚合成一条（SSE 每跳推送用） |
| `manager.build(target, target_ip, reached)` | 生成最终返回数据 |

`build()` 内部就是对每一跳调用 `build_hop()`，再拼上 `target`、`ip`、`success`、`hops`。

每一跳保存：

- 跳数（TTL）
- 路由器 IP：该跳第一个非空的来源 IP
- 每次探测的 RTT（超时为 `null`）
- 平均 RTT：只对非空 RTT 求平均，保留 2 位小数；全部超时为 `null`
- 跳状态：按优先级取该跳出现过的第一个状态
- 状态文案：与跳状态对应的中文说明

同一跳多次探测结果不一致时，状态优先级：

`TARGET_REACHED` > `DESTINATION_UNREACHABLE` > `HOP_REACHED` > `RECEIVE_ERROR` > `INVALID_RESPONSE` > `TIMEOUT`

例如：

```json
{
    "hop": 1,
    "ip": "192.168.1.1",
    "rtts": [12.5, 13.2, 11.8],
    "avg_rtt": 12.5,
    "status": "HOP_REACHED",
    "message": "中转路由响应（TTL 用完）"
}
```

探测次数 = `len(rtts)`；抵达目标的最后一跳可能不足 `probes_per_hop` 次。

顶层返回：

```json
{
    "target": "www.baidu.com",
    "ip": "110.242.68.66",
    "success": true,
    "hops": []
}
```

### 2.3 后端整体调用关系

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

任务管理（`task_id`、事件队列、停止信号）放在 `main.py`，不属于 A–F 的 ICMP 核心模块；`main.py` 每收到一跳就通过 SSE 的 `hop` 事件推给前端。

## 三、前端设计

### 3.1 技术选型

采用 React 构建 GUI，使用 HTTP 与后端交互，通过 SSE 接收实时路由追踪结果。

### 3.2 界面模块

#### A. 目标地址输入模块

- 输入 IPv4 地址或域名。
- 提供开始追踪按钮。
- 提供停止追踪按钮。

#### B. 追踪参数配置模块

- 最大跳数。
- 单次探测超时时间。
- 每跳探测次数。

#### C. 路由结果展示模块

使用表格展示：

| 跳数 | IP 地址 | 探测次数 | RTT | 状态 |
|---|---|---|---|---|
| 1 | 192.168.1.1 | 3 | 12.5ms | 成功 |
| 2 | 10.0.0.1 | 3 | 25ms | 成功 |
| 3 | * | 3 | 超时 | 超时 |

#### D. 任务状态模块

展示：
- 等待开始
- 正在追踪
- 追踪完成
- 追踪失败
- 已停止（用户点了停止）

## 四、前后端通信设计

采用 HTTP + SSE。

### 4.1 接口设计

| 接口 | 方法 | 功能 |
|---|---|---|
| `/api/traceroute/start` | POST | 创建路由追踪任务 |
| `/api/traceroute/stream/{task_id}` | GET | 订阅追踪结果 |
| `/api/traceroute/stop/{task_id}` | POST | 停止追踪任务 |

SSE 用 FastAPI/Starlette 自带的 `StreamingResponse` 实现，不额外依赖 `sse-starlette`。

`POST /api/traceroute/start` 的请求体：

```json
{
    "target": "www.cqupt.edu.cn",
    "max_hops": 30,
    "timeout": 1.0,
    "probes_per_hop": 3
}
```

返回：

```json
{"task_id": "0f1e2d..."}
```

`stream` 每行一个事件（格式为 `data: JSON`）：

```text
data: {"type": "hop", "hop": {...}}

data: {"type": "done", "result": {...}}
```

出错时推送：

```text
data: {"type": "error", "message": "..."}
```

任务保存在进程内存里，uvicorn 只能开一个 worker；`GET /api/trace` 保留作同步调试接口，一次返回完整结果。

### 4.2 通信流程

1. React 提交目标地址和追踪参数。
2. FastAPI 创建追踪任务，返回 `task_id`。
3. React 用 `EventSource` 连接 `stream/{task_id}`。
4. 后端在后台线程执行路由追踪。
5. 每完成一跳，后端推送一条 `hop` 事件。
6. React 更新路由结果表格。
7. 追踪完成、出错或被停止时，后端推送 `done` / `error` 事件并关闭连接。
8. React 需要停止时调用 `stop/{task_id}`，后端在下一次探测前结束任务。

## 五、测试与验证

按照作业要求，使用以下三个目标进行测试：

| 测试目标 | 测试内容 |
|---|---|
| `www.cqupt.edu.cn` | 域名解析、外网路由追踪 |
| `www.sina.com.cn` | 域名解析、外网路由追踪 |
| `127.0.0.1` | 本地回环地址探测 |

重点验证：

1. DNS 解析是否正常。
2. 是否能够获取中间路由器的 IP。
3. 是否能够正确识别 ICMP Type 和 Code。
4. 是否能够判断目标到达。
5. 是否能够处理超时和不可达情况。
6. GUI 是否能够实时展示探测结果。

## 六、设计总结

本程序采用模块化设计，将域名解析、探测报文发送、响应接收、响应解析、路由追踪控制和结果管理分离。

后端通过原始 Socket 实现 ICMP 报文通信，由路由追踪控制模块组织逐跳探测过程，最终通过 FastAPI 和 SSE 将追踪结果实时传递给 React 前端。