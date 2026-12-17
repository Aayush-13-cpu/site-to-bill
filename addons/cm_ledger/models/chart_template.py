from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    def _cm_clear_invented_taxes(self, companies):
        """Odoo's generic chart puts a 15% tax on every product. Nobody approved that rate, so leave the default
        empty; finance chooses real VAT taxes in Settings (PRD: never invent tax rates)."""
        companies.sudo().write({"account_sale_tax_id": False, "account_purchase_tax_id": False})

    def _pre_load_data(self, template_code, company, template_data, data):
        """Without accounting yet, Odoo moves the company to the chart's country and currency: the US and dollars.
        Amounts already recorded would be relabelled, so keep what the owner set."""
        kept = {"currency_id": company.currency_id.id, "country_id": company.country_id.id}
        result = super()._pre_load_data(template_code, company, template_data, data)
        if template_code == "generic_coa":
            company.write(kept)
        return result

    def _post_load_data(self, template_code, company, template_data):
        super()._post_load_data(template_code, company, template_data)
        if template_code == "generic_coa":
            self._cm_clear_invented_taxes(company or self.env.company)
