from odoo import api, models


class CmSiteLog(models.Model):
    _inherit = "cm.site.log"

    @api.model
    def _cm_sync_masters(self):
        """A crusher manager's phone opens on their own crushers (M07), not on the store or the site report."""
        res = super()._cm_sync_masters()
        if self.env.user.has_group("cm_base.group_crusher"):
            home = self.env["cm.location"].cm_crusher_home()
            res |= {"crushers": home["crushers"], "currency": home["symbol"]}
        return res
