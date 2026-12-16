// Bikram Sambat <-> AD for the phone app. Same verified table as Odoo
// (addons/cm_base/static/bs_calendar.json), so office and site always show the same BS date.
import calendar from '../../addons/cm_base/static/bs_calendar.json'

export const MONTHS = ['Baishakh', 'Jestha', 'Asar', 'Shrawan', 'Bhadra', 'Asoj',
  'Kartik', 'Mangsir', 'Poush', 'Magh', 'Falgun', 'Chaitra']
export type Bs = { year: number; month: number; day: number }

const DAY_MS = 86_400_000
const START = Date.parse(`${calendar.first_day_ad}T00:00:00Z`)
const yearStarts: number[] = [] // day offset of 1 Baishakh of each year
let total = 0
for (const months of calendar.months) {
  yearStarts.push(total)
  total += months.reduce((a, b) => a + b, 0)
}

export const FIRST_YEAR = calendar.first_year
export const LAST_YEAR = calendar.first_year + calendar.months.length - 1
export const monthLength = (year: number, month: number) => calendar.months[year - FIRST_YEAR]?.[month - 1] ?? 0

/** 'YYYY-MM-DD' (AD) -> BS, or null outside the verified range (never guessed). */
export function toBs(iso: string): Bs | null {
  const days = Math.round((Date.parse(`${iso}T00:00:00Z`) - START) / DAY_MS)
  if (!(days >= 0 && days < total)) return null
  let i = yearStarts.length - 1
  while (yearStarts[i] > days) i--
  let rest = days - yearStarts[i]
  const months = calendar.months[i]
  for (let m = 0; m < 12; m++) {
    if (rest < months[m]) return { year: FIRST_YEAR + i, month: m + 1, day: rest + 1 }
    rest -= months[m]
  }
  return null
}

/** BS -> 'YYYY-MM-DD' (AD), or null for an impossible or unsupported date. */
export function toAd(year: number, month: number, day: number): string | null {
  const i = year - FIRST_YEAR
  if (!(i >= 0 && i < calendar.months.length && month >= 1 && month <= 12 && day >= 1 && day <= monthLength(year, month))) {
    return null
  }
  const days = yearStarts[i] + calendar.months[i].slice(0, month - 1).reduce((a, b) => a + b, 0) + day - 1
  return new Date(START + days * DAY_MS).toISOString().slice(0, 10)
}

export function formatBs(iso: string): string {
  const bs = toBs(iso)
  return bs ? `${bs.day} ${MONTHS[bs.month - 1]} ${bs.year}` : 'n/a'
}
