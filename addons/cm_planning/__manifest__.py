{
    "name": "Construction Planning and Progress",
    "summary": "Schedule with critical path, planned vs actual, daily report weather and due time, issue requests from recipes (M03)",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_procurement", "cm_labour", "cm_site_app"],
    "data": ["security/cm_planning_security.xml", "security/ir.model.access.csv", "security/cm_project_rules.xml", "views/cm_planning_views.xml"],
    "assets": {"web.assets_backend": ["cm_planning/static/src/**/*"]},
}
