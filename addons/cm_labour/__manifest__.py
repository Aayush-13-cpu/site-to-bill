{
    "name": "Construction Labour and Payroll",
    "summary": "Attendance to labour cost, wage rates, payroll with approved SSF and tax rules (M08)",
    "version": "19.0.1.1.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_ledger", "hr", "cm_theme"],
    "data": ["security/cm_labour_security.xml", "security/ir.model.access.csv", "views/cm_labour_views.xml"],
    "assets": {"web.assets_backend": ["cm_labour/static/src/**/*"]},
}
