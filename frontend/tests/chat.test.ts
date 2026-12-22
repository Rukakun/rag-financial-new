import { afterEach, describe, expect, it, vi } from 'vitest'
import { listTurns, type Turn } from '../src/api/conversations'
import { renderAnswer } from '../src/components/chat/answerMarkdown'
import { confirmTurn } from '../src/components/chat/useChatStream'
import { sourceUrl } from '../src/components/knowledge/sourceUrl'

vi.mock('../src/api/conversations', () => ({ listTurns: vi.fn() }))
const fetchTurns = vi.mocked(listTurns)
const saved: Turn = {
  id: 'turn-1', question: '上一年呢？', answer: '', status: 'STOPPED',
  kind: null, kb_ids: ['bank'], citations: [], trace_id: 'trace-1',
}

afterEach(() => { vi.resetAllMocks(); vi.useRealTimers() })

describe('问答的正文与停止', () => {
  it('渲染表格，只让已登记的引用可交互，禁止正文 HTML 和任意链接', () => {
    const result = renderAnswer('项目 | 金额\n--- | ---\n净利润 | **10 元** [1] [2]\n\n<img src=x onerror=alert(1)> [地址](javascript:alert(1))', [1])
    expect(result).toContain('<table>')
    expect(result).toContain('<strong>10 元</strong>')
    expect(result).toContain('data-citation="1"')
    expect(result).not.toContain('data-citation="2"')
    expect(result).not.toContain('<img')
    expect(result).not.toContain('<a ')
    expect(sourceUrl('javascript:alert(1)')).toBeUndefined()
    expect(sourceUrl('https://example.com/notice')?.hostname).toBe('example.com')
  })

  it('只接受同一轮次在历史中保存的终态', async () => {
    vi.useFakeTimers()
    fetchTurns.mockResolvedValueOnce({ total: 2, items: [
      { ...saved, id: 'old-turn' }, { ...saved, status: 'STREAMING' },
    ] }).mockResolvedValueOnce({ items: [saved], total: 1 })
    const result = confirmTurn('mine', saved.id, new AbortController().signal)
    await vi.runAllTimersAsync()
    await expect(result).resolves.toEqual(saved)
    expect(fetchTurns).toHaveBeenCalledTimes(2)
  })
})
