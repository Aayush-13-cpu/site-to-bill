from odoo import api, models

# Names a fresh Odoo database gives the company before anyone has set it up.
DEFAULT_NAMES = ("My Company", "YourCompany")


class ResCompany(models.Model):
    _inherit = "res.company"

    @api.model
    def cm_setup(self):
        """How far set-up has come, so the menu only offers the next step: company, then project, then its BOQ.

        Guides the menu only; access rights are unchanged."""
        env = self.env
        company = env.company
        projects = env["project.project"].search_read([], ["name"], order="name", limit=80)
        boq = env["cm.boq.item"] if "cm.boq.item" in env else None
        with_boq = None  # None: this user cannot see BOQs, so nothing is held back for a missing one
        if boq is not None and boq.has_access("read"):
            with_boq = [p.id for p, in boq._read_group([], ["project_id"])]
        return {
            "company_ready": bool(env["project.project"].sudo().search_count([], limit=1)) or (company.name not in DEFAULT_NAMES
                                                and bool(company.street or company.city or company.phone)),
            "admin": env.user.has_group("base.group_system"),
            "can_create": env["project.project"].has_access("create"),
            "projects": projects,
            "crusher_only": bool(env.ref("cm_base.group_crusher", raise_if_not_found=False))
                            and env.user.has_group("cm_base.group_crusher")
                            and not env.user.has_group("cm_base.group_site_engineer"),
            "with_boq": with_boq,
        }
