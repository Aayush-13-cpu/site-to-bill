from . import models


def post_init_hook(env):
    env["stock.warehouse"].search([("cm_location_id", "!=", False)])._cm_mark_locations()
