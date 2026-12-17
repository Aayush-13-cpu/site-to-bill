def post_init_hook(env):
    """Companies whose generic chart was loaded before this module. See models/chart_template.py."""
    companies = env["res.company"].search([("chart_template", "=", "generic_coa")])
    env["account.chart.template"]._cm_clear_invented_taxes(companies)
