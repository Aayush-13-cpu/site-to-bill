from odoo import api, fields, models


class CmBoqItem(models.Model):
    _inherit = "cm.boq.item"

    photo_required = fields.Boolean(help="Site logs with work on this item cannot be submitted without photos.")
    work_line_ids = fields.One2many("cm.site.log.work", "boq_item_id", "Site Work")
    done_quantity = fields.Float("Done (approved)", digits="Product Unit", compute="_compute_progress", store=True)
    progress = fields.Float("Progress %", compute="_compute_progress", store=True, aggregator=None)

    @api.depends("quantity", "work_line_ids.quantity", "work_line_ids.log_id.state")
    def _compute_progress(self):
        for item in self:
            item.done_quantity = sum(
                line.quantity for line in item.work_line_ids if line.log_id.state == "approved"
            )
            item.progress = item.done_quantity / item.quantity * 100 if item.quantity else 0.0
