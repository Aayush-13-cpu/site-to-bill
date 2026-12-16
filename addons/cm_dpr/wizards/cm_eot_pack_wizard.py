from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.cm_base.bikram_sambat import format_bs

from ..models.cm_site_log_lines import DELAY_CAUSES

# Usually the contractor's own risk under standard conditions, so left out of a claim unless asked for.
CONTRACTOR_SIDE = ("material", "equipment", "labour")


class CmEotPackWizard(models.TransientModel):
    """Extension-of-time evidence pack (A5): delays from approved daily logs, grouped by cause, with photos."""

    _name = "cm.eot.pack.wizard"
    _description = "EOT Evidence Pack"

    project_id = fields.Many2one("project.project", required=True,
                                 default=lambda self: self.env.context.get("default_project_id"))
    date_from = fields.Date("From", required=True,
                            default=lambda self: fields.Date.context_today(self) - timedelta(days=30))
    date_to = fields.Date("To", required=True, default=fields.Date.context_today)
    hours_per_day = fields.Float("Working hours per day", default=8.0,
                                 help="Used to convert hours lost into equivalent working days.")
    include_contractor = fields.Boolean(
        "Include contractor-side causes",
        help="Material shortage, equipment breakdown and labour shortage are usually the contractor's own risk. "
             "Include them for an internal review; leave them out of a claim to the client.")

    @api.constrains("date_from", "date_to", "hours_per_day")
    def _check_period(self):
        for pack in self:
            if pack.date_from > pack.date_to:
                raise ValidationError(_("The period must start before it ends."))
            if pack.hours_per_day <= 0:
                raise ValidationError(_("Working hours per day must be more than zero."))

    def _cm_eot_data(self):
        """Everything the PDF shows. Read as the current user, so record rules apply."""
        self.ensure_one()
        domain = [("project_id", "=", self.project_id.id), ("date", ">=", self.date_from),
                  ("date", "<=", self.date_to), ("log_id.state", "=", "approved")]
        if not self.include_contractor:
            domain.append(("cause", "not in", CONTRACTOR_SIDE))
        delays = self.env["cm.site.log.delay"].search(domain, order="date, id")
        labels = dict(DELAY_CAUSES)
        causes = []
        for code in set(delays.mapped("cause")):
            events = delays.filtered(lambda d: d.cause == code)
            hours = sum(events.mapped("hours"))
            causes.append({"code": code, "label": labels[code], "events": events, "hours": hours,
                           "days": len(set(events.mapped("date"))),
                           "equivalent_days": round(hours / self.hours_per_day, 2)})
        causes.sort(key=lambda c: (-c["hours"], c["label"]))
        photos = []
        for log in delays.log_id.sorted("date"):
            # sudo: the user can read this log, so its photos too, even ones a colleague uploaded before first saving it.
            images = log.sudo().photo_ids.filtered(lambda a: (a.mimetype or "").startswith("image/"))
            if images:
                photos.append({"date": log.date, "date_bs": log.date_bs, "attachments": images})
        total = sum(delays.mapped("hours"))
        return {
            "causes": causes, "photos": photos, "total_hours": total,
            "total_days": len(set(delays.mapped("date"))),
            "total_equivalent_days": round(total / self.hours_per_day, 2),
            "from_bs": format_bs(self.date_from), "to_bs": format_bs(self.date_to),
        }

    def action_print(self):
        self.ensure_one()
        return self.env.ref("cm_dpr.action_report_eot_pack").report_action(self)
