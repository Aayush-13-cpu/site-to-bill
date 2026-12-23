{
    "name": "Construction Equipment & Rental",
    "summary": "Owned/hired machines, daily cost posting, rental agreements, transport trips (PRD v2 M06)",
    "version": "19.0.1.2.0",
    "category": "Manufacturing/Manufacturing",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["maintenance", "hr", "cm_dpr", "cm_ledger"],
    "data": [
        "security/cm_equipment_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/sequences.xml",
        "data/cron.xml",
        "views/cm_equipment_views.xml",
    ],
}
