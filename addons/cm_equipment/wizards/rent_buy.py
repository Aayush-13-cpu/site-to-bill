from odoo import api, fields, models


class CmRentBuyWizard(models.TransientModel):
    """Rent vs buy comparison tool (M06 acceptance: break-even uses entered costs). M06-05."""

    _name = "cm.rent.buy.wizard"
    _description = "Rent vs Buy Comparison"

    currency_id = fields.Many2one("res.currency", related="company_id.currency_id")
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)

    # Inputs — all from the user, never hardcoded defaults
    expected_hours = fields.Float("Expected usage (h)", digits=(16, 2))
    rental_rate = fields.Monetary("Rental rate (NPR/h)")
    purchase_price = fields.Monetary("Purchase price (NPR)")
    interest_rate_pct = fields.Float("Interest rate (%/yr)", digits=(5, 2))
    annual_maintenance = fields.Monetary("Annual maintenance (NPR)")
    operator_annual = fields.Monetary("Operator cost/year (NPR)")
    resale_value = fields.Monetary("Resale value (NPR)")
    useful_life_years = fields.Float("Useful life (years)", digits=(10, 1))
    annual_hours = fields.Float("Annual operating hours", digits=(16, 0))

    # Outputs
    total_rental_cost = fields.Monetary("Total rental cost", compute="_compute_comparison")
    total_ownership_cost = fields.Monetary("Total ownership cost", compute="_compute_comparison")
    break_even_hours = fields.Float("Break-even (h)", digits=(16, 2), compute="_compute_comparison")
    recommendation = fields.Char(compute="_compute_comparison")

    @api.depends("expected_hours", "rental_rate", "purchase_price", "interest_rate_pct",
                 "annual_maintenance", "operator_annual", "resale_value", "useful_life_years", "annual_hours")
    def _compute_comparison(self):
        for rec in self:
            if not rec.expected_hours or not rec.annual_hours:
                rec.total_rental_cost = 0
                rec.total_ownership_cost = 0
                rec.break_even_hours = 0
                rec.recommendation = "Enter all inputs."
                continue

            years = rec.expected_hours / rec.annual_hours if rec.annual_hours else 0
            rent = rec.rental_rate * rec.expected_hours

            # ownership: depreciation + interest + maintenance + operator − resale (over lifetime)
            depreciation = (rec.purchase_price - rec.resale_value) / max(rec.useful_life_years, 0.01)
            interest = rec.purchase_price * (rec.interest_rate_pct / 100)
            annual_own = depreciation + interest + rec.annual_maintenance + rec.operator_annual
            own = annual_own * years

            rec.total_rental_cost = rent
            rec.total_ownership_cost = own

            # break-even: rent_rate * h = (annual_own / annual_hours) * h + (purchase - resale)
            hourly_own = annual_own / rec.annual_hours if rec.annual_hours else 0
            diff = rec.rental_rate - hourly_own
            if diff > 0:
                be = (rec.purchase_price - rec.resale_value) / diff
                rec.break_even_hours = be
                rec.recommendation = f"Buy if usage exceeds {be:.0f} h; rent below."
            else:
                rec.break_even_hours = 0
                rec.recommendation = "Hire rate ≤ ownership hourly cost — renting is never cheaper than owning."
