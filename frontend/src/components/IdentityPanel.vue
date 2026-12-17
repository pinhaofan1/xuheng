<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import { apiClient } from '@/api/config'
import { formatApiError } from '@/utils/apiError'

interface Person { id: string; name: string; aliases: string[] }
interface Preview {
  revision: string
  impact: Record<string, number>
  conflicts: { field: string; source: unknown; target: unknown }[]
}
const props = defineProps<{ novel: string; disabled: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const message = useMessage()
const root = computed(() => '/evidence-reviews/' + encodeURIComponent(props.novel) + '/identities')
const people = ref<Person[]>([])
const source = ref('')
const target = ref('')
const name = ref('')
const aliases = ref('')
const busy = ref(false)
const preview = ref<Preview>()
const choices = ref<Record<string,string>>({})
const requestId = ref('')
interface HistoryItem { request_id: string; kind: string; source_id: string; target_id: string | null; undone_by: string | null }
const latest = ref<HistoryItem>()
async function undo() {
  if (!latest.value || !window.confirm('撤销这次人物变更并恢复关联记录？')) return
  busy.value = true
  try {
    await apiClient.post(root.value + '/' + encodeURIComponent(latest.value.request_id) + '/undo')
    emit('changed')
    await load()
    message.success('已撤销人物变更')
  } catch (error) { message.error(formatApiError(error, '请刷新并重新核对人物')) }
  finally { busy.value = false }
}
watch(source, id => {
  const person = people.value.find(p => p.id === id)
  target.value = ''
  name.value = person?.name || ''
  aliases.value = person?.aliases.join('、') || ''
})
watch([source, target, name, aliases], () => { preview.value = undefined })
async function load() {
  busy.value = true
  try {
    const data = await (apiClient.get(root.value) as Promise<{characters: Person[]; history: HistoryItem[]}>)
    latest.value = data.history.find(item => !item.undone_by && item.kind !== 'undo')
    people.value = data.characters
    source.value = ''
  } catch (error) { message.error(formatApiError(error, '读取人物库失败')) }
  finally { busy.value = false }
}
async function submit() {
  busy.value = true
  const params = { source_id: source.value, target_id: target.value || undefined,
    name: target.value ? undefined : name.value.trim() }
  try {
    if (!preview.value) {
      choices.value = {}
      requestId.value = crypto.randomUUID()
      preview.value = await (apiClient.get(root.value + '/preview', { params }) as Promise<Preview>)
      return
    }
    const data = { request_id: requestId.value, revision: preview.value.revision }
    if (target.value) {
      await apiClient.post(root.value + '/merge', { ...data, ...params, choices: choices.value })
    } else {
      await apiClient.post(root.value + '/rename', { ...data, name: params.name,
        aliases: aliases.value.split(/[、，,]/).map(s => s.trim()).filter(Boolean) }, { params: { source_id: source.value } })
    }
    message.success('人物库已更新，请重新审校相关章节')
    preview.value = undefined
    emit('changed')
    await load()
  } catch (error) {
    preview.value = undefined
    message.error(formatApiError(error, '操作失败，请重新预览'))
  } finally { busy.value = false }
}
</script>

<template>
  <details class="identity" @toggle="($event.target as HTMLDetailsElement).open && load()">
    <summary>人物改名与合并</summary>
    <p v-if="disabled">请先保存设定，等待当前操作结束。</p>
    <p v-else-if="!busy && !people.length">请先在工作台添加人物。</p>
    <fieldset v-else :disabled="disabled || busy">
      <n-button v-if="latest" :disabled="busy || disabled" @click="undo">撤销上次{{ latest.kind === 'merge' ? '合并' : '修改' }} · {{ latest.source_id }}</n-button>
      <label for="identity-person">选择人物</label>
      <select id="identity-person" v-model="source">
        <option value="">请选择</option>
        <option v-for="p in people" :key="p.id" :value="p.id">{{ p.name }} · {{ p.id }}</option>
      </select>
      <template v-if="source">
        <label for="identity-target">操作与保留人物</label>
        <select id="identity-target" v-model="target">
          <option value="">改名或修改别名</option>
          <option v-for="p in people.filter(item => item.id !== source)" :key="p.id" :value="p.id">合并到 {{ p.name }} · {{ p.id }}</option>
        </select>
        <template v-if="!target">
          <label for="identity-name">姓名</label><input id="identity-name" v-model="name" maxlength="40" />
          <label for="identity-alias">别名（用顿号分隔，可填旧名）</label><input id="identity-alias" v-model="aliases" />
        </template>
        <template v-if="preview">
          <p>涉及 {{ Object.values(preview.impact).reduce((a,b) => a+b, 0) }} 条关联记录。正文和历史报告保持原样。{{ target ? '合并将移除来源人物，请核对后确认。' : '' }}</p>
          <div v-for="(item, i) in preview.conflicts" :key="item.field">
            <label :for="'resolve-' + i">{{ item.field }}<br />来源 · {{ item.source }}<br />目标 · {{ item.target }}</label>
            <select :id="'resolve-' + i" v-model="choices[item.field]">
              <option value="source">保留来源</option><option value="target">保留目标</option>
            </select>
          </div>
        </template>
        <n-button secondary :loading="busy" :disabled="disabled || (!target && !name.trim()) || !!preview?.conflicts.some(c => !choices[c.field])" @click="submit">
          {{ preview ? (target ? '确认合并' : '确认修改') : '预览影响' }}
        </n-button>
      </template>
    </fieldset>
  </details>
</template>

<style scoped>
.identity { margin: 14px 0; font-size: 14px; overflow-wrap: anywhere; }
summary { cursor: pointer; color: var(--color-brand); }
fieldset { display: grid; gap: 8px; min-width: 0; border: 0; padding: 12px 0; }
select, input { width: 100%; min-width: 0; padding: 8px; color: inherit; background: var(--app-surface, Canvas); border: 1px solid var(--app-border-strong); border-radius: 5px; }
</style>
