import type { DocumentRule, Grant, Subject } from '../api/libraryAccess'

export interface PermissionDraft {
  mode: DocumentRule['mode']
  rows: Grant[]
}

/** 同一个主体在同一份规则中只能出现一次。 */
export const subjectKey = (subject: Subject) => `${subject.subject_type}:${subject.subject_id}`

export function documentDraft(rule: DocumentRule): PermissionDraft {
  return { mode: rule.mode, rows: rule.subjects.map(subject => ({ ...subject, level: 'read' })) }
}

export function documentRule(draft: PermissionDraft): DocumentRule {
  return { mode: draft.mode, subjects: draft.mode === 'inherit' ? [] : draft.rows.map(row => ({
    subject_type: row.subject_type, subject_id: row.subject_id,
  })) }
}

export function changedGrants(before: Grant[], after: Grant[]) {
  const original = new Map(before.map(row => [subjectKey(row), row]))
  const next = new Map(after.map(row => [subjectKey(row), row]))
  return {
    added: after.filter(row => !original.has(subjectKey(row))),
    removed: before.filter(row => !next.has(subjectKey(row))),
    updated: after.filter(row => {
      const old = original.get(subjectKey(row))
      return old && old.level !== row.level
    }),
  }
}
