# Design System — Site to Bill (MASTER)

Global source of truth for the site PWA and any custom Odoo UI. Page-specific overrides go in `design-system/site-to-bill/pages/<page>.md` and win over this file.

Sources: brand colours from the pitch deck; style, typography, touch, form and checklist rules from `ui-ux-pro-max` (style "Minimalism & Swiss", typography pairing "Dashboard Data", UX touch/form guidelines). The tool's auto-generated palette (education teal) and serif body font were rejected as off-domain. Contrast ratios below were computed (WCAG 2.x).

## Style
Minimal, Swiss, grid-based, high contrast. A **site tool, not an accounting package on a phone** (slide 17). Light mode first (outdoor sunlight); dark mode optional.
Dials: variance 3 (calm), motion 2 (subtle), density 7 for office screens and 4 for the site app.

## Colour tokens
> **Superseded (2026-12-17):** colours now follow the mockup theme in `Construction_PRD_v2/DESIGN.md` (burnt orange `#B34B00`, warm off-white `#F3F1EC`, charcoal `#1C2023`); live tokens are in `site-app/src/styles.css` `:root`. Touch, type and form rules below still apply. See `docs/adr/0003-mockup-theme.md`.

| Token | Hex | Use | Contrast |
|---|---|---|---|
| `--color-navy` | `#0B1F33` | Text, headers, dark surfaces | 16.7:1 on white |
| `--color-amber` | `#F59E0B` | Primary CTA **fill** (Submit), highlights | navy text on it 7.8:1 |
| `--color-amber-text` | `#B45309` | Amber when used as text on white | 5.0:1 |
| `--color-teal` | `#0E9F9A` | Decorative fills; chips with navy text only | white on it 3.3:1 ✗ |
| `--color-teal-strong` | `#0F766E` | Teal buttons/links with white text | 5.5:1 |
| `--color-danger` | `#B91C1C` | Errors, high-risk findings | 6.5:1 (deck red `#C94F4F` is 4.45, fails) |
| `--color-success` | `#15803D` | Synced, approved | 5.0:1 |
| `--color-bg` | `#F6F8FA` | App background | — |
| `--color-card` | `#FFFFFF` | Cards, inputs | — |
| `--color-muted-fg` | `#475569` | Secondary text | 7.1:1 on bg |
| `--color-border` | `#D7DEE6` | Borders | — |

Rules: never white text on `#0E9F9A`; never amber text on white (2.1:1). Status is never shown by colour alone; add an icon and a label.

## Typography
- Sans: **Fira Sans** (400/500/600/700). Quantities and money: **Fira Code**, or Fira Sans with `font-variant-numeric: tabular-nums`.
- Nepali: **Noto Sans Devanagari** as a fallback in the font stack.
- Base 16px, line-height 1.5; site app inputs ≥ 16px (prevents iOS zoom). 12px minimum, captions only.
- Self-host all fonts (offline).

## Spacing and shape
4px base: 4 / 8 / 12 / 16 / 24 / 32. Card radius 12px, button radius 999px (pill, as in the deck). One soft shadow level only.

## Touch and forms (site app)
- Targets ≥ 48×48px, gap ≥ 8px; primary action full-width at the bottom, inside the safe area.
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
