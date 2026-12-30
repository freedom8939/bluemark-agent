<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Input as AInput, Message, Modal as AModal, Popconfirm as APopconfirm } from '@arco-design/web-vue'
import { BrainCircuit, ChevronDown, FileCode2, FolderClosed, GitBranch, History, Layers3, LoaderCircle, Menu, MessageSquare, PanelLeft, Plug, SquarePen, Trash2, Zap } from 'lucide-vue-next'
import Composer from './Composer.vue'
import Conversation from './Conversation.vue'
import McpManager from './McpManager.vue'
import { api, type Info, type Memory, type Mode, type Summary, type Task } from './api'

const info = ref<Info>()
const offline = ref('')
const panel = ref('')
const filter = ref('')
const slim = ref(false)
const mobile = ref(false)
const task = ref<Task>()
const sending = ref(false)
const composer = ref<InstanceType<typeof Composer>>()
const paths = ref<string[]>([])
const memories = ref<Memory[]>([])
const loading = ref(false)
const titles: Record<string,string> = {
  files: '引用项目文件', search: '搜索任务', skills: '技能库', memory: '项目记忆',
  settings: '工作区设置', mcp: 'MCP 管理',
}
const list = computed(() => info.value?.tasks ?? [])
const running = computed(() => list.value.find(t => t.running))
const matches = (label: string) => label.toLowerCase().includes(filter.value.trim().toLowerCase())
const found = computed(() => list.value.filter(t => matches(t.title)))
const shownFiles = computed(() => paths.value.filter(matches).slice(0,100))
let timer: number
let selected = ''
let polling = false
function fail(e: unknown) { Message.error(e instanceof Error ? e.message : '请求失败，请重试') }

async function refresh() {
  try {
    info.value = await api<Info>('info')
    offline.value = ''
  } catch { offline.value = '本地服务未连接' }
}
async function poll() {
  const id = running.value?.id
  if (!id || sending.value || polling) return
  polling = true
  try {
    const snapshot = await api<Task>('task', {id})
    if (sending.value || running.value?.id !== id) return
    if (selected === id) task.value = snapshot
    if (!snapshot.running || offline.value) await refresh()
  } catch {
    offline.value = '本地服务未连接'
    await refresh()
    if (!offline.value && !running.value && task.value?.running) reset()
  } finally { polling = false }
}
function reset() {
  selected = ''
  task.value = undefined
  panel.value = ''
  mobile.value = false
  composer.value?.fill('', 'agent')
}
async function select(id: string) {
  if (sending.value) return
  selected = id
  panel.value = ''
  mobile.value = false
  try {
    const result = await api<Task>('task', {id})
    if (selected !== id) return
    task.value = result
    composer.value?.fill('',result.turns.at(-1)?.mode)
  } catch (e) { fail(e); selected = task.value?.id || ''; await refresh() }
}
async function action(route: string, args: object = {}) {
  if (sending.value) return
  sending.value = true
  try {
    const result = await api<Task>(route, {id: task.value?.id, ...args})
    selected = result.id
    task.value = result
    if (route === 'start') {
      composer.value?.clear()
      await refresh()
      // A short turn may already be complete before the first polling interval.
      if (!running.value && !offline.value)
        task.value = await api<Task>('task', { id: result.id })
    }
  } catch (e) { fail(e); await refresh() }
  finally { sending.value = false }
}
function submit(query: string, mode: Mode) {
  if (running.value) {
    Message.warning('请先完成或停止正在执行的任务')
    return
  }
  if (!info.value?.ready || offline.value) return open('settings')
  action('start', {query,mode})
}
async function remove(id: string) {
  try {
    const tasks = await api<Summary[]>('delete',{id})
    if (info.value) info.value.tasks = tasks
    if (id === selected) reset()
  } catch (e) { fail(e) }
}
async function open(view: string) {
  panel.value = view
  filter.value = ''
  mobile.value = false
  loading.value = true
  try {
    if (view === 'files') paths.value = await api<string[]>('files')
    if (view === 'memory') memories.value = await api<Memory[]>('memory')
    if (['settings','search','skills'].includes(view)) await refresh()
  } catch (e) { fail(e); panel.value = '' }
  finally { loading.value = false }
}
function insert(value: string) {
  panel.value = ''
  composer.value?.insert(value)
}
function shortcut(e: KeyboardEvent) {
  if (e.key === 'Escape') mobile.value = false
  if (e.metaKey || e.ctrlKey) {
    if (e.key.toLowerCase() === 'j' && !sending.value) { e.preventDefault(); reset() }
  }
}
onMounted(async () => {
  window.addEventListener('keydown',shortcut)
  await refresh()
  if (running.value) await select(running.value.id)
  timer = window.setInterval(() => {
    if (running.value) poll()
    else if (offline.value) refresh().then(() => {
      if (!offline.value && task.value?.running && !running.value) select(task.value.id)
    })
  }, 850)
})
onUnmounted(() => {
  window.clearInterval(timer)
  window.removeEventListener('keydown', shortcut)
})
</script>

<template>
  <div class="app" :class="{slim,mobile}">
    <div v-if="mobile" class="shade" @click="mobile=false"></div>
    <aside>
      <div class="brand">
        <img src="/mark.svg" width="32" alt=""/>Bluemark
        <button class="icon" :title="slim ? '展开侧栏' : '收起侧栏'" @click="mobile ? mobile=false : slim=!slim"><PanelLeft /></button>
      </div>
      <nav>
        <button class="new" :class="{active:!task}" :disabled="sending" @click="reset"><SquarePen />新建任务<kbd>Ctrl J</kbd></button>
        <button @click="open('skills')"><Layers3 />技能库</button>
        <button @click="open('mcp')"><Plug />MCP 管理</button>
        <button @click="open('memory')"><BrainCircuit />项目记忆</button>
      </nav>
      <div class="recents">
        <div class="caption">最近任务<button class="icon" title="查看全部任务" @click="open('search')"><History :size="16"/></button></div>
        <div v-if="!list.length" class="empty-history">暂无任务记录</div>
        <div v-for="entry in list" :key="entry.id" class="recent" :class="{chosen: entry.id===task?.id}">
          <button class="row" @click="select(entry.id)">
            <LoaderCircle v-if="entry.running" class="spin"/><MessageSquare v-else />
            <span>{{ entry.title }}</span>
          </button>
          <a-popconfirm v-if="!entry.running" content="删除这条任务和对话记录？" @ok="remove(entry.id)">
            <button class="icon delete" title="删除任务"><Trash2 :size="15"/></button>
          </a-popconfirm>
        </div>
      </div>
      <footer>
        <div class="profile">
          <span class="avatar"><img src="/bit.svg" alt=""/></span>本地用户
        </div>
      </footer>
    </aside>
    <main>
      <header>
        <button class="icon small-menu" title="显示菜单" @click="mobile=true"><Menu/></button>
        <button v-if="slim" class="icon expand" title="展开侧栏" @click="slim=false"><PanelLeft/></button>
        <button class="workspace" @click="open('settings')"><FolderClosed :size="17"/><span>{{ info?.name || '本地工作区' }}</span><ChevronDown :size="14"/></button>
        <template v-if="info?.branch"><span class="divider"></span><span class="branch"><GitBranch :size="15"/>{{ info.branch }}</span></template>
      </header>
      <Conversation v-if="task" :task="task" :sending="sending" @approve="allow => action('approve',{allow, approval:task?.approval?.id})" @retry="turn => composer?.fill(turn.query,turn.mode)" />
      <section :class="task ? 'bottom' : 'welcome'">
        <div class="column">
          <template v-if="!task">
            <img class="mascot" src="/bit.svg" alt="" />
            <h1>今天想构建什么？</h1>
          </template>
          <Composer ref="composer" :home="!task" :info="info" :busy="!!task?.running" :stopping="task?.stopping" :sending="sending" @open="open" @submit="submit" @stop="action('stop')" />
          <button class="resume" v-if="running && !task?.running" @click="select(running.id)">查看正在执行的任务</button>
        </div>
      </section>
    </main>
    <a-modal :visible="!!panel" :title="titles[panel]" :footer="false" :width="panel === 'mcp' ? 740 : 510" :mask-closable="true" @cancel="panel=''">
      <McpManager v-if="panel === 'mcp'" />
      <div class="pane" v-else-if="panel === 'settings'">
        <h3>本地工作区</h3><p>{{ info?.root || '服务未连接' }}</p>
      </div>
      <template v-else>
        <a-input v-if="panel==='files'||panel==='search'" v-model="filter" allow-clear :placeholder="panel==='files'?'按文件名或路径筛选':'搜索任务标题'"/>
        <div v-if="loading" class="empty">正在加载…</div>
        <div v-else-if="offline" class="empty">{{ offline }}，请检查后端服务</div>
        <div v-else-if="panel==='files'" class="results">
          <button v-for="path in shownFiles" :key="path" @click="insert('@' + path)"><FileCode2 />{{ path }}</button>
          <p v-if="!shownFiles.length" class="empty">没有匹配的文件</p>
        </div>
        <div v-else-if="panel==='search'" class="results">
          <button v-for="entry in found" :key="entry.id" @click="select(entry.id)"><MessageSquare/>{{ entry.title }}<small>{{ new Date(entry.updated*1000).toLocaleDateString() }}</small></button>
          <p v-if="!found.length" class="empty">{{ list.length ? '没有匹配的任务' : '新建任务后，可以在这里查找历史对话' }}</p>
        </div>
        <div v-else-if="panel==='skills'" class="results">
          <button v-for="skill in info?.skills" :key="skill.name" @click="insert('请加载并使用 ' + skill.name + ' 技能，')">
            <Zap color="#3562ff"/><span><b>{{ skill.name }}</b><br/>{{ skill.description }}</span>
          </button>
          <p v-if="!info?.skills.length" class="empty">未找到已安装的技能</p>
        </div>
        <div v-else-if="panel==='memory'" class="results">
          <div v-for="item in memories" :key="item.key"><b>{{ item.key }}</b><p>{{ item.body }}</p></div>
          <p v-if="!memories.length" class="empty">暂无项目记忆。在任务中说明长期偏好或项目约定，Agent 会尝试提取并保存。</p>
        </div>
      </template>
    </a-modal>
  </div>
</template>
