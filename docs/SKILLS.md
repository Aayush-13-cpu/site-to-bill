# Skill Playbook: which skill, when

Installed skills: **ECC** (`ecc:*`), **ui-ux-pro-max**, **ponytail**, built-ins, and 3 project skills in `.claude/skills/`.
There is **no Odoo skill in ECC**; the project skill `odoo-addon` fills that gap. Do not use the `django-*` skills here; Odoo is not Django.

## Top 12 (use constantly)

| # | Skill / agent | Why it matters here |
|---|---|---|
| 1 | `odoo-addon` (project) | Odoo model/view/security/test conventions for every `cm_` addon |
| 2 | `nepal-construction` (project) | Domain rules: DPR, BOQ, MB, RA/IPC, retention, VAT/TDS, BS dates |
| 3 | `site-pwa-offline` (project) | Offline queue, sync contract, site UX rules |
| 4 | `ui-ux-pro-max` | Design system, touch/form/a11y rules, pre-delivery checklist |
| 5 | `/ecc:orch-add-feature` | Gated pipeline per feature: research → plan → TDD → review → commit |
| 6 | `ecc:search-first` | Check Odoo core and OCA before writing a model |
| 7 | `ecc:tdd-workflow` + `ecc:tdd-guide` agent | Every "System check" becomes a test first |
| 8 | `ecc:python-reviewer` agent / `/ecc:python-review` | Review all Odoo Python |
| 9 | `ecc:react-reviewer` + `ecc:typescript-reviewer` agents | Review the PWA |
| 10 | `ecc:security-reviewer` agent | Sync API, record rules, file upload |
| 11 | `ecc:e2e-testing` + `ecc:e2e-runner` agent | Offline-to-online DPR journey |
| 12 | `ecc:verification-loop` | Build, lint, tests, security grep before every PR |

## By phase

### Phase 0: Planning and foundations
| Task | Skill |
|---|---|
| PRD from `docs/PLAN.md` | `/ecc:plan-prd` → `/ecc:plan` (or `/ecc:prp-prd` → `/ecc:prp-plan`) |
| Visual plan approval | `/ecc:plan-canvas` |
| Architecture decisions (Odoo version, CE vs EE, PWA stack) | `ecc:architect` agent, `ecc:architecture-decision-records`, `ecc:council` for contested calls |
| Product framing, interviews | `ecc:product-lens`, `ecc:product-capability` |
| Competitors (Bidhee, Oneflow, MISAC, MatrixNet) | `ecc:competitive-platform-analysis`, `ecc:market-research`, `ecc:deep-research` |
| Odoo/OCA docs (current, not memory) | `ecc:documentation-lookup` / `ecc:docs-lookup` agent |
| Dev env, CI | `ecc:docker-patterns`, `ecc:deployment-patterns`, `ecc:git-workflow` |
| Sync API contract | `ecc:contract-first`, `ecc:api-design` |
| Understand the Odoo codebase once the repo arrives | `graphify`, `ecc:codebase-onboarding`, `ecc:code-explorer` agent |

### Phase 1: Backend (Odoo addons)
| Task | Skill |
|---|---|
| Models, views, security, reports | `odoo-addon`, `ecc:python-patterns`, `ecc:backend-patterns` |
| Domain logic | `nepal-construction` |
| Tests | `ecc:python-testing`, `ecc:tdd-workflow` |
| Schema / SQL / indexes / migrations | `ecc:postgres-patterns`, `ecc:database-migrations`, `ecc:database-reviewer` agent |
| Errors, never silent | `ecc:error-handling`, `ecc:silent-failure-hunter` agent |
| BOQ Excel import, sample files | `anthropic-skills:xlsx`, `ecc:nutrient-document-processing` |
| DPR / MB / bill PDF checks | `anthropic-skills:pdf` |
| Feature design inside existing code | `ecc:code-architect` agent, `/ecc:feature-dev` |

### Phase 1: Site PWA and UI
| Task | Skill |
|---|---|
| Design system and per-screen rules | `ui-ux-pro-max` (read `design-system/site-to-bill/MASTER.md` first) |
| Visual direction, polish | `ecc:frontend-design-direction`, `ecc:design-system`, `ecc:make-interfaces-feel-better` |
| React / TS / Vite | `ecc:react-patterns`, `ecc:typescript-patterns`, `ecc:vite-patterns`, `ecc:frontend-patterns`, `ecc:react-performance` |
| Tests | `ecc:react-testing`, `/ecc:react-test` |
| Build failures | `/ecc:react-build`, `ecc:build-error-resolver` agent |
| Accessibility | `ecc:frontend-a11y`, `ecc:accessibility`, `ecc:a11y-architect` agent |
| English / Nepali strings | `ecc:i18n-sync` |
| Iterate a screen to quality | `/ecc:gan-design` |
| Real-browser checks: offline mode, throttling, Lighthouse PWA | chrome-devtools MCP (`emulate`, `lighthouse_audit`), `ecc:browser-qa`, `ecc:click-path-audit` |

### Phase 2–3: Cost control, claims, audit
| Task | Skill |
|---|---|
| Exception dashboard, charts | `ecc:dashboard-builder`, `dataviz` |
| Material planning, reconciliation | `ecc:inventory-demand-planning` |
| NCR and quality | `ecc:quality-nonconformance` |
| Print forms with signature/stamp boxes | `ecc:esign-field-placement` |

### Every day
| Task | Skill |
|---|---|
| Feature / bug / refactor pipelines | `/ecc:orch-add-feature`, `/ecc:orch-fix-defect`, `/ecc:orch-refine-code` |
| Whole Phase-1 MVP from the PRD | `/ecc:orch-build-mvp` |
| Review | `/code-review`, `/ecc:code-review`, `/ecc:review-pr`, `/simplify`, `ponytail:ponytail-review` |
| Keep it lean | `ponytail` (active), `ecc:refactor-cleaner` agent |
| Commits, PRs | `/ecc:prp-commit`, `/ecc:pr` |
| Long sessions | `/ecc:save-session`, `/ecc:resume-session`, `ecc:strategic-compact`, `/ecc:checkpoint` |
| Docs and codemaps | `/ecc:update-docs`, `/ecc:update-codemaps` |
| Quality gate before release | `/ecc:quality-gate`, `ecc:production-audit` |

## Skip for this project
`yt-*`, `django-*`, `laravel-*`, `springboot-*`, `quarkus-*`, `healthcare-*`, `homelab-*`, network, trading/DeFi, video, and mobile-native (`swiftui`, `kotlin`, `flutter`) skills; the site app is a PWA.
