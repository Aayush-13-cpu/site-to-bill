{
    "name": "Construction Crusher",
    "summary": "Crusher production batches, dispatch, grade stock, cost per tonne (PRD v2 M07)",
    "version": "19.0.1.6.0",
    "category": "Inventory/Inventory",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["stock", "cm_base", "cm_store", "cm_ledger"],
    "data": [
        "security/cm_crusher_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/sequences.xml",
        "views/cm_crusher_views.xml",
    ],
    "assets": {"web.assets_backend": ["cm_crusher/static/src/**/*"]},
}
