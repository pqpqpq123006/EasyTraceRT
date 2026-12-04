"""FastAPI 入口：HTTP 接口、追踪任务管理和 SSE 推送。"""

import asyncio
import json
import socket
import threading
import uuid

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from traceRtController import trace_route

app = FastAPI(title="My-traceRT API")

# 允许 React 开发服务器（默认 5173 端口）跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 任务只保存在当前进程内存里，所以 uvicorn 只能开一个 worker
tasks = {}


class TraceRequest(BaseModel):
    target: str = Field(..., description="域名或 IP，例如 www.baidu.com")
    max_hops: int = Field(30, ge=1, le=64, description="最大跳数")
    timeout: float = Field(1.0, gt=0, le=5, description="单次探测超时时间（秒）")
    probes_per_hop: int = Field(3, ge=1, le=5, description="每跳探测次数")


class TraceTask:
    """一次追踪任务：后台线程跑 trace_route，事件放进 asyncio 队列。"""

    def __init__(self, req: TraceRequest, loop):
        self.id = uuid.uuid4().hex
        self.req = req
        self.loop = loop
        self.queue = asyncio.Queue()
        self.stop_event = threading.Event()

    def emit(self, event: dict):
        """从后台线程安全地把事件放回事件循环。"""
        # asyncio.Queue()本身线程不安全，需要call_soon_threadsafe来保证不会出现并发问题，才好放心地put_nowait不等待队列空位处理
        self.loop.call_soon_threadsafe(self.queue.put_nowait, event)

    def run(self):
        try:
            result = trace_route(
                self.req.target,
                max_hops=self.req.max_hops,
                timeout=self.req.timeout,
                probes_per_hop=self.req.probes_per_hop,
                on_hop=lambda hop: self.emit({"type": "hop", "hop": hop}),
                stop_event=self.stop_event,
            )
            self.emit({"type": "done", "result": result})
        except Exception as exc:
            self.emit({"type": "error", "message": str(exc)})


@app.post("/api/traceroute/start")
async def start_trace(req: TraceRequest):
    task = TraceTask(req, asyncio.get_running_loop())
    tasks[task.id] = task
    threading.Thread(target=task.run, daemon=True).start()
    return {"task_id": task.id}

# SSE事件
async def sse_events(task: TraceTask):
    try:
        while True:
            event = await task.queue.get()  # 这里的event就是{"type": "hop", "hop": hop}这种东西
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"  # 不return而是持续送出分片数据，前面加data统一数据格式
            if event["type"] in ("done", "error"):
                break
    finally:
        # 页面关掉或正常结束：通知后台线程别再探测，并回收任务
        task.stop_event.set()
        tasks.pop(task.id, None)

# SSE订阅逐跳推送(向前端)
@app.get("/api/traceroute/stream/{task_id}")
async def stream_trace(task_id: str):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在或已结束")
    return StreamingResponse(
        sse_events(task),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/traceroute/stop/{task_id}")
def stop_trace(task_id: str):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在或已结束")
    task.stop_event.set()
    return {"task_id": task_id, "stopped": True}


@app.get("/api/trace")
def trace(
    target: str = Query(..., description="域名或 IP，例如 www.baidu.com"),
    max_hops: int = Query(30, ge=1, le=64, description="最大跳数"),
    timeout: float = Query(1.0, gt=0, le=5, description="单次探测超时时间（秒）"),
    probes_per_hop: int = Query(3, ge=1, le=5, description="每跳探测次数"),
):
    # 用 def 而不是 async def：原始套接字是阻塞的，FastAPI 会自动放到线程池里跑，
    # 这样不会卡住整个事件循环。
    try:
        return trace_route(target, max_hops=max_hops, timeout=timeout,
                           probes_per_hop=probes_per_hop)
    except socket.gaierror:
        raise HTTPException(status_code=400, detail=f"无法解析目标：{target}")
    except PermissionError:
        raise HTTPException(status_code=500, detail="创建原始套接字失败，请用管理员身份运行后端")


@app.get("/")
def index():
    return {"name": "My-traceRT", "usage": "/api/trace?target=www.baidu.com"}
