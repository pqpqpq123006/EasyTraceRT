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
| sse-starlette | 向前端实时推送追踪结果 |
| Pydantic | 请求参数及响应数据校验 |

核心网络通信使用 Python 原生 Socket，不直接调用系统 TraceRT 命令或第三方路由追踪封装。

### 2.2 模块划分

后端分为以下六个核心模块：

#### A. 域名解析模块（DNS Resolver）

**职责：** 将用户输入的域名或 IP 地址统一转换为目标 IPv4 地址。

输入：IP或域名（DNS解析）

输出：
- 目标 IPv4 地址
- 原始输入地址

#### B. 路由追踪控制模块（Traceroute Controller）

**职责：** 控制整个路由追踪过程，是各个功能模块的调度中心。（主循环）

核心参数：
- `target_ip`：目标 IP。
- `max_hops`：最大跳数。
- `timeout`：单次探测超时时间。
- `probes_per_hop`：每跳探测次数。
- `is_finished`：是否结束追踪。

流程：
1. 从 TTL = 1 开始循环。
2. 将当前 TTL 传递给报文发送模块。
3. 接收探测结果。
4. 根据解析结果判断是否继续追踪。
5. 记录当前跳数的探测结果。
6. 如果确认抵达目标、收到终止性错误或达到最大跳数，则结束追踪。
7. 否则 TTL 加 1，开始下一轮探测。

#### C. 探测报文发送模块（Probe Sender）

**职责：** 创建并发送 ICMP Echo Request 探测报文。

输入：
- 目标 IP
- 当前 TTL
- ICMP 标识符（Identifier）- 区分不同的探测任务（如一个查baidu，一个查google）
- 序列号（Sequence Number）- 区分一组任务中的报文（查baidu时Identifier不变，seq递增）

处理流程：

1. 创建或获取 ICMP 原始 Socket。
2. 设置当前 IP 数据报的 TTL。
3. 构造 ICMP Echo Request。
4. 设置 Identifier 和 Sequence Number。
5. 记录发送时间。
6. 通过 `sendto()` 发送报文。

涉及的 Socket API：

| API | 用途 |
|---|---|
| `socket.socket()` | 创建原始套接字 |
| `setsockopt()` | 设置 TTL |
| `sendto()` | 发送 ICMP 报文 |

输出：
- 发送状态
- 发送时间
- 探测报文标识信息

#### D. 响应接收模块（Response Receiver）

**职责：** 接收操作系统交付的 ICMP 响应报文，并处理接收过程中的异常。

输入：
- ICMP 接收 Socket
- 超时时间
- 当前探测报文的标识信息

处理流程：

1. 调用 `recvfrom()` 等待 ICMP 响应。
2. 接收到报文后，获取原始报文数据和来源 IP。
3. 根据 Identifier、Sequence Number 等信息匹配当前探测任务。
4. 记录接收时间。
5. 计算 RTT。
6. 将原始报文及相关信息交给响应解析模块。

异常处理：

| 情况 | 处理方式 |
|---|---|
| 接收超时 | 返回超时状态 |
| Socket 权限不足 | 返回权限错误 |
| Socket 创建失败 | 返回 Socket 初始化错误 |
| 接收过程发生异常 | 返回接收错误 |
| 收到无关报文 | 忽略并继续等待 |

输出：
- 原始 ICMP 报文
- 来源 IP
- RTT
- 接收状态

#### E. 响应解析模块（ICMP Parser）

**职责：** 解析接收到的 ICMP 报文，根据 Type 和 Code 判断响应含义。

解析内容：
- IP 首部长度
- ICMP Type
- ICMP Code
- Identifier
- Sequence Number
- 响应来源 IP

主要 ICMP 类型：

| Type | Code | 含义 | 处理方式 |
|---|---|---|---|
| 0 | 0 | Echo Reply | 确认目标响应，结束追踪 |
| 3 | 不同值 | Destination Unreachable | 根据 Code 判断不可达原因 |
| 8 | 0 | Echo Request | 发送请求类型，不作为目标响应 |
| 11 | 0 / 1 | Time Exceeded | 记录中间路由节点，继续追踪 |

其中：

- Type 11：路由器返回 TTL 超时报文，记录来源 IP。
- Type 0：结合来源 IP、Identifier 和 Sequence Number，确认是否为目标对当前探测的 Echo Reply。
- Type 3：需要进一步检查 Code，例如网络不可达、主机不可达、通信被禁止等。
- Type 8：属于请求报文，不作为接收结果中的成功响应。

输出统一的解析结果：

```python
{
    "status": "HOP_REACHED",
    "source_ip": "192.168.1.1",
    "icmp_type": 11,
    "icmp_code": 0,
    "rtt": 12.5
}
```

建议定义以下业务状态：

| 状态 | 含义 |
|---|---|
| HOP_REACHED | 收到中间路由器响应 |
| TARGET_REACHED | 确认抵达目标 |
| DESTINATION_UNREACHABLE | 目标或中间节点报告不可达 |
| TIMEOUT | 等待超时 |
| RECEIVE_ERROR | 接收异常 |
| INVALID_RESPONSE | 无效或无法识别的响应 |

#### F. 结果管理模块（Result Manager）

**职责：** 统一管理每一跳的探测结果，并向 FastAPI 提供结果数据。

每一跳保存：

- 跳数（TTL）
- 路由器 IP
- 每次探测的 RTT
- 平均 RTT
- ICMP 响应类型
- 当前跳数状态

例如：

```json
{
    "hop": 1,
    "ip": "192.168.1.1",
    "rtts": [12.5, 13.2, 11.8],
    "avg_rtt": 12.5,
    "status": "HOP_REACHED"
}
```

如果某次探测超时，则对应 RTT 记为 null。

### 2.3 后端整体调用关系

```text
FastAPI
   │
   ▼
Traceroute Controller
   │
   ├── DNS Resolver
   │
   ├── Probe Sender
   │       └── 原始 Socket
   │
   ├── Response Receiver
   │       └── 原始 Socket
   │
   ├── ICMP Parser
   │
   └── Result Manager
           │
           ▼
       SSE 实时推送
```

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

## 四、前后端通信设计

采用 HTTP + SSE。

### 4.1 接口设计

| 接口 | 方法 | 功能 |
|---|---|---|
| `/api/traceroute/start` | POST | 创建路由追踪任务 |
| `/api/traceroute/stream/{task_id}` | GET | 订阅追踪结果 |
| `/api/traceroute/stop/{task_id}` | POST | 停止追踪任务 |

### 4.2 通信流程

1. React 提交目标地址和追踪参数。
2. FastAPI 创建追踪任务，返回 Task ID。
3. React 建立 SSE 连接。
4. 后端执行路由追踪。
5. 每完成一跳，将结果推送给 React。
6. React 更新路由结果表格。
7. 追踪完成后，后端推送结束事件。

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