{
    "name": "Construction Theme",
    "summary": "One look for every office screen: colours, cards, tables, page header, figure strip",
    "version": "19.0.1.2.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_base"],
    "assets": {
        "web.assets_backend": ["cm_theme/static/src/**/*", ("remove", "cm_theme/static/src/dark/*")],
        "web.assets_web_dark": [
            ("before", "web/static/src/scss/primary_variables.scss", "cm_theme/static/src/dark/variables.scss"),
            "cm_theme/static/src/dark/dark.scss",
        ],
    },
    "auto_install": True,
}
