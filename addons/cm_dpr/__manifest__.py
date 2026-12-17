{
    "name": "Construction Daily Site Log",
    "summary": "Daily site log (DPR): work, labour, materials, equipment, delays, photos, approval and PDF",
    "version": "19.0.1.1.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_boq", "product", "maintenance"],
    "data": [
        "security/cm_dpr_security.xml",
        "security/ir.model.access.csv",
        "report/site_log_report.xml",
        "report/eot_pack_report.xml",
        "views/cm_site_log_views.xml",
        "views/cm_boq_item_views.xml",
        "views/cm_dpr_menus.xml",
        "views/cm_delay_views.xml",
    ],
}
