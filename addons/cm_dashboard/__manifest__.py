{
    "name": "Construction Overview",
    "summary": "Home dashboard: today's site logs, approvals, progress by value, and audit exceptions",
    "version": "19.0.1.3.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_theme", "cm_billing"],
    "data": ["security/ir.model.access.csv", "security/cm_dashboard_security.xml", "security/cm_project_rules.xml", "views/cm_dashboard_views.xml"],
    "assets": {
        "web.assets_backend": ["cm_dashboard/static/src/**/*"],
    },
}
