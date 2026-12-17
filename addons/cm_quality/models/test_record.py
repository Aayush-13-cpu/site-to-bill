from odoo import _, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.cm_base.bikram_sambat import bs_date_field

TEST_TYPES = [
    ("cube", "Concrete cube strength"),
    ("slump", "Slump"),
    ("rebar", "Rebar (tensile/bend)"),
    ("density", "Density / CBR"),
    ("pile", "Pile integrity / load"),
    ("pressure", "Pressure"),
]
RESULTS = [("pending", "Pending"), ("pass", "Pass"), ("fail", "Fail")]


class CmQualityTest(models.Model):
    """Test record linked to work item, site and date (M11-01). Lab bill posts to the cost ledger (M11-04)."""

    _name = "cm.quality.test"
    _description = "Quality Test Record"
    _order = "date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char("Reference", required=True, copy=False, default="/")
    test_type = fields.Selection(TEST_TYPES, required=True, index=True)
    boq_item_id = fields.Many2one("cm.boq.item", "Work item", required=True, ondelete="restrict", index=True)
    project_id = fields.Many2one(related="boq_item_id.project_id", store=True, index=True)
    location_id = fields.Many2one("cm.location", "Site", domain="[('project_id', '=', project_id)]", ondelete="set null")
    date = fields.Date("Sample date", required=True, default=fields.Date.today, index=True)
    date_bs = bs_date_field("date", "date_bs")
    pour_layer = fields.Char("Pour / layer", help="E.g. Pier P2 pour 3, Layer 4 sub-base")
    sample_ref = fields.Char("Sample reference")
    lab_name = fields.Char("Lab / agency")
    measured_value = fields.Float("Measured value", digits=(16, 3))
    threshold_value = fields.Float("Required value", digits=(16, 3))
    unit = fields.Char("Unit", help="E.g. MPa, mm, %")
    result = fields.Selection(RESULTS, default="pending", required=True, tracking=True)
    lab_bill_amount = fields.Monetary("Lab bill (NPR)", currency_field="currency_id")
    currency_id = fields.Many2one(related="project_id.currency_id")
    state = fields.Selection([("draft", "Draft"), ("confirmed", "Confirmed")], default="draft", required=True, tracking=True)
    cm_cost_missing = fields.Boolean(
        "No cost code", help="The work item has no cost code, so the lab bill did not reach the project cost ledger.")

    def _cm_event(self):
        self.ensure_one()
        return f"quality_test:{self.id}"

    def action_confirm(self):
        """Confirm the test and, if there is a lab bill, post it to the shared cost ledger (M11-04)."""
        for rec in self.filtered(lambda r: r.state == "draft"):
            rec.state = "confirmed"
            if not rec.lab_bill_amount:
                continue
            has_code = bool(rec.boq_item_id.cost_code_id)
            rec.cm_cost_missing = not has_code
            if has_code:
                self.env["cm.cost.ledger"].post({
                    "event_id": rec._cm_event(), "project_id": rec.project_id.id,
                    "boq_item_id": rec.boq_item_id.id, "date": rec.date,
                    "cost_type": "testing", "amount": rec.lab_bill_amount,
                    "name": _("Lab test: %(type)s (%(ref)s)", type=dict(TEST_TYPES)[rec.test_type], ref=rec.name),
                    "source_model": self._name, "source_id": rec.id,
                })

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("cm.quality.test") or "/"
        return super().create(vals_list)
