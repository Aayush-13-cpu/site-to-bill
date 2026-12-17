# ADR 0002 — Generic operation outbox + server idempotency ledger
Date: 2026-12-17 · Status: accepted · Owner: Developer A · Contract 1.0.0

## Context
CONTRACT.md requires: durable outbox written before local success; op ID idempotency; duplicate returns original
result; per-op validation in a transaction; conflicts keep the local payload; no silent last-write-wins. The existing
sync covered only the site log (`logs/push`, idempotent by record uuid). P1/P2 add receipts, issues, transfers,
counts, equipment logs, crusher production/dispatch, requests.

## Decision
- Phone: one IndexedDB outbox (`site-app/src/outbox.ts`, DB `site-app-outbox`), ops `{op_id, user_id, seq, action,
  payload, status}`; flushed in `seq` order; removed only on `applied`/`duplicate`.
- Server: `POST /cm/api/v1/ops/push` → `cm.sync.operation._cm_push`. Each op in its own savepoint, as the user.
  Applied ops are stored (`op_id` UNIQUE) with their result; re-send returns `duplicate` + original result.
  Rejected/conflict ops are not stored. New entities = new entries in `ACTIONS`, not new routes.
- Versioning: `CONTRACT_VERSION` semver returned by masters and ops; breaking change → `/cm/api/v2/`.

## Consequences
- Each P1+ handler must be idempotent on its own record `client_uuid` as well (defence in depth) and must enforce
  stock/period rules inside the savepoint.
- `logs/push` stays for the current DPR screen (backward compatible); `site_log.upsert` is the same logic via ops.
