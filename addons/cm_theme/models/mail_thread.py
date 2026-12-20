from markupsafe import Markup

from odoo import _, models
from odoo.tools import is_html_empty


class MailThread(models.AbstractModel):
    _inherit = "mail.thread"

    def get_empty_list_help(self, help_message):
        # our screens without their own help get the plain empty state, not mail's "Create new document"
        # (models without mail get the same text from pages.js)
        if self._name.startswith("cm.") and is_html_empty(help_message):
            help_message = Markup("<p>%s</p><p>%s</p>") % (
                _("Nothing here yet."),
                _("Add one with New, or clear the search filters."),
            )
        return super().get_empty_list_help(help_message)
