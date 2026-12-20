# Design System — Site to Bill (MASTER)

Global source of truth for the site PWA and any custom Odoo UI. Page-specific overrides go in `design-system/site-to-bill/pages/<page>.md` and win over this file.

Sources: colours and layout from the PRD v2 mockups (`Construction_PRD_v2/DESIGN.md`); style, typography, touch, form and checklist rules from `ui-ux-pro-max` (style "Minimalism & Swiss", typography pairing "Dashboard Data", UX touch/form guidelines). The tool's auto-generated palette (education teal) and serif body font were rejected as off-domain. Contrast ratios below were computed (WCAG 2.x).

## Style
Minimal, Swiss, grid-based, high contrast. A **site tool, not an accounting package on a phone** (slide 17). Light mode first (outdoor sunlight); dark mode optional.
Dials: variance 3 (calm), motion 2 (subtle), density 7 for office screens and 4 for the site app.

## Colour tokens
Source: `Construction_PRD_v2/DESIGN.md`, sampled from `Construction_PRD_v2/references/Site app mockups.pdf` (ADR 0003).
Live values: `site-app/src/styles.css :root`; office brand `$o-community-color` in `cm_base`.

| Token | Hex | Use |
|---|---|---|
| `--bg` | `#F3F1EC` | App background (warm off-white) |
| `--card` | `#FFFFFF` | Cards, inputs, tiles |
| `--accent` | `#B34B00` | Primary action fill (Receive material, Daily report, Confirm) with white text; active nav item |
| `--ink` | `#1C2023` | Text; secondary big tile (Issue material, Request material); selected chip fill |
| `--muted` | `#666A6D` | Labels, secondary text |
| `--border` | `#DAD8D1` | Card and input borders, dashed photo/add actions |
| `--green-pale` / `--green-text` | `#E2F2E8` / `#1E6B3A` | Synced, Ready, From crusher, Within plan |
| `--amber-pale` / `--amber-text` | `#FFF0C9` / `#7A5600` | Low, Idle, Offline · will sync |
| `--blue-pale` / `--blue-text` | `#E4ECF8` / `#1F4E8C` | Due today, Needs PO |
| `--red-pale` / `--red-text` | `#FBE5E3` / `#B3261E` | Check, errors, exceeded |
| `--peach` / `--peach-text` | `#FBEBD9` / `#6B2E00` | Suggestions, routing explanation |

Rules: status is never shown by colour alone (pill text is always present). No gradients or illustrations.

## Typography
- Sans: **Inter** (400 to 700), **Mukta** for Devanagari, **JetBrains Mono** for money and codes; self-hosted in `addons/cm_theme/static/fonts`, used by the office and phone apps.
- Nepali: **Noto Sans Devanagari** as a fallback in the font stack.
- Base 16px, line-height 1.5; site app inputs ≥ 16px (prevents iOS zoom). 12px minimum, captions only.
- Self-host all fonts (offline).

## Spacing and shape
4px base: 4 / 8 / 12 / 16 / 24 / 32. Cards, tiles and full-width buttons radius 16px (14–20, mockups); chips and status pills fully rounded. No shadows (mockups use 1px borders).

## Touch and forms (site app)
- Targets ≥ 48×48px, gap ≥ 8px; primary action full-width at the bottom, inside the safe area.
- Role home: header (role · date, site name, sync pill), two large tiles (orange primary, charcoal secondary) with English + Nepali label, small tiles, today totals, "Needs attention" list, bottom nav (4 items, active = orange).
- Quantity entry: − / value + unit / + stepper; condition and priority as chips; photo as dashed action.
- Visible labels above inputs; inline errors next to the field; helper text for units ("m³").
- Steppers for counts, pickers for BOQ item/location, camera button for photos.
- Every submit shows loading → result. Sync badge always visible.

## Icons
One SVG set (Lucide), 2px stroke; `aria-label` when there is no visible text, `aria-hidden` when decorative. No emoji.

## Motion
150–250ms ease-out for state changes; nothing that delays data entry; respect `prefers-reduced-motion`.

## Pre-delivery checklist
- [ ] Text contrast ≥ 4.5:1 (table above)
- [ ] Visible focus states; full keyboard path on office screens
- [ ] 360, 768, 1024, 1440px layouts; no horizontal scroll
- [ ] Works offline; fonts and icons load offline
- [ ] `prefers-reduced-motion` respected
- [ ] English + Nepali strings fit without truncation
- [ ] ui-ux-pro-max `references/pro-rules.md` checklist passed
