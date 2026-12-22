import { afterEach, expect, test, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { readRule, saveRule, type Grant } from '../src/api/libraryAccess'
import { changedGrants, documentDraft, documentRule } from '../src/components/permissionDraft'

afterEach(() => vi.unstubAllGlobals())

test('个人与组同 ID 时仍是独立来源，调整权限与撤销分别列出', () => {
  const person: Grant = { subject_type: 'user', subject_id: 'same', level: 'read' }
  const group: Grant = { subject_type: 'group', subject_id: 'same', level: 'read' }
  const promotion: Grant = { ...group, level: 'manage' }
  expect(changedGrants([person, group], [promotion])).toEqual({ added: [], removed: [person], updated: [promotion] })
  expect(changedGrants([person, group], [group, person])).toEqual({ added: [], removed: [], updated: [] })
})

test('文档允许名单只发送主体，继承时清空名单，读写均限定所属库', async () => {
  setActivePinia(createPinia())
  const rule = { mode: 'restricted' as const, subjects: [{ subject_type: 'group' as const, subject_id: 'research' }] }
  const fetcher = vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json(rule)).mockResolvedValueOnce(Response.json(rule))
  vi.stubGlobal('fetch', fetcher)
  const signal = new AbortController().signal
  const draft = documentDraft(await readRule('bank & fund', 'summary/2026', signal))
  expect(documentRule({ ...draft, mode: 'inherit' })).toEqual({ mode: 'inherit', subjects: [] })
  await saveRule('bank & fund', 'summary/2026', documentRule(draft), signal)
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(Array(2).fill(
    '/api/v1/documents/summary%2F2026/permissions?kb_id=bank+%26+fund',
  ))
  expect(JSON.parse(String(fetcher.mock.calls[1]?.[1]?.body))).toEqual(rule)
})
