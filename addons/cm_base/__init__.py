from . import models


def _set_up_nepal(env):
    """First install: the company is in Nepal and works in rupees, before accounting makes its journals. Never on an upgrade."""
    company = env.ref("base.main_company")
    if not company.country_id:
        env.ref("base.NPR").active = True
        company.write({"country_id": env.ref("base.np").id, "currency_id": env.ref("base.NPR").id})
        env.ref("base.user_admin").tz = "Asia/Kathmandu"
