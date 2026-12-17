from odoo import api, fields, models

from .cost_line import COST_TYPES


class AccountMoveLine(models.Model):
    """Direct costs on vendor bills and journal entries reach the cost ledger through Odoo's analytic distribution."""

    _inherit = "account.move.line"

    cm_project_id = fields.Many2one("project.project", "Construction project", index=True)
    cm_boq_item_id = fields.Many2one("cm.boq.item", "Work item", domain="[('project_id', '=', cm_project_id)]")
    cm_cost_code_id = fields.Many2one("cm.cost.code", "Cost code", compute="_compute_cm_cost_code", store=True,
                                      readonly=False)
    cm_cost_type = fields.Selection(COST_TYPES, "Cost type", help="Leave empty for stock purchases: their cost is "
                                    "posted when the material is issued, so it is never counted twice.")

    @api.depends("cm_boq_item_id")
    def _compute_cm_cost_code(self):
        for line in self:
            line.cm_cost_code_id = line.cm_boq_item_id.cost_code_id or line.cm_cost_code_id

    @api.depends("cm_project_id", "cm_cost_type")  # added to the dependencies of the core method
    def _compute_analytic_distribution(self):
        super()._compute_analytic_distribution()
        for line in self.filtered(lambda l: l.cm_cost_type and l.cm_project_id):
            project = line.cm_project_id.sudo()
            if not project.account_id:
                project._create_analytic_account()
            line.analytic_distribution = {str(project.account_id.id): 100}

    def _prepare_analytic_distribution_line(self, distribution, account_ids, distribution_on_each_plan):
        vals = super()._prepare_analytic_distribution_line(distribution, account_ids, distribution_on_each_plan)
        if self.cm_cost_type:
            vals.update(cm_project_id=self.cm_project_id.id, cm_boq_item_id=self.cm_boq_item_id.id,
                        cm_cost_code_id=self.cm_cost_code_id.id, cm_cost_type=self.cm_cost_type,
                        cm_source_model="account.move", cm_source_id=self.move_id.id)
        return vals
