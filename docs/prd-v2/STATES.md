# State diagrams — stock, plant, equipment (A, P0 draft for P1/P2)
Only documented transitions (PRD M05–M07, CONTRACT events). Drafts never affect official balances; reversals, not
deletion, after confirmation. Phone states (local) are separate from server states.

## Phone record / outbox (all A entities)
```mermaid
stateDiagram-v2
  [*] --> LocalDraft: Save as draft
  LocalDraft --> Queued: Confirm (written to outbox before "saved")
  [*] --> Queued: Confirm
  Queued --> Syncing: online / foreground / timer
  Syncing --> Synced: applied | duplicate
  Syncing --> Queued: offline | retry | timeout
  Syncing --> NeedsAttention: conflict | rejected
  NeedsAttention --> Queued: user corrects and resubmits
```
Pills: Synced · Offline · will sync · Syncing… · Needs attention (DESIGN.md / CONTRACT.md 6).

## Receipt against PO (M05)
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Confirmed: storekeeper confirms (qty>0, PO open)
  Confirmed --> Done: server posts 1 stock move, PO received qty += accepted
  Confirmed --> Disposition: condition Damaged/Short or qty > PO balance
  Disposition --> Done: per approved policy (Q2, not yet defined)
  Done --> Reversed: correction by reversal move
```
## Issue to work item (M05)
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Confirmed: qty <= available (server re-checks)
  Confirmed --> Done: 1 stock move out, cost to work item cost code
  Confirmed --> Rejected: insufficient server stock (concurrent issue)
  Done --> Reversed: return / correction
```
Within plan ⇔ issued so far + this ≤ BOQ allowance (recipe × BOQ qty × (1+wastage)); otherwise "Exceeded" warning.
## Transfer (site↔site, crusher→site)
```mermaid
stateDiagram-v2
  [*] --> Draft
  Draft --> Dispatched: source −qty, in-transit +qty
  Dispatched --> Received: in-transit −qty, destination +qty (received qty may differ → variance)
  Dispatched --> Cancelled: before receipt, reversal to source
```
## Stock count
```mermaid
stateDiagram-v2
  [*] --> Counting
  Counting --> Submitted: counted qty per product
  Submitted --> Applied: approved → adjustment move = counted − theoretical (variance kept, traceable)
```
## Machine (M06)
```mermaid
stateDiagram-v2
  [*] --> Available
  Available --> Working: assigned to site + operator
  Working --> Idle: idle hours with reason
  Idle --> Working
  Working --> Breakdown
  Idle --> Breakdown
  Breakdown --> Maintenance
  Maintenance --> Available
  Available --> Returned: hired machine, agreement end
```
## Crusher (M07)
```mermaid
stateDiagram-v2
  [*] --> Running
  Running --> Stopped: breakdown / power / permit / monsoon ban
  Stopped --> Running
  Running --> Production: daily record (raw in t, output by grade t)
  Production --> Running: grade stock +, raw stock −
```
Dispatch: crusher grade stock − → linked destination Transfer (Dispatched) at internal transfer rate (rate is config).
