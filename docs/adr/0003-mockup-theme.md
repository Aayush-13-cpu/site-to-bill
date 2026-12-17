# ADR 0003 — Mockup theme replaces MASTER.md navy
Date: 2026-12-17 · Status: accepted (owner decision) · Owner: Developer A

## Decision
Theme tokens come from `Construction_PRD_v2/DESIGN.md` sampled against `references/Site app mockups.pdf`:
| Token | Hex | Use |
|---|---|---|
| `--bg` | #F3F1EC | page |
| `--card` | #FFFFFF | cards, inputs |
| `--accent` | #B34B00 | primary action (Receive, Daily report, Confirm) |
| `--ink` | #1C2023 | text, secondary tile (Issue, Request), selected chip |
| `--muted` | #666A6D | labels, secondary text |
| `--border` | #DAD8D1 | card/input borders |
| `--green-pale`/`--green-text` | #E2F2E8 / #1E6B3A | Synced, Ready, Within plan |
| `--amber-pale`/`--amber-text` | #FFF0C9 / #7A5600 | Low, Idle, Offline · will sync |
| `--blue-pale`/`--blue-text` | #E4ECF8 / #1F4E8C | Due today, Needs PO |
| `--red-pale`/`--red-text` | #FBE5E3 / #B3261E | Check, errors |
| `--peach`/`--peach-text` | #FBEBD9 / #6B2E00 | suggestions, routing explanation |
| `--radius` | 16px | cards/buttons (14–20); chips are pills |
Live in `site-app/src/styles.css :root`; office brand `$o-community-color: #B34B00` (`cm_base`). Fonts: Fira Sans +
Noto Sans Devanagari (original font unknown). MASTER.md touch/form rules (48 px targets) still apply.
Text-on-pale pairs are darker variants chosen for WCAG AA; verify with screenshots when the six screens land (P1/P2).
