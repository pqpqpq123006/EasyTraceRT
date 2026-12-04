# 项目介绍

使用 Python 实现一个网络路由追踪程序，通过 Socket 编程发送 ICMP 探测报文，接收并解析路由器或目标主机返回的 ICMP 响应，逐跳获取数据包经过的路由节点。

前端使用 React 构建可视化界面，后端使用 FastAPI 提供网络请求接口，并实时向前端推送路由追踪结果。

## 快速开始

### 环境要求

- Windows（原始 ICMP 套接字需要管理员权限）
- Python 3.10+（`trace-backend/.venv` 已安装 FastAPI、Uvicorn）
- Node.js 20+ 与 npm

### 1. 启动后端

用**管理员身份**打开 PowerShell：

```powershell
cd trace-backend
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

后端地址：`http://127.0.0.1:8000`  
接口文档：`http://127.0.0.1:8000/docs`

> 如果 `.venv` 不存在，先执行：
>
> ```powershell
> cd trace-backend
> python -m venv .venv
> .\.venv\Scripts\python.exe -m pip install fastapi uvicorn
> ```

### 2. 启动前端

另开一个普通 PowerShell：

```powershell
cd trace-frontend
npm install
npm run dev
```

打开 `http://localhost:5173`。

前端默认请求 `http://127.0.0.1:8000`。如果后端地址不同，在 `trace-frontend/.env` 中配置：

```text
VITE_API_BASE=http://127.0.0.1:8000
```

修改后重启 `npm run dev`。

### 3. 开始追踪

在页面输入目标域名或 IP，设置最大跳数、超时和每跳探测次数，点击“开始追踪”。

可以直接用这三个目标测试：

- `127.0.0.1`
- `www.cqupt.edu.cn`
- `www.sina.com.cn`

> 后端必须以管理员身份运行，否则会提示创建原始套接字失败（WinError 10013）。  
> 同一时间只运行一个追踪任务。

## 文档说明

- 具体详细的设计文档参见docs/THINK.md
- 理解的重难点参见docs/SIMPLE_THINK.md
