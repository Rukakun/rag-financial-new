import { createPinia, setActivePinia } from 'pinia'
import { expect, test } from 'vitest'
import { defaultOptions, experimentInput } from '../src/components/experiments/experimentOptions'
import { useSession } from '../src/stores/session'

test('实验固定选库和参数，MCP 联网与通道同步', () => {
  const options = defaultOptions('  流动性风险是什么？ ')
  options.web = true
  options.graphHops = 2
  options.rrfK = 37
  const libraries = ['bank']
  const request = experimentInput(options, libraries)
  expect(request).toMatchObject({ question: '流动性风险是什么？', kb_ids: ['bank'], web: true,
    channels: ['dense', 'sparse', 'bm25', 'graph', 'web'], graph_hops: 2, rrf_k: 37 })
  options.topK.dense = 40
  libraries.push('other')
  expect(request.top_k.dense).toBe(15)
  expect(request.kb_ids).toEqual(['bank'])
})

test('校验通道、数值上限与依赖 Dense 的 HyDE 开关', () => {
  const options = defaultOptions('风险')
  options.channels = ['sparse']
  options.hyde = 'on'
  expect(experimentInput(options, ['bank']).hyde).toBe('off')
  options.channels = []
  expect(() => experimentInput(options, ['bank'])).toThrow('至少一个检索通道')
  options.web = true
  options.topK.hyde = 101
  expect(() => experimentInput(options, ['bank'])).toThrow('TopK')
})

test('问题在目的页只读取一次，切换身份清除待交接问题', () => {
  setActivePinia(createPinia())
  const session = useSession()
  session.carryQuestion('/experiments', '  风险是什么？ ')
  expect(session.takeQuestion('/chat')).toBe('')
  expect(session.takeQuestion('/experiments')).toBe('风险是什么？')
  expect(session.takeQuestion('/experiments')).toBe('')
  session.carryQuestion('/chat', '示例')
  session.reset()
  expect(session.takeQuestion('/chat')).toBe('')
})
