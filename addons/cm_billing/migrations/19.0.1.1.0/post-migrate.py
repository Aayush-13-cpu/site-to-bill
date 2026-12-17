def migrate(cr, version):
    # Projects that already submitted bills were billing on their stored terms: keep them working.
    # Others must confirm their terms once (defaults VAT 13 / TDS 1.5 / retention 5 were removed, PRD v2 M10).
    cr.execute("""
        UPDATE project_project p SET cm_billing_terms_confirmed = TRUE
         WHERE EXISTS (SELECT 1 FROM cm_bill b WHERE b.project_id = p.id AND b.state != 'draft')
    """)
