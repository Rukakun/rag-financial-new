import type { ExperimentHit } from '../../api/experiments'

export const channelLabel: Record<string, string> = {
  dense: 'Dense', sparse: 'Sparse', bm25: 'BM25', graph: 'Graph', hyde: 'HyDE',
  'dense.raw': 'Dense 原问题', 'dense.rewrite': 'Dense 改写', 'dense.hyde': 'Dense HyDE',
  'sparse.raw': 'Sparse 原问题', 'bm25.raw': 'BM25 原问题', 'graph.path': 'Graph 关系路径', 'web.search': 'MCP 网页',
}
for (const name of ['dense', 'sparse', 'bm25']) {
  const label = channelLabel[name]
  channelLabel[name + '.subject'] = label + ' 主体定位'
  channelLabel[name + '.terms'] = label + ' 双语术语'
  channelLabel[name + '.table.raw'] = label + ' 表格'
  for (let i = 1; i <= 6; i++) {
    channelLabel[name + '.part.' + i] = label + ' 子问题 ' + i
    channelLabel[name + '.table.part.' + i] = label + ' 表格 · 子问题 ' + i
  }
}
export const stageLabel: Record<string, string> = {
  understand: '理解问题', enhance: '扩展与 HyDE', retrieve: '召回', rank: '融合与重排',
}
export const statusLabel: Record<string, string> = { ok: '成功', empty: '零命中', skipped: '跳过', failed: '失败' }
export const hydeLabel = { auto: '自动', on: '开启', off: '关闭' }
const reasons: Record<string, string> = {
  DISABLED: '通道未开启或不适用', NO_DISTINCT_REWRITE: '无独立改写', GENERATION_FAILED: '假设文本生成失败',
  NO_ENTITIES: '无可用实体', NO_HITS: '检索成功，未召回结果',
}
export function recallReason(reason: string | null, status: string) {
  if (reason && reasons[reason]) return reasons[reason]
  if (status === 'failed') return '通道调用失败'
  return ''
}
export const stageTime = (ms: number) => `${ms.toFixed(1)} ms`
export const scoreText = (score: number | null) => score === null ? '—' : score.toPrecision(7)
export const hitName = (hit: ExperimentHit) => hit.locator?.filename || hit.title || '来源'
