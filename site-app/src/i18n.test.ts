import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { nepali } from './i18n'

const files = ['src', 'src/engineer', 'src/manager'].flatMap((d) => readdirSync(d).filter((f) => f.endsWith('.tsx')).map((f) => join(d, f)))

describe('Nepali labels (X-07)', () => {
  it.each(files)('%s: every label has a Nepali text', (file) => {
    const source = readFileSync(file, 'utf8')
    const labels = [...source.matchAll(/\b(?:t|tr)\((?:'([^']+)'|"([^"]+)")\)/g), ...source.matchAll(/<(?:Select|Num|Text|Stepper|QtyStepper|Top|ScreenHeader)\b[^>]*?\b(?:label|title)="([^"]+)"/g)].map((m) => m[1] ?? m[2])
    expect(labels.filter((l) => !nepali(l))).toEqual([])
  })
})
