import { describe, expect, it } from 'vitest'
import { formatBs, toAd, toBs } from './bs'

// Same anchors as Odoo's test (addons/cm_base/tests/test_bikram_sambat.py).
const KNOWN: [string, [number, number, number]][] = [
  ['1943-04-14', [2000, 1, 1]],
  ['2023-04-14', [2080, 1, 1]],
  ['2024-04-13', [2081, 1, 1]],
  ['2025-04-14', [2082, 1, 1]],
  ['2026-04-14', [2083, 1, 1]],
  ['2026-11-17', [2083, 8, 1]],
]

describe('Bikram Sambat', () => {
  it('matches the known dates both ways', () => {
    for (const [ad, [year, month, day]] of KNOWN) {
      expect(toBs(ad)).toEqual({ year, month, day })
      expect(toAd(year, month, day)).toBe(ad)
    }
  })

  it('round-trips every day of the supported range', () => {
    let count = 0
    for (let t = Date.parse('1943-04-14T00:00:00Z'); t <= Date.parse('2030-04-13T00:00:00Z'); t += 86_400_000) {
      const iso = new Date(t).toISOString().slice(0, 10)
      const bs = toBs(iso)!
      expect(toAd(bs.year, bs.month, bs.day)).toBe(iso)
      count++
    }
    expect(count).toBeGreaterThan(31_000)
  })

  it('never guesses outside the range', () => {
    expect(toBs('1943-04-13')).toBeNull()
    expect(toBs('2030-04-14')).toBeNull()
    expect(formatBs('2030-04-14')).toBe('n/a')
    expect(toAd(2081, 13, 1)).toBeNull()
    expect(toAd(2081, 1, 33)).toBeNull()
    expect(toAd(2087, 1, 1)).toBeNull()
  })

  it('formats like the office', () => {
    expect(formatBs('2026-11-17')).toBe('1 Mangsir 2083')
  })
})
