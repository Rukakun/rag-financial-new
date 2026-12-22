import { topKChannels, type ExperimentInput, type LocalChannel, type TopKChannel } from '../../api/experiments'

export interface ExperimentOptions {
  question: string
  mode: ExperimentInput['mode']
  channels: LocalChannel[]
  web: boolean
  hyde: ExperimentInput['hyde']
  rerank: boolean
  graphHops: ExperimentInput['graph_hops']
  topK: Record<TopKChannel, number | ''>
  rrfK: number | ''
}

export function defaultOptions(question = ''): ExperimentOptions {
  return { question, mode: 'smart', channels: ['dense', 'sparse', 'bm25', 'graph'], web: false,
    hyde: 'auto', rerank: true, graphHops: null, topK: { dense: 15, sparse: 15, bm25: 15, graph: 10, hyde: 10 },
    rrfK: 60 }
}

const valid = (value: number | '', max: number) => typeof value === 'number' && Number.isInteger(value) && value >= 1 && value <= max

/** 固定本次参数，保证对照实验只切换 HyDE。 */
export function experimentInput(options: ExperimentOptions, kbIds: string[]): ExperimentInput {
  const question = options.question.trim()
  if (!kbIds.length || kbIds.length > 20) throw new Error('请选择 1 至 20 个可管理的知识库。')
  if (!question || Array.from(question).length > 3000) throw new Error('请输入 1 至 3000 字的问题。')
  if (!options.channels.length && !options.web) throw new Error('请启用至少一个检索通道。')
  if (!valid(options.rrfK, 1000) || topKChannels.some(key => !valid(options.topK[key], 100))) {
    throw new Error('TopK 请输入 1 至 100 的整数，RRF k 请输入 1 至 1000 的整数。')
  }
  const channels: ExperimentInput['channels'] = [...options.channels]
  if (options.web) channels.push('web')
  return {
    kb_ids: [...kbIds], question, mode: options.mode, channels, web: options.web, rerank: options.rerank,
    hyde: options.channels.includes('dense') ? options.hyde : 'off', graph_hops: options.graphHops,
    top_k: { ...options.topK } as ExperimentInput['top_k'], rrf_k: Number(options.rrfK),
  }
}
