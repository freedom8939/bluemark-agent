<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Dropdown as ADropdown, Doption as ADoption, Tooltip as ATooltip } from '@arco-design/web-vue'
import { ArrowUp, AtSign, Bot, Bug, Check, ChevronDown, CodeXml, FlaskConical,
  FolderSearch, MessageCircle, Plus, ScanSearch, Square, Zap } from 'lucide-vue-next'
import type { Info, Mode } from './api'

const props = defineProps<{ home: boolean; busy: boolean; stopping?: boolean; info?: Info; sending: boolean }>()
const emit = defineEmits<{
  submit: [text: string, mode: Mode]; stop: []; open: [view: string]
}>()
const text = ref('')
const mode = ref<Mode>('agent')
const field = ref<HTMLTextAreaElement>()
const options = [
  { name: '理解项目', icon: FolderSearch, color: '#366df2', text: '请梳理当前项目的目录结构、核心模块和程序入口，说明一次请求的完整执行流程。', mode: 'ask' },
  { name: '代码审查', icon: ScanSearch, color: '#8654dd', text: '请审查当前项目的核心代码，按严重程度列出潜在问题，给出文件位置、复现条件和修复建议。', mode: 'ask' },
  { name: '修复 Bug', icon: Bug, color: '#eb7834', text: '请先定位以下问题的根因，再做最小修改并运行回归测试。问题现象是', mode: 'agent' },
  { name: '编写测试', icon: FlaskConical, color: '#009877', text: '请查找现有测试，针对核心逻辑中尚未覆盖的边界情况补充单元测试，运行后报告结果。', mode: 'agent' },
] as const
const model = computed(() => {
  const id = props.info?.model
  return id?.toLowerCase().startsWith('deepseek-')
    ? 'DeepSeek ' + id.slice(9).split('-').map(w => w[0]?.toUpperCase() + w.slice(1)).join(' ')
    : id || '模型设置'
})
watch(text, async () => {
  await nextTick()
  const el = field.value
  if (el) {
    el.style.height = 'auto'
    el.style.height = el.scrollHeight + 'px'
  }
})
function fill(value: string, type = mode.value) {
  text.value = value
  mode.value = type
  nextTick(() => field.value?.focus())
}
function insert(value: string) {
  const index = field.value?.selectionStart ?? text.value.length
  const left = text.value.slice(0,index).replace(/[@/]$/, '')
  fill(left + value + ' ' + text.value.slice(field.value?.selectionEnd ?? index))
  const caret = left.length + value.length + 1
  nextTick(() => field.value?.setSelectionRange(caret, caret))
}
function keydown(e: KeyboardEvent) {
  if (e.isComposing || e.keyCode === 229) return
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  } else if (['@', '/'].includes(e.key) && !/\S$/.test(text.value.slice(0, field.value?.selectionStart))) {
    e.preventDefault()
    emit('open', e.key === '@' ? 'files' : 'skills')
  }
}
function send() {
  if (text.value.trim() && !props.busy && !props.sending)
    emit('submit', text.value.trim(), mode.value)
}
defineExpose({ insert, fill, clear: () => { text.value = '' } })
</script>

<template>
  <div class="composer">
    <textarea ref="field" v-model="text" maxlength="24000" rows="2" aria-label="任务描述"
      :placeholder="home ? '描述你的任务，输入 @ 引用文件，/ 使用技能' : '继续输入任务或追问…'"
      @keydown="keydown"></textarea>
    <div class="toolbar">
      <a-dropdown position="bl" trigger="click" @select="value => emit('open', String(value))">
        <button class="add" aria-label="添加上下文"><Plus :size="19" /></button>
        <template #content>
          <a-doption value="files"><AtSign />引用项目文件</a-doption>
          <a-doption value="skills"><Zap />使用技能</a-doption>
        </template>
      </a-dropdown>
      <span class="divider"></span>
      <a-dropdown position="bl" trigger="click" @select="value => mode = value as Mode">
        <button class="chip" aria-label="切换模式">
          <Bot v-if="mode === 'agent'" :size="18"/><MessageCircle v-else />
          {{ mode === 'agent' ? 'Agent' : 'Ask' }} <ChevronDown :size="14" />
        </button>
        <template #content>
          <a-doption value="agent"><Bot />Agent · 确认后执行 <Check v-if="mode === 'agent'" /></a-doption>
          <a-doption value="ask"><MessageCircle />Ask · 只读问答 <Check v-if="mode === 'ask'" /></a-doption>
        </template>
      </a-dropdown>
      <div class="grow"></div>
      <button class="chip model" @click="emit('open','settings')" aria-label="模型与设置">
        <svg v-if="model.startsWith('DeepSeek')" width="21" height="18" viewBox="0 0 28 22" fill="#4879ff" stroke="none">
          <path d="M27 3q-3-1-6 2-2-2-5-2l3 5q-1 5-5 1L9 5C4 1-1 6 1 12c2 7 11 11 17 6l4 1-2-3q4-3 4-8l3-5ZM5 8q3-2 10 6-5 4-10-6Z"/>
          <circle cx="5" cy="11" r="1" fill="white"/>
        </svg>
        <CodeXml v-else />
        <span>{{ model }}</span><ChevronDown :size="14" />
      </button>
      <a-tooltip v-if="busy" :content="stopping ? '停止中' : '停止任务'">
        <button class="send" aria-label="停止任务" :disabled="stopping" @click="emit('stop')"><Square :size="14" fill="white" /></button>
      </a-tooltip>
      <a-tooltip v-else content="发送任务 (Enter)">
        <button class="send" aria-label="发送任务" :disabled="!text.trim() || sending" @click="send"><ArrowUp :size="21" :stroke-width="2.4"/></button>
      </a-tooltip>
    </div>
  </div>
  <div v-if="home" class="suggestions">
    <button v-for="option in options" :key="option.name" @click="fill(option.text,option.mode)">
      <component :is="option.icon" :color="option.color" :size="17"/>{{ option.name }}
    </button>
  </div>
</template>
