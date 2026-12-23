{
    "name": "Construction Audit",
    "summary": "Tamper-evident audit trail, automatic project checks, and findings tracked to closure",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_dpr"],
    "data": [
        "security/cm_audit_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/cm_audit_data.xml",
        "report/audit_report.xml",
        "views/cm_audit_views.xml",
    ],
}
