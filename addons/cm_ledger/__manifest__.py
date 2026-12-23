{
    "name": "Construction Cost Ledger",
    "summary": "Cost codes, material recipes and one cost ledger on Odoo's analytic lines (shared contract for all cm_ modules)",
    "version": "19.0.1.0.1",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_billing", "account"],
    "data": [
        "security/cm_ledger_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "views/cm_ledger_views.xml",
    ],
    "post_init_hook": "post_init_hook",
}
