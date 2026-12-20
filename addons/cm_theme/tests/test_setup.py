from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestSetup(TransactionCase):
    def test_company_then_project(self):
        self.env["project.project"].search([]).write({"active": False})
        company = self.env.company
        company.write({"name": "My Company", "street": False, "city": False, "phone": False})
        setup = self.env["res.company"].cm_setup
        self.assertFalse(setup()["company_ready"])
        company.write({"name": "Sample Construction", "city": "Kathmandu"})
        self.assertTrue(setup()["company_ready"])
        self.assertEqual(setup()["projects"], [])
        project = self.env["project.project"].create({"name": "Setup Site"})
        self.assertEqual([p["id"] for p in setup()["projects"]], [project.id])

    def test_an_existing_project_is_never_held_back(self):
        self.env["project.project"].create({"name": "Old Site"})
        self.env.company.write({"name": "My Company"})
        user = new_test_user(self.env, "setup_user", groups="base.group_user")
        state = self.env["res.company"].with_user(user).cm_setup()
        self.assertTrue(state["company_ready"])
        self.assertFalse(state["admin"])
