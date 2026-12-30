export type Mode = 'agent' | 'ask'
export interface Summary { id: string; title: string; updated: number; running: boolean }
export interface Info {
  root: string; name: string; branch: string; model: string; ready: boolean
  tasks: Summary[]; skills: { name: string; description: string }[]
}
export interface Memory { key: string; kind: string; body: string }
export interface McpServer {
  name: string
  title: string
  description: string
  transport: string
}
export interface McpTool {
  name: string
  description: string
  parameters: { name: string; required: boolean; description: string }[]
  requiresApproval: boolean
  allowedInAsk: boolean
}
export interface Step { actor: string; name: string; label: string; status: string; output?: string }
export interface Turn { query: string; mode: Mode; steps: Step[]; answer?: string; error?: string }
export interface Task extends Summary {
  turns: Turn[]
  plan: { content: string; status: string }[]
  stopping?: boolean
  approval?: { id: string; action: string; content: Record<string, string> }
}

export async function api<T>(route: string, data: object = {}): Promise<T> {
  const response = await fetch('/api/' + route, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Bluemark': '1' },
    body: JSON.stringify(data),
  })
  if (response.status >= 500 || response.headers.get('content-type') !== 'application/json')
    throw new Error('无法连接本地服务，请启动 Bluemark 后重试')
  const result = await response.json()
  if (!response.ok) throw new Error(result.error)
  return result
}
