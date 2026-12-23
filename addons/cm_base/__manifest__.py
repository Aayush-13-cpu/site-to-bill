{
    "name": "Construction Base",
    "summary": "Site roles, site locations and Nepali units for Site-to-Bill",
    "version": "19.0.1.3.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["project", "uom"],
    "data": [
        "security/cm_security.xml",
        "security/ir.model.access.csv",
        "security/cm_project_rules.xml",
        "data/uom_data.xml",
        "views/cm_location_views.xml",
        "views/project_project_views.xml",
        "views/cm_menus.xml",
        "views/cm_company_views.xml",
    ],
    "assets": {
        "web._assets_primary_variables": [
            ("before", "web/static/src/scss/primary_variables.scss", "cm_base/static/src/scss/brand_variables.scss"),
        ],
    },
    "post_init_hook": "_set_up_nepal",
    "application": True,
}
