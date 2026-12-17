<template>
  <div class="crg-root">
    <div class="crg-toolbar">
      <n-text depth="3" class="crg-hint">
        人物关系图：优先来自「叙事与知识」人物三元组；若无则自动用 Bible 人物关系补齐。内部占位名（如 char 005）会被过滤。
      </n-text>
      <n-space :size="8">
        <label for="cast-filter">筛选人物</label>
        <input id="cast-filter" v-model="filterText" placeholder="输入姓名" @input="visibleIds = null" />
        <label for="cast-focus">定位人物</label>
        <select id="cast-focus" v-model="focusedPerson" @change="locatePerson">
          <option :value="null">全部人物</option>
          <option v-for="node in graphData.nodes" :key="node.id" :value="node.id">{{ node.name }}</option>
        </select>
        <n-button size="small" secondary :disabled="!focusedPerson" @click="expandOneLayer">展开一层</n-button>
        <n-button size="small" quaternary :loading="loading" @click="reload">刷新</n-button>
        <n-button size="small" secondary @click="goToKnowledge">编辑三元组</n-button>
        <n-button size="small" @click="showLabels = !showLabels">{{ showLabels ? '隐藏标签' : '显示标签' }}</n-button>
        <n-button v-if="limit < graphData.nodes.length && !visibleIds && !filterText" size="small" @click="limit += 100">再显示 100 人</n-button>
        <span role="status">共 {{ graphData.nodes.length }} 人 · 当前 {{ visibleGraph.nodes.length }} 个节点 · {{ visibleGraph.links.length }} 条关系</span>
      </n-space>
    </div>
    <div class="crg-chart">
      <div v-if="emptyHint" class="crg-empty">
        <n-empty description="尚无可用人物关系（知识库人物三元组为空且 Bible 未配置关系）" size="small" />
      </div>
      <n-empty v-else-if="filterText && !visibleGraph.nodes.length" description="没有匹配的人物" />
      <GraphChart v-else :show-labels="showLabels" :nodes="visibleGraph.nodes" :links="visibleGraph.links" height="100%" @node-click="handleNodeClick" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref, shallowRef, computed, watch, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { knowledgeApi } from '../../api/knowledge'
import { bibleApi } from '../../api/bible'

import { convertGraph, type VisNode, type VisEdge, type EChartsGraphData, type EChartsNode } from '../../utils/visToEcharts'
import {
  tripleStringAttrs,
  characterImportanceZh,
} from '../../utils/knowledgeFactDisplay'
import { mergeKnowledgeFactsWithBibleCharacters } from '../../utils/characterGraphMerge'

const GraphChart = defineAsyncComponent(() => import('../charts/GraphChart.vue'))
const props = defineProps<{ slug: string }>()
const router = useRouter()

interface Fact {
  id: string
  subject: string
  predicate: string
  object: string
  chapter_id?: number | null
  note?: string
  entity_type?: 'character' | 'location'
  importance?: 'primary' | 'secondary' | 'minor'
  description?: string
  attributes?: Record<string, unknown>
}

const loading = ref(false)
const facts = shallowRef<Fact[]>([])
const graphData = shallowRef<EChartsGraphData>({ nodes: [], links: [] })
const limit = ref(100)
const showLabels = ref(true)
const filterText = ref('')
const focusedPerson = ref<string | null>(null)
const visibleIds = ref<Set<string> | null>(null)
const visibleGraph = computed(() => {
  let nodes = graphData.value.nodes
  if (filterText.value.trim()) {
    const query = filterText.value.trim().toLocaleLowerCase()
    nodes = nodes.filter(node => node.name.toLocaleLowerCase().includes(query))
  }
  if (visibleIds.value) nodes = nodes.filter(node => visibleIds.value!.has(node.id))
  else if (!filterText.value.trim()) nodes = nodes.slice(0, limit.value)
  const ids = new Set(nodes.map(node => node.id))
  return { nodes, links: graphData.value.links.filter(link => ids.has(link.source) && ids.has(link.target)) }
})

function neighborsOf(ids: Set<string>) {
  const neighbors = new Set(ids)
  for (const link of graphData.value.links) {
    if (ids.has(link.source)) neighbors.add(link.target)
    if (ids.has(link.target)) neighbors.add(link.source)
  }
  return neighbors
}

function locatePerson() {
  filterText.value = ''
  visibleIds.value = focusedPerson.value ? new Set([focusedPerson.value]) : null
}

function expandOneLayer() {
  if (!focusedPerson.value) return
  filterText.value = ''
  visibleIds.value = neighborsOf(visibleIds.value ?? new Set([focusedPerson.value]))
}

const emptyHint = computed(() => facts.value.length === 0 && !loading.value)

// 根据重要程度返回颜色
const getColorByImportance = (importance?: string) => {
  switch (importance) {
    case 'primary':
      return { background: '#fecaca', border: '#ef4444' } // 红色 - 主角
    case 'secondary':
      return { background: '#fed7aa', border: '#f97316' } // 橙色 - 重要配角
    case 'minor':
      return { background: '#bfdbfe', border: '#3b82f6' } // 蓝色 - 次要人物
    default:
      return { background: '#e0e7ff', border: '#6366f1' } // 默认紫色
  }
}

const buildVisData = () => {
  const labelToId = new Map<string, string>()
  const labelToImportance = new Map<string, string>()
  let nextN = 0

  const entityId = (raw: string, importance?: string) => {
    const label = (raw || '').trim() || '（空）'
    if (!labelToId.has(label)) {
      labelToId.set(label, `ent_${nextN++}`)
      if (importance) {
        labelToImportance.set(label, importance)
      }
    }
    return labelToId.get(label)!
  }

  const nodeSeen = new Set<string>()
  const nodes: VisNode[] = []
  const edges: VisEdge[] = []

  for (const f of facts.value) {
    // 只处理人物类型的三元组
    if (f.entity_type !== 'character') continue

    const a = tripleStringAttrs(f)
    const objImp = a.object_importance as 'primary' | 'secondary' | 'minor' | undefined

    const sid = entityId(f.subject, f.importance)
    const oid = entityId(f.object, objImp)

    if (!nodeSeen.has(sid)) {
      nodeSeen.add(sid)
      const lab = (f.subject || '').trim() || '（空）'
      const importance = labelToImportance.get(lab) || f.importance
      const izh = characterImportanceZh(importance)
      nodes.push({
        id: sid,
        label: lab.length > 42 ? `${lab.slice(0, 40)}…` : lab,
        title: [lab, izh && `重要程度：${izh}`, f.description].filter(Boolean).join('\n'),
        color: getColorByImportance(importance),
        font: { size: 14 },
        shape: 'box',
        borderWidth: 2,
      })
    }

    if (!nodeSeen.has(oid)) {
      nodeSeen.add(oid)
      const lab = (f.object || '').trim() || '（空）'
      const oimp = labelToImportance.get(lab) || objImp
      const ozh = characterImportanceZh(oimp)
      nodes.push({
        id: oid,
        label: lab.length > 42 ? `${lab.slice(0, 40)}…` : lab,
        title: [lab, ozh && `重要程度：${ozh}`].filter(Boolean).join('\n'),
        color: getColorByImportance(oimp),
        font: { size: 13 },
        shape: 'box',
        borderWidth: 2,
      })
    }

    const pred = (f.predicate || '').trim() || '—'
    const ch = f.chapter_id != null && f.chapter_id >= 1 ? `第${f.chapter_id}章` : ''
    const tip = [pred, f.note, f.description, ch].filter(Boolean).join('\n')
    edges.push({
      id: f.id,
      from: sid,
      to: oid,
      label: pred.length > 28 ? `${pred.slice(0, 26)}…` : pred,
      title: tip,
      arrows: 'to',
      font: { size: 11, align: 'middle' },
    })
  }

  return convertGraph(nodes, edges)
}

const redraw = async () => {
  await nextTick()
  graphData.value = buildVisData()
}

const reload = async () => {
  loading.value = true
  try {
    const slug = props.slug
    const [res, bible] = await Promise.all([
      knowledgeApi.getKnowledge(slug),
      bibleApi.getBible(slug).catch(() => null),
    ])
    if (slug !== props.slug) return
    facts.value = mergeKnowledgeFactsWithBibleCharacters((res.facts || []) as Fact[], bible?.characters || []) as Fact[]
    limit.value = 100
    await redraw()
    visibleIds.value = null
    focusedPerson.value = null
    filterText.value = ''
  } catch (error) {
    console.error('Failed to load character graph:', error)
    window.$message?.error('加载人物关系图失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

const handleNodeClick = (node: EChartsNode) => {
  focusedPerson.value = node.id
  locatePerson()
  expandOneLayer()
}

const goToKnowledge = () => {
  router.push(`/book/${props.slug}/knowledge`)
}

watch(
  () => props.slug,
  () => {
    void reload()
  }
)

onMounted(async () => {
  await nextTick()
  await reload()
})
</script>

<style scoped>
.crg-root {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  position: relative;
  background: var(--app-surface-subtle);
  border-radius: 10px;
  border: 1px solid var(--app-border-strong);
  overflow: hidden;
}

.crg-toolbar {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--app-border);
  background: var(--app-surface);
}

.crg-hint {
  font-size: 11px;
  line-height: 1.45;
  max-width: min(100%, 480px);
}

.crg-toolbar input, .crg-toolbar select {
  width: 135px;
  padding: 5px;
  color: inherit;
  background: var(--app-surface);
  border: 1px solid var(--app-border-strong);
  border-radius: 5px;
}
.crg-toolbar { flex-wrap: wrap; font-size: 13px; line-height: 28px; }
.crg-chart {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  position: relative;
}

.crg-empty {
  position: absolute;
  left: 0;
  right: 0;
  top: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  pointer-events: none;
  z-index: 1;
}
</style>
