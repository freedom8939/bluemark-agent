<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { Input as AInput } from '@arco-design/web-vue'
import { BookOpen, ChevronRight, CloudUpload, LoaderCircle, MapPin, Plug, RefreshCw, Search } from 'lucide-vue-next'
import { api, type McpServer, type McpTool } from './api'

const icons = { docs: BookOpen, deploy: CloudUpload, amap: MapPin } as Record<string, typeof Plug>
const servers = ref<McpServer[]>([])
const selected = ref<McpServer>()
const filter = ref('')
const catalog = reactive(new Map<string, McpTool[]>())
const pending = reactive(new Set<string>())
const errors = reactive(new Map<string, string>())
const current = computed(() => selected.value?.name ?? '')
const tools = computed(() => catalog.get(current.value) ?? [])
const results = computed(() => {
  const query = filter.value.trim().toLowerCase()
  return tools.value.filter(tool => [tool.name, tool.description].join(' ').toLowerCase().includes(query))
})

function select(server: McpServer) {
  selected.value = server
  filter.value = ''
  if (!catalog.has(server.name)) load(server.name)
}

async function load(name = '') {
  if (pending.has(name)) return
  pending.add(name)
  errors.delete(name)
  try {
    if (name) {
      catalog.set(name, await api<McpTool[]>('mcp/tools', { name }))
    } else {
      servers.value = await api<McpServer[]>('mcp/servers')
      if (servers.value.length) select(servers.value[0])
    }
  } catch (error) {
    errors.set(name, error instanceof Error ? error.message : '读取失败，请重试')
  } finally {
    pending.delete(name)
  }
}
onMounted(() => load())
</script>

<template>
  <div class="manager">
    <div v-if="servers.length" class="services" aria-label="已接入的 MCP 服务">
      <button v-for="server in servers" :key="server.name" :aria-pressed="current === server.name"
        :class="['service', server.name]" @click="select(server)">
        <span class="symbol"><component :is="icons[server.name] || Plug" /></span>
        <span><strong>{{ server.title }}</strong><small>{{ server.name }} · {{ server.transport }}</small></span>
      </button>
    </div>
    <template v-if="selected">
      <p class="overview">{{ selected.description }}。查看列表只读取工具定义，不会执行工具。</p>
      <div class="controls">
        <strong>工具列表</strong>
        <span v-if="catalog.has(current)">{{ filter.trim() ? results.length + ' / ' : '' }}{{ tools.length }}</span>
        <a-input v-model="filter" allow-clear aria-label="搜索工具" placeholder="搜索工具名称或功能">
          <template #prefix><Search :size="15" /></template>
        </a-input>
        <button class="icon" :disabled="pending.has(current)" title="刷新工具列表" aria-label="刷新工具列表" @click="load(current)">
          <RefreshCw :size="16" :class="{spin: pending.has(current)}" />
        </button>
      </div>
    </template>
    <div v-if="errors.has(current)" class="notice" role="alert">
      <span>{{ errors.get(current) }}{{ tools.length ? '，下方保留上次读取的列表。' : '' }}</span>
      <button @click="load(current)">重试</button>
    </div>
    <div v-if="!tools.length && pending.has(current)" class="empty" role="status">
      <LoaderCircle class="spin" :size="16" /> 正在读取{{ selected?.title ?? '服务' }}列表…
    </div>
    <div v-else-if="!results.length && !errors.has(current)" class="empty">
      {{ !servers.length ? '暂无已接入的服务' : tools.length ? '未找到匹配的工具' : '该服务暂无工具' }}
    </div>
    <div v-else :key="current" class="tools">
      <details v-for="tool in results" :key="tool.name">
        <summary>
          <ChevronRight :size="16" />
          <div>
            <div class="tool-head">
              <strong>{{ tool.name.slice(('mcp__' + current + '__').length) }}</strong>
              <span v-if="!tool.allowedInAsk" class="mode">仅 Agent</span>
              <span :class="{confirm: tool.requiresApproval}">{{ tool.requiresApproval ? '需确认' : '免确认' }}</span>
            </div>
            <p>{{ tool.description }}</p>
          </div>
        </summary>
        <div class="parameters">
          <div>调用名称 <code>{{ tool.name }}</code></div>
          <div v-for="param in tool.parameters" :key="param.name">
            <code>{{ param.name }}</code> {{ param.required ? '必填' : '选填' }} {{ param.description }}
          </div>
          <div v-if="!tool.parameters.length">无需参数</div>
        </div>
      </details>
    </div>
  </div>
</template>

<style scoped>
.manager { color:#242b39 }
.services { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:10px }
.service { padding:14px; text-align:left; justify-content:flex-start; gap:11px; border:1px solid var(--line); border-radius:12px }
.service:hover { background:var(--wash) }
.service[aria-pressed=true] { border-color:#7195ff; background:#f3f7ff; color:#2452da }
.service small { display:block; font-size:12px; color:#697485; margin-top:5px }
.symbol { display:grid; place-items:center; width:34px; height:34px; border-radius:9px; color:#3562ed; background:#e3ecff }
.deploy .symbol { color:#7452c8; background:#efe9ff }
.amap .symbol { color:#078663; background:#dcf6ed }
.overview { font-size:13px; line-height:1.7; color:#657085; margin:14px 0 20px }
.controls,.tool-head,.notice { display:flex; align-items:center; gap:8px }
.controls { margin-bottom:10px }
.controls span { font-size:12px; color:var(--muted) }
.controls .arco-input-wrapper { border-radius:8px; margin-left:auto; width:min(56%,230px) }
.controls .icon:disabled { pointer-events:none }
.tools { max-height:min(40vh,370px); overflow:auto; scrollbar-width:thin; overflow-wrap:anywhere }
details { border-top:1px solid var(--line) }
summary { display:grid; grid-template-columns:16px minmax(0,1fr); gap:8px; cursor:pointer; padding:15px 6px; list-style:none }
summary:hover { background:#f8faff }
summary:focus-visible { outline-offset:-2px }
summary > svg { color:#788291; margin-top:2px }
details[open] summary > svg { transform:rotate(90deg) }
.tool-head strong { font:600 14px/1.5 Consolas,monospace; margin-right:auto }
.tool-head span { font-size:12px; color:#157956; background:#e9f7f1; border-radius:5px; padding:2px 7px; white-space:nowrap }
.tool-head .confirm { color:#9b5906; background:#fff3df }
.tool-head .mode { color:#53617d; background:#f1f3f8 }
summary p { color:#59667a; font-size:13px; line-height:1.7; margin:4px 0 0; white-space:pre-line }
.parameters { background:var(--wash); color:#606c81; padding:10px 12px; margin:0 6px 14px 30px; border-radius:8px; line-height:1.9; font-size:13px }
.parameters code { background:none; padding:0; font-size:13px; color:#263759 }
.notice { background:#fff6e9; padding:12px; border-radius:9px; color:#895000; line-height:1.6; margin-bottom:10px }
.notice button { color:var(--blue); margin-left:auto; flex:none }
.empty svg { vertical-align:middle }
@media (max-width:620px) {
  .services { grid-template-columns:repeat(3,1fr); gap:5px }
  .service { padding:10px 1px; flex-direction:column; gap:7px; font-size:13px; text-align:center }
  .service small { display:none }
  .symbol { width:28px; height:28px }
  .overview { margin:10px 0 }
  .tool-head { flex-wrap:wrap; gap:4px }
  .tool-head strong { width:100% }
  .tools { max-height:38vh }
  .controls { gap:4px }
  .controls .arco-input-wrapper { flex:1; margin-left:6px }
}
</style>
