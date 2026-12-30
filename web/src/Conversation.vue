<script setup lang="ts">
import MarkdownIt from 'markdown-it'
import { Check, ChevronRight, Circle, CircleCheck, CircleDot, Copy, LoaderCircle, RotateCcw, ShieldCheck, TriangleAlert } from 'lucide-vue-next'
import { Button as AButton, Message } from '@arco-design/web-vue'
import { nextTick, ref, watch } from 'vue'
import type { Task, Turn } from './api'

const props = defineProps<{ task: Task; sending: boolean }>()
defineEmits<{ approve: [allow: boolean]; retry: [turn: Turn] }>()
const markdown = new MarkdownIt({ html: false, breaks: true }).disable('image')
const log = ref<HTMLElement>()
const names: Record<string,string> = {
  read_file: '读取文件', write_file: '写入文件', edit_file: '编辑文件', glob_files: '查找文件',
  shell: '执行命令', todo_write: '更新计划', load_skill: '加载技能', delegate: '委派子任务',
  connect_mcp: '连接 MCP 服务', mcp: '调用 MCP 工具',
  mcp__docs__search: '搜索示例文档', mcp__docs__get_version: '查询示例文档版本',
  mcp__deploy__status: '查询模拟部署状态', mcp__deploy__trigger: '触发模拟部署',
}
const fields: Record<string,string> = {
  command: '命令', path: '文件路径', content: '写入内容', old_text: '原文', new_text: '替换为',
  tool: '工具', arguments: '调用参数',
}
watch(() => props.task, async (value, old) => {
  const el = log.value
  const pin = !el || el.scrollHeight - el.clientHeight - el.scrollTop < 80 || value.id !== old?.id ||
    value.turns.length !== old?.turns.length || (value.approval && !old?.approval)
  await nextTick()
  if (pin && log.value) log.value.scrollTop = log.value.scrollHeight
}, { immediate: true })
async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text)
    Message.success('已复制回答')
  } catch { Message.error('无法访问剪贴板，请手动复制') }
}
</script>

<template>
  <div ref="log" class="conversation">
    <div class="column">
      <article v-for="(turn, i) in task.turns" :key="i">
        <div class="query">{{ turn.query }}</div>
        <div class="sender"><img src="/mark.svg" alt="" width="22">Bluemark</div>
        <details v-for="(step,j) in turn.steps" :key="j" class="step">
          <summary>
            <LoaderCircle v-if="step.status === 'running'" class="spin"/>
            <TriangleAlert v-else-if="step.status === 'error'" color="#c77023"/>
            <Check v-else color="#0a9a79"/>
            <b v-if="step.actor !== '主 Agent'">{{ step.actor }}</b>
            {{ names[step.name] || step.name.replace(/^mcp__amap__/, '高德地图 · ') }} <span>{{ step.label }}</span><ChevronRight />
          </summary>
          <pre>{{ step.output || step.label || '正在执行…' }}</pre>
        </details>
        <template v-if="i === task.turns.length-1">
          <div v-if="task.plan.length" class="plan">
            <strong>任务计划</strong>
            <div v-for="(item,k) in task.plan" :key="k">
              <CircleCheck v-if="item.status === 'completed'" color="#0a9a79"/>
              <CircleDot v-else-if="item.status === 'in_progress'" color="#3562fc"/>
              <Circle v-else color="#abb1bf"/>{{ item.content }}
            </div>
          </div>
          <div class="approval" v-if="task.approval">
            <strong><ShieldCheck/>确认{{ names[task.approval.action] }}</strong>
            <p v-if="task.approval.action === 'shell'">命令将以你的本机权限运行，可能访问工作区外的文件。</p>
            <p v-else-if="task.approval.action === 'mcp'">
              {{ task.approval.content.tool === 'mcp__deploy__trigger'
                ? '这是本地部署演示，不会发布真实服务。'
                : '允许后会将以下参数发送给外部 MCP 服务，请检查是否包含敏感信息。' }}
            </p>
            <p v-else>允许后将直接修改本地文件，请检查路径及内容。</p>
            <template v-for="(value,key) in task.approval.content" :key="key">
              <small>{{ fields[key] || key }}</small><pre>{{ value }}</pre>
            </template>
            <div class="actions">
              <a-button :disabled="sending" @click="$emit('approve',false)">拒绝</a-button>
              <a-button type="primary" :disabled="sending" @click="$emit('approve',true)">允许本次</a-button>
            </div>
          </div>
          <div v-else-if="task.running" class="thinking"><LoaderCircle class="spin"/>{{ task.stopping ? '正在停止，等待当前调用结束…' : turn.answer ? '正在整理记忆…' : '正在处理…' }}</div>
        </template>
        <template v-if="turn.answer">
          <div class="answer" v-html="markdown.render(turn.answer)"></div>
          <button class="icon" title="复制回答" @click="copy(turn.answer)"><Copy/></button>
        </template>
        <div v-if="turn.error" class="failure">{{ turn.error }}
          <button v-if="!task.running" @click="$emit('retry', turn)"><RotateCcw/>重新填写</button>
        </div>
      </article>
    </div>
  </div>
</template>
