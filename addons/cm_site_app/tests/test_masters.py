import json
from pathlib import Path

from odoo.tests import tagged

from .test_sync import SyncCommon

# Shared with the phone app's tests (site-app/src/masters.test.ts).
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "masters_v1.json").read_text())["response"]
# 1.2.0 keys that only cm_store fills (checked by cm_store's tests); absent when cm_store is not installed.
STORE_KEYS = {"stock", "open_receipts", "in_transit", "plans", "store_attention", "store_today"}


@tagged("post_install", "-at_install")
class TestMasters(SyncCommon):
    """Contract 1.1.0/1.2.0: cost codes, recipes, stores, site type and site assignment in masters (M01-05/14/15)."""

    def test_masters_match_contract_fixture(self):
        code = self.env["cm.cost.code"].create({"project_id": self.project.id, "code": "HB-RCC", "name": "RCC works"})
        self.item.cost_code_id = code
        self.env["cm.recipe.line"].create({"boq_item_id": self.item.id, "product_id": self.cement.id, "quantity": 6.5})
        self.env["cm.location"].create({"name": "Ground Floor", "project_id": self.project.id, "parent_id": self.loc.id})
        self.loc.user_ids = self.munshi
        m = self.env["cm.site.log"].with_user(self.munshi)._cm_sync_masters()
        self.assertEqual(m["contract"], FIXTURE["contract"])
        self.assertLessEqual(set(FIXTURE) - STORE_KEYS, set(m))  # other add-ons may add keys
        self.assertLessEqual(set(FIXTURE["user"]), set(m["user"]))
        for key in ("locations", "boq_items", "cost_codes", "recipes"):
            self.assertTrue(m[key], key)
            self.assertEqual(set(m[key][0]), set(FIXTURE[key][0]), key)
        self.assertEqual(m["user"]["site_ids"], [self.loc.id])
        self.assertEqual(m["boq_items"][0]["cost_code_id"], code.id)
        self.assertEqual(m["cost_codes"], [{"id": code.id, "project_id": self.project.id, "code": "HB-RCC", "name": "RCC works"}])
        self.assertEqual(m["recipes"][0]["uom_id"], self.cement.uom_id.id)
        self.assertEqual({loc["name"]: loc["site_type"] for loc in m["locations"]},
                         {"Block B": "site", "Block B / Ground Floor": False})
        self.assertEqual(m["stores"], [], "filled by cm_store")
        self.assertEqual((m["boq_items"][0]["quantity"], m["user"]["can_store"]), (120, False))

    def test_masters_hide_cost_codes_and_recipes_of_hidden_projects(self):
        hidden = self.env["cm.boq.item"].search([("project_id", "=", self.private.id)])
        self.env["cm.cost.code"].create({"project_id": self.private.id, "code": "SECRET", "name": "Weir"})
        self.env["cm.recipe.line"].create({"boq_item_id": hidden.id, "product_id": self.cement.id, "quantity": 1})
        m = self.env["cm.site.log"].with_user(self.munshi)._cm_sync_masters()
        self.assertEqual(m["cost_codes"], [])
        self.assertEqual(m["recipes"], [])
