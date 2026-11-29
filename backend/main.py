"""FastAPI 入口：把 traceRtController 的探测结果通过 HTTP 交给前端。"""

import socket

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from traceRtController import trace_route

app = FastAPI(title="My-traceRT API")

# 允许 React 开发服务器（默认 5173 端口）跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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