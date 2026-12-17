{
    "name": "Construction Stores and Procurement Link",
    "summary": "Links cm_store (Developer A) with cm_procurement (Developer B): store locations, ready requests, issue cost",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "author": "Site-to-Bill",
    "license": "LGPL-3",
    "depends": ["cm_store", "cm_procurement"],
    "auto_install": True,
    "post_init_hook": "post_init_hook",
}
