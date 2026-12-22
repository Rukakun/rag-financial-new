const statuses: Record<string, string> = {
  PENDING: '排队中', PROCESSING: '处理中', READY: '可检索', COMPLETED: '已完成',
  FAILED: '处理失败', CANCELLED: '已取消', DELETING: '待清理',
}
const stages: Record<string, string> = {
  queued: '排队', parse: '解析', figures: '图表加工', chunk: '切片',
  embed: '向量编码', index: '写入索引', graph: '图谱抽取', verify: '发布核验', finished: '结束',
}
const parsers: Record<string, string> = { auto: '自动', pymupdf: 'PyMuPDF', mineru: 'MinerU 离线', mineru_api: 'MinerU API' }
const warnings: Record<string, string> = {
  FIGURE_SOURCE_UNAVAILABLE: '部分图表原图不可用',
  FIGURE_DESCRIPTION_FAILED: '部分图表说明生成失败',
  GRAPH_SCOPE_EMPTY: '图谱抽取范围内没有匹配的切片',
  GRAPH_UNAVAILABLE: '图谱服务不可用',
  GRAPH_FAILED: '图谱加工失败',
}

export const documentStatus = (status: string) => statuses[status] ?? status
export const stageName = (stage: string) => stages[stage] ?? stage
export const parserName = (parser: string) => parsers[parser] ?? parser
export const inProgress = (status: string) => status === 'PENDING' || status === 'PROCESSING'
export const warningText = (code: string) => warnings[code] ? `${warnings[code]}（${code}）` : code
