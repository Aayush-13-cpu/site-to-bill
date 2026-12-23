from werkzeug.exceptions import abort

from odoo import SUPERUSER_ID, models
from odoo.http import request

# What the phone app needs besides its own data calls. Every other page belongs to the office.
PHONE_PATHS = ("/cm/", "/web/login", "/web/session/", "/web/content", "/web/image", "/web/assets/", "/report/pdf/cm_")


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """Only the administrator and management open the office pages; everyone else gets /site. What a user may read or
        change is decided by access rights and record rules, not here."""
        super()._pre_dispatch(rule, args)
        path = request.httprequest.path
        if (rule.endpoint.routing["type"] != "http" or not request.session.uid
                or path in ("/site", "/site-sw.js") or path.startswith(PHONE_PATHS)):
            return
        user = request.env["res.users"].with_user(SUPERUSER_ID).browse(request.session.uid)
        if user._is_internal() and not user.has_group("cm_base.group_management"):
            abort(request.redirect("/site", 303))
