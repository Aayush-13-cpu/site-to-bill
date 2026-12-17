{
    "name": "Construction Finance",
    "summary": "RA invoices, subcontracts, site expenses, loans, project P&L, cash forecast, statements, alerts (M09, M10, M13)",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_planning", "cm_dashboard"],
    "data": ["security/cm_finance_security.xml", "security/ir.model.access.csv", "views/cm_finance_views.xml"],
    "assets": {"web.assets_backend": ["cm_finance/static/src/**/*"]},
}
