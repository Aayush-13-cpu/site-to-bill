{
    "name": "Construction BOQ",
    "summary": "Bill of Quantities per project, imported from the contractor's Excel",
    "version": "19.0.1.1.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_base", "mail", "base_import", "product"],
    "data": [
        "security/cm_boq_security.xml",
        "security/ir.model.access.csv",
        "views/cm_boq_item_views.xml",
        "views/cm_masters_views.xml",
        "views/project_project_views.xml",
        "views/cm_boq_menus.xml",
    ],
}
