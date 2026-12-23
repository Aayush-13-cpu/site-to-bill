{
    "name": "Construction Billing",
    "summary": "Measurement Book and Running Account (RA / IPC) bills with retention, advance recovery, TDS and VAT",
    "version": "19.0.1.3.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_audit"],
    "data": [
        "security/cm_billing_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/cm_billing_data.xml",
        "report/bill_report.xml",
        "views/cm_billing_views.xml",
    ],
}
