import { describe, expect, it } from 'vitest'
import { nepali } from './i18n'

const files = import.meta.glob<string>('./**/*.tsx', { query: '?raw', import: 'default', eager: true })

describe('Nepali labels (X-07)', () => {
  it.each(Object.entries(files))('%s: every label has a Nepali text', (_file, source) => {
    const labels = [...source.matchAll(/\b(?:t|tr)\((?:'([^']+)'|"([^"]+)")\)/g), ...source.matchAll(/<(?:Select|Num|Text|Stepper|QtyStepper|Top|ScreenHeader)\b[^>]*?\b(?:label|title)="([^"]+)"/g)].map((m) => m[1] ?? m[2])
    expect(labels.filter((l) => !nepali(l))).toEqual([])
  })
})
