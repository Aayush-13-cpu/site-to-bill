{
    "name": "Construction Document Control",
    "summary": "Versioned drawings, contracts, approvals and correspondence; no overwrite (PRD v2 M12)",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_base"],
    "data": [
        "security/cm_documents_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "views/cm_document_views.xml",
        "views/cm_document_new_version_wizard_views.xml",
    ],
}
