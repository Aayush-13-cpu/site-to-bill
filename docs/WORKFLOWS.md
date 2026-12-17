# Workflows

For developers and testers. Each step names the role that does it. States are in `docs/prd-v2/STATES.md`.

## From material request to payment

```mermaid
flowchart TD
    A[Site engineer: request material<br/>phone, works offline] --> B{Manager: approve?}
    B -- No, with a reason --> A
    B -- Yes --> C{Where is it?<br/>decided per line}
    C -- In the site store --> I[Storekeeper: issue to a work item]
    C -- At our crusher --> D[Crusher: dispatch truck]
    D --> E[Storekeeper: receive truck] --> I
    C -- Must be bought --> F[Buyer: compare quotes,<br/>choose one, give the reason]
    F --> G{Manager: approve order?}
    G -- No --> F
    G -- Yes --> H[Storekeeper: receive,<br/>full or partial] --> I
    I --> J[(Cost ledger:<br/>charged once, on issue)]
    H --> K[Finance: enter vendor bill]
    K --> L{Order, receipt and bill match?}
    L -- No --> K
    L -- Yes --> M[Manager: approve payment] --> N[Finance: pay]
```

Proven by `cm_store_procurement/tests/test_joint_gate.py` and `cm_plant_finance/tests/test_plant_gate.py`.

## From daily report to client bill

```mermaid
flowchart TD
    A[Site engineer: daily report<br/>work, labour, machines, photos] --> B{Office: approve?}
    B -- Send back --> A
    B -- Yes, report is locked --> C[Measurement book entry]
    B --> D[(Cost ledger:<br/>wages and machine hours)]
    V[Client-approved variation] --> C
    C --> E[QS: approve measurement] --> F[RA bill:<br/>retention, advance, TDS, VAT]
    F --> G[Submit to client] --> H[Manager: certify]
    H --> I[Finance: post invoice] --> J[Client pays] --> K[Bill is paid]
    I --> R[Retention held until released]
```

The quantity is typed once, in the daily report. Nobody types a quantity into a bill. Proven by
`cm_finance/tests/test_finance.py::test_daily_report_to_paid_ra_invoice`.

## From tender to project budget

```mermaid
flowchart LR
    A[Tender with deadline] --> B[Estimate with rate analysis] --> C{Manager: approve}
    C --> D[Bid submitted] --> E[Won] --> F[Project, contract and BOQ<br/>are created]
    C --> G[Budget rates on the BOQ]
    F --> G
    F --> H[Guarantees, insurance,<br/>variations, extensions]
```

Proven by `cm_tender/tests/test_tender.py`.
