import { useEffect, useRef, useState } from 'react'
import './App.css'

// 后端地址：默认本机 8000；需要换地址时在 .env 里写 VITE_API_BASE
const API_BASE: string = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

type Hop = {
  hop: number
  ip: string | null
  rtts: (number | null)[]
  avg_rtt: number | null
  status: string
  message: string
}

type TraceResult = {
  target: string
  ip: string
  success: boolean
  hops: Hop[]
}

type StreamEvent =
  | { type: 'hop'; hop: Hop }
  | { type: 'done'; result: TraceResult }
  | { type: 'error'; message: string }

type Phase = 'idle' | 'starting' | 'running' | 'stopping' | 'done' | 'stopped' | 'error'

const PRESETS = ['127.0.0.1', 'www.cqupt.edu.cn', 'www.sina.com.cn']

const STATUS_TEXT: Record<string, string> = {
  TARGET_REACHED: '到达',
  HOP_REACHED: '中转',
  DESTINATION_UNREACHABLE: '不可达',
  TIMEOUT: '超时',
  RECEIVE_ERROR: '收包失败',
  INVALID_RESPONSE: '未知响应',
}

const STATUS_CLASS: Record<string, string> = {
  TARGET_REACHED: 'ok',
  HOP_REACHED: 'hop',
  DESTINATION_UNREACHABLE: 'bad',
  TIMEOUT: 'muted',
  RECEIVE_ERROR: 'bad',
  INVALID_RESPONSE: 'muted',
}

function App() {
  const [target, setTarget] = useState('')
  const [maxHops, setMaxHops] = useState(30)
  const [timeoutSec, setTimeoutSec] = useState(1)
  const [probesPerHop, setProbesPerHop] = useState(3)
  const [hops, setHops] = useState<Hop[]>([])
  const [phase, setPhase] = useState<Phase>('idle')
  const [error, setError] = useState('')
  const [result, setResult] = useState<TraceResult | null>(null)

  const esRef = useRef<EventSource | null>(null)
  const taskRef = useRef<string | null>(null)
  const stopRequestedRef = useRef(false)

  // 组件卸载时关掉 SSE，后端会因此设置 stop_event，不会留一个空跑的任务
  useEffect(() => {
    return () => {
      esRef.current?.close()
    }
  }, [])

  const busy = phase === 'starting' || phase === 'running' || phase === 'stopping'

  const phaseText: Record<Phase, string> = {
    idle: '等待开始',
    starting: '正在创建任务…',
    running: '正在追踪…',
    stopping: '正在停止…',
    done: result?.success ? '追踪完成：已到达目标' : '追踪结束：未到达目标',
    stopped: '已停止',
    error: '追踪失败',
  }

  const closeStream = () => {
    esRef.current?.close()
    esRef.current = null
  }

  const startTrace = async () => {
    if (busy) return

    const host = target.trim()
    if (!host) {
      setError('请先输入域名或 IP')
      return
    }
    if (
      !Number.isFinite(maxHops) || maxHops < 1 || maxHops > 64 ||
      !Number.isFinite(timeoutSec) || timeoutSec <= 0 || timeoutSec > 5 ||
      !Number.isFinite(probesPerHop) || probesPerHop < 1 || probesPerHop > 5
    ) {
      setError('参数超出范围：最大跳数 1-64，超时 0-5 秒，每跳探测 1-5 次')
      return
    }

    closeStream()
    stopRequestedRef.current = false
    setHops([])
    setResult(null)
    setError('')
    setPhase('starting')

    try {
      // 这里的 target 就是输入框里的目标，传给后端 POST 的 JSON
      const res = await fetch(`${API_BASE}/api/traceroute/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target: host,
          max_hops: maxHops,
          timeout: timeoutSec,
          probes_per_hop: probesPerHop,
        }),
      })
      if (!res.ok) {
        throw new Error(`创建任务失败（HTTP ${res.status}）`)
      }

      const data = (await res.json()) as { task_id: string }
      taskRef.current = data.task_id

      const es = new EventSource(`${API_BASE}/api/traceroute/stream/${data.task_id}`)
      esRef.current = es
      setPhase('running')

      es.onmessage = (event) => {
        const msg = JSON.parse(event.data) as StreamEvent

        if (msg.type === 'hop') {
          setHops((prev) =>
            prev.some((h) => h.hop === msg.hop.hop) ? prev : [...prev, msg.hop],
          )
          return
        }

        if (msg.type === 'done') {
          setHops(msg.result.hops)
          setResult(msg.result)
          setPhase(msg.result.success ? 'done' : stopRequestedRef.current ? 'stopped' : 'done')
          closeStream()
          taskRef.current = null
          return
        }

        setError(msg.message)
        setPhase('error')
        closeStream()
        taskRef.current = null
      }

      es.onerror = () => {
        es.close()
        if (esRef.current === es) {
          esRef.current = null
          setPhase((prev) => (prev === 'done' || prev === 'stopped' || prev === 'error' ? prev : 'error'))
          setError((prev) => prev || 'SSE 连接中断，请确认后端是否在运行')
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
      setPhase('error')
    }
  }

  const stopTrace = async () => {
    if (phase !== 'running' || !taskRef.current) return
    stopRequestedRef.current = true
    setPhase('stopping')
    try {
      await fetch(`${API_BASE}/api/traceroute/stop/${taskRef.current}`, { method: 'POST' })
    } catch {
      // 任务可能刚好结束；done 事件会负责收尾
    }
  }

  return (
    <main className="page">
      <header className="hero-head">
        <p className="eyebrow">My-traceRT</p>
        <h1>路由追踪</h1>
        <p className="subtitle">发送 ICMP Echo Request，按 TTL 逐跳收集路由器响应。</p>
      </header>

      <section className="card controls">
        <div className="field field-target">
          <label htmlFor="target">目标（域名或 IP）</label>
          <input
            id="target"
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') void startTrace()
            }}
            placeholder="例如 www.cqupt.edu.cn 或 127.0.0.1"
            disabled={busy}
          />
          <div className="presets">
            {PRESETS.map((preset) => (
              <button
                key={preset}
                type="button"
                className="preset"
                onClick={() => setTarget(preset)}
                disabled={busy}
              >
                {preset}
              </button>
            ))}
          </div>
        </div>

        <div className="field-row">
          <div className="field">
            <label htmlFor="max-hops">最大跳数</label>
            <input
              id="max-hops"
              type="number"
              min={1}
              max={64}
              value={maxHops}
              onChange={(e) => setMaxHops(Number(e.target.value))}
              disabled={busy}
            />
          </div>
          <div className="field">
            <label htmlFor="timeout">超时（秒）</label>
            <input
              id="timeout"
              type="number"
              min={0.1}
              max={5}
              step={0.1}
              value={timeoutSec}
              onChange={(e) => setTimeoutSec(Number(e.target.value))}
              disabled={busy}
            />
          </div>
          <div className="field">
            <label htmlFor="probes">每跳探测次数</label>
            <input
              id="probes"
              type="number"
              min={1}
              max={5}
              value={probesPerHop}
              onChange={(e) => setProbesPerHop(Number(e.target.value))}
              disabled={busy}
            />
          </div>
        </div>

        <div className="actions">
          <button
            type="button"
            className="primary"
            onClick={startTrace}
            disabled={busy || !target.trim()}
          >
            开始追踪
          </button>
          <button
            type="button"
            className="secondary"
            onClick={stopTrace}
            disabled={phase !== 'running'}
          >
            停止
          </button>
          <span className={`phase phase-${phase}`}>{phaseText[phase]}</span>
        </div>

        {error && <p className="error-banner">{error}</p>}
      </section>

      <section className="card results">
        <div className="results-head">
          <h2>探测结果</h2>
          {result && (
            <p className="meta">
              目标 {result.target} → {result.ip}，共 {result.hops.length} 跳，
              {result.success ? '已到达' : '未到达'}
            </p>
          )}
        </div>

        {hops.length === 0 ? (
          <p className="empty">
            {phase === 'running'
              ? '正在等待第一跳…'
              : phase === 'stopped'
                ? '已停止，没有探测结果。'
                : '还没有结果，输入目标后点“开始追踪”。'}
          </p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>IP 地址</th>
                  <th>探测</th>
                  <th>RTT</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                {hops.map((hop) => (
                  <tr key={hop.hop}>
                    <td className="num">{hop.hop}</td>
                    <td className="mono">{hop.ip ?? '*'}</td>
                    <td className="num">{hop.rtts.length}</td>
                    <td className="mono">
                      {hop.avg_rtt == null ? '—' : `${hop.avg_rtt.toFixed(2)} ms`}
                      {hop.rtts.some((rtt) => rtt == null) && <span className="dim">（含超时）</span>}
                    </td>
                    <td>
                      <span className={`badge ${STATUS_CLASS[hop.status] ?? 'muted'}`} title={hop.message}>
                        {STATUS_TEXT[hop.status] ?? hop.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <footer className="hint">后端需以管理员身份运行（原始套接字）；接口地址 {API_BASE}</footer>
    </main>
  )
}

export default App
