{
    "name": "Construction Procurement",
    "summary": "Material requests, crusher-first routing, quotes, PO approval, price history and three-way match (M04, M09-02)",
    "version": "19.0.1.0.2",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_ledger", "purchase_stock"],
    "data": [
        "security/cm_procurement_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/cm_procurement_data.xml",
        "views/cm_procurement_views.xml",
    ],
}
