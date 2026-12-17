from odoo import _, api, fields, models
from odoo.exceptions import UserError

COST_TYPES = [
    ("labour", "Labour"), ("material", "Material"), ("equipment", "Equipment"), ("fuel", "Fuel"),
    ("subcontract", "Subcontract"), ("crusher", "Crusher supply"), ("testing", "Testing and consultancy"),
    ("expense", "Site expense"), ("overhead", "Overhead"), ("finance", "Bank charges and interest"),
]
_KEYS = {"event_id", "project_id", "date", "cost_type", "amount", "name", "boq_item_id", "cost_code_id", "product_id",
         "quantity", "uom_id", "partner_id", "source_model", "source_id"}
_REQUIRED = ("event_id", "project_id", "date", "cost_type", "amount", "name")


class AccountAnalyticLine(models.Model):
    """The project cost ledger IS Odoo's analytic ledger: cost = -amount. No parallel ledger."""

    _inherit = "account.analytic.line"

    cm_project_id = fields.Many2one("project.project", "Construction project", index=True, ondelete="restrict")
    cm_boq_item_id = fields.Many2one("cm.boq.item", "Work item", index=True, ondelete="restrict")
    cm_cost_code_id = fields.Many2one("cm.cost.code", "Cost code", index=True, ondelete="restrict")
    cm_cost_type = fields.Selection(COST_TYPES, "Cost type", index=True)
    cm_event_id = fields.Char("Event ID", index=True, copy=False, readonly=True)
    cm_source_model = fields.Char("Source model", readonly=True)
    cm_source_id = fields.Many2oneReference("Source record", model_field="cm_source_model", readonly=True)
    cm_reversal_of_id = fields.Many2one("account.analytic.line", "Reverses", readonly=True, ondelete="restrict")

    _cm_unique_event = models.Constraint("UNIQUE(cm_event_id)", "This event was already posted to the cost ledger.")

    def write(self, vals):
        posted = self.filtered("cm_event_id")
        if posted and set(vals) - {"tag_ids"}:
            raise UserError(_("Posted cost lines cannot be changed. Reverse them and post again."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _cm_unlink_never_posted(self):
        if any(line.cm_event_id for line in self):
            raise UserError(_("Posted cost lines cannot be deleted. Reverse them instead."))


class CmCostLedger(models.AbstractModel):
    """Cost-ledger contract v1 (docs/contracts/cost-ledger.md). Every module posts through here."""

    _name = "cm.cost.ledger"
    _description = "Cost Ledger Service"

    @api.model
    def post(self, vals):
        """Post one cost event exactly once. Returns the ledger line (the existing one on a repeat)."""
        unknown, missing = set(vals) - _KEYS, [k for k in _REQUIRED if not vals.get(k)]
        if unknown or missing:
            raise UserError(_("Invalid cost event. Missing: %(missing)s. Unknown: %(unknown)s.",
                              missing=", ".join(missing) or "-", unknown=", ".join(sorted(unknown)) or "-"))
        if vals["cost_type"] not in dict(COST_TYPES):
            raise UserError(_("Unknown cost type: %s.", vals["cost_type"]))
        if vals["amount"] < 0:
            raise UserError(_("A cost cannot be negative. Reverse the original event instead."))
        # sudo: callers check their own role; the ledger itself is not writable by site roles.
        Line = self.env["account.analytic.line"].sudo()
        project = self.env["project.project"].sudo().browse(vals["project_id"])
        item = self.env["cm.boq.item"].sudo().browse(vals.get("boq_item_id") or False)
        code = self.env["cm.cost.code"].sudo().browse(vals.get("cost_code_id") or False) or item.cost_code_id
        company = project.company_id or self.env.company
        amount = company.currency_id.round(vals["amount"])

        existing = Line.search([("cm_event_id", "=", vals["event_id"])])
        if existing:
            same = (existing.cm_project_id == project and existing.cm_cost_type == vals["cost_type"]
                    and company.currency_id.compare_amounts(-existing.amount, amount) == 0)
            if not same:
                raise UserError(_("Event %s is already posted with different values. Reverse it and use a new event.",
                                  vals["event_id"]))
            return existing
        if item and item.project_id != project:
            raise UserError(_("The work item belongs to another project."))
        if not code:
            raise UserError(_("No cost code for %s. Set one on the work item first.",
                              item.display_name or vals["name"]))
        if not item and not code.is_overhead:
            raise UserError(_("Cost code %s is not overhead, so a work item is required.", code.code))
        if code.project_id != project:
            raise UserError(_("Cost code %s belongs to another project.", code.code))
        company._cm_check_open(vals["date"])
        if not project.account_id:
            project._create_analytic_account()
        return Line.create({
            "name": vals["name"], "date": vals["date"], "account_id": project.account_id.id, "amount": -amount,
            "company_id": company.id, "unit_amount": vals.get("quantity") or 0.0,
            "product_id": vals.get("product_id"), "product_uom_id": vals.get("uom_id"),
            "partner_id": vals.get("partner_id"), "cm_project_id": project.id, "cm_boq_item_id": item.id,
            "cm_cost_code_id": code.id, "cm_cost_type": vals["cost_type"], "cm_event_id": vals["event_id"],
            "cm_source_model": vals.get("source_model"), "cm_source_id": vals.get("source_id"),
        })

    @api.model
    def reverse(self, event_id, date=None):
        """Cancel an event with an equal, opposite line. Safe to repeat. Returns the reversal (empty if never posted)."""
        Line = self.env["account.analytic.line"].sudo()
        line = Line.search([("cm_event_id", "=", event_id)])
        if not line:
            return line
        existing = Line.search([("cm_event_id", "=", f"{event_id}:rev")])
        if existing:
            return existing
        day = fields.Date.to_date(date) or line.date
        line.company_id._cm_check_open(day)
        return line.copy({"amount": -line.amount, "unit_amount": -line.unit_amount, "date": day,
                          "name": _("Reversal: %s", line.name), "cm_event_id": f"{event_id}:rev",
                          "cm_reversal_of_id": line.id})

    @api.model
    def costs(self, domain, groupby="cm_cost_type"):
        """Actual cost per group, as positive numbers. Callers pass projects the user may see."""
        rows = self.env["account.analytic.line"].sudo()._read_group(
            [("cm_cost_type", "!=", False), *domain], [groupby], ["amount:sum"])
        return {key: -total for key, total in rows}
