---
name: site-pwa-offline
description: Rules for the offline-first site PWA (site-app/) and its sync API with Odoo — local queue, idempotent sync, photo upload, and site-ready UX. Use for any work in site-app/, cm_site_app, or the cm_dpr sync controllers.
---

# Offline Site PWA

Stack: React + TypeScript + Vite PWA, IndexedDB for local data. Built output is served by the `cm_site_app` Odoo addon (same origin). Before adding any library, check it is needed (ponytail) and current (`ecc:documentation-lookup`).

## Sync model
- **Masters pull down** (projects, locations, active BOQ items, products, UoMs, workers, equipment): `GET /cm/api/v1/masters?since=<server write_date>`; store one cursor per table.
- **Entries push up**: every record gets a `client_uuid` (`crypto.randomUUID()`) when created. Push is idempotent; the server returns `{client_uuid: server_id}`.
- **Queue**: outbox table in IndexedDB; retry with backoff on reconnect, on `online` events and on app open. Never drop a record on error; mark it `failed` with the server message and show it to the user.
- **Ownership**: the device may edit a record only while it is a draft. After submit the server is authoritative; pull the server state back.
- **Photos**: compress on device (long edge ~1600 px, JPEG ~0.7, target ~200 KB), upload separately after the parent record syncs, linked by client_uuid.
- **Auth**: Odoo session (same origin). If the session expires while offline, keep queuing; ask for login only when online and a push gets 401. Never lose queued data on logout without warning.
- The API contract lives in `docs/api/sync.md`. Change the contract first, then both sides.

## Site UX rules (from design-system/site-to-bill/MASTER.md)
- Target: a 2-minute end-of-day log on a low-end Android phone, outdoors, possibly with dirty hands.
- Touch targets ≥ 48×48 px, ≥ 8 px apart; primary action is a full-width bottom button.
- Minimum typing: pickers for BOQ item / location / trade, steppers for counts, recent values remembered.
- Always-visible sync state: `Saved on phone` / `Syncing…` / `Synced` / `Failed — tap to retry`. Never show success before the data is safe locally.
- Labels above fields; errors next to the field in plain language; never placeholder-only labels.
- English and Nepali (Devanagari font fallback); numbers in tabular figures.
- Dates show BS + AD.
- No hover-only interactions, no emoji icons (one SVG icon set), respect `prefers-reduced-motion`.
- Self-host fonts and icons; there is no CDN offline.

## Must-have tests
- Unit: outbox queue (retry, idempotency, failure surfacing), photo compression, BS/AD display.
- E2E (`ecc:e2e-runner`): create DPR offline → reload app → still there → go online → synced exactly once → visible in Odoo.
- Device check: chrome-devtools MCP `emulate` (offline + slow 3G, 360×640 viewport) and `lighthouse_audit` (PWA, accessibility).
- Before delivery: ui-ux-pro-max `references/pro-rules.md` pre-delivery checklist.
