from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCmBase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.munshi = new_test_user(cls.env, "cm_munshi", groups="cm_base.group_munshi")
        cls.engineer = new_test_user(cls.env, "cm_engineer", groups="cm_base.group_site_engineer")
        cls.pm = new_test_user(cls.env, "cm_pm", groups="cm_base.group_pm")
        Project = cls.env["project.project"]
        cls.open_project = Project.create({"name": "Open Site", "privacy_visibility": "employees"})
        cls.private_project = Project.create({"name": "Private Site", "privacy_visibility": "followers"})
        cls.open_project.user_id = cls.pm
        cls.open_project.message_subscribe((cls.munshi | cls.engineer).partner_id.ids)
        Location = cls.env["cm.location"]
        cls.block = Location.create({"name": "Block B", "project_id": cls.open_project.id})
        cls.floor = Location.create(
            {"name": "Floor 2", "project_id": cls.open_project.id, "parent_id": cls.block.id}
        )
        cls.private_loc = Location.create({"name": "Powerhouse", "project_id": cls.private_project.id})

    # Roles -----------------------------------------------------------------
    def test_role_hierarchy(self):
        for group in ("qs", "site_engineer", "storekeeper", "operator", "munshi"):
            self.assertTrue(self.pm.has_group(f"cm_base.group_{group}"), group)
        self.assertFalse(self.pm.has_group("project.group_project_manager"))  # it opens every project
        admin = new_test_user(self.env, "cm_admin", groups="base.group_system")
        for group in ("management", "pm", "crusher", "storekeeper", "qs"):
            self.assertTrue(admin.has_group(f"cm_base.group_{group}"), "an administrator needs no role")
        self.assertFalse(admin.cm_limited)
        self.assertFalse(self.pm.has_group("cm_base.group_crusher"))  # the crusher has its own managers
        self.assertTrue(self.engineer.has_group("cm_base.group_munshi"))
        self.assertFalse(self.engineer.has_group("cm_base.group_qs"))
        operator = new_test_user(self.env, "cm_operator", groups="cm_base.group_operator")
        self.assertTrue(operator.has_group("cm_base.group_munshi"))
        self.assertFalse(operator.has_group("cm_base.group_storekeeper"))
        crusher = new_test_user(self.env, "cm_crusher_sup", groups="cm_base.group_crusher")
        self.assertTrue(crusher.has_group("cm_base.group_storekeeper"))
        # Munshi must not inherit task/stage delete rights, but can still read projects.
        self.assertFalse(self.munshi.has_group("project.group_project_user"))
        self.assertEqual(self.open_project.with_user(self.munshi).name, "Open Site")

    def test_location_cannot_move_project(self):
        with self.assertRaises(UserError):
            self.block.with_user(self.engineer).write({"project_id": self.private_project.id})
        with self.assertRaises(UserError):
            self.block.write({"project_id": self.private_project.id})  # not even admin
        self.block.write({"project_id": self.open_project.id, "name": "Block B"})  # unchanged value is fine

    # Locations -------------------------------------------------------------
    def test_complete_name_follows_parent(self):
        self.assertEqual(self.floor.complete_name, "Block B / Floor 2")
        self.block.name = "Block C"
        self.assertEqual(self.floor.complete_name, "Block C / Floor 2")

    def test_parent_must_be_same_project(self):
        with self.assertRaises(ValidationError):
            self.env["cm.location"].create(
                {"name": "X", "project_id": self.open_project.id, "parent_id": self.private_loc.id}
            )

    def test_no_cycles(self):
        with self.assertRaises(ValidationError):
            self.block.parent_id = self.floor

    def test_duplicate_sibling_name_rejected(self):
        with self.assertRaises(ValidationError):
            self.env["cm.location"].create({"name": " block b ", "project_id": self.open_project.id})
        # Same name is fine under another parent or in another project.
        self.env["cm.location"].create(
            {"name": "Block B", "project_id": self.open_project.id, "parent_id": self.floor.id}
        )
        self.env["cm.location"].create({"name": "Block B", "project_id": self.private_project.id})

    # Security --------------------------------------------------------------
    def test_visibility_follows_project(self):
        Location = self.env["cm.location"]
        self.assertIn(self.block, Location.with_user(self.munshi).search([]))
        self.assertNotIn(self.private_loc, Location.with_user(self.munshi).search([]))
        self.private_project.message_subscribe(partner_ids=self.munshi.partner_id.ids)
        self.assertIn(self.private_loc, Location.with_user(self.munshi).search([]))
        self.assertNotIn(self.private_loc, Location.with_user(self.pm).search([]))

    def test_only_the_office_assigns_projects(self):
        Project, all_projects = self.env["project.project"], self.open_project | self.private_project
        seen = lambda user: Project.with_user(user).search([("id", "in", all_projects.ids)])
        self.assertEqual(seen(self.pm), self.open_project)
        self.private_project.message_subscribe(self.pm.partner_id.ids)
        self.assertEqual(seen(self.pm), self.open_project, "following a project is not managing it")
        with self.assertRaises(AccessError):
            self.private_project.with_user(self.pm).read(["name"])
        with self.assertRaises(AccessError):
            self.open_project.with_user(self.pm).write({"user_id": self.engineer.id})
        self.open_project.user_id = False
        self.assertFalse(seen(self.pm), "a removed manager loses the project at once")
        new = new_test_user(self.env, "cm_new", groups="cm_base.group_site_engineer")
        self.assertFalse(seen(new), "a new user sees nothing until assigned")
        for user in (self.engineer, self.pm):
            with self.assertRaises(AccessError):
                self.block.with_user(user).write({"user_ids": [(4, new.id)]})
        self.block.user_ids = new
        self.assertEqual(seen(new), self.open_project)
        owner = new_test_user(self.env, "cm_owner", groups="cm_base.group_management")
        self.assertEqual(seen(owner), all_projects)
        self.assertEqual([p.with_user(new).cm_is_mine for p in (self.open_project, )], [True])

    def test_access_rights(self):
        Location = self.env["cm.location"]
        vals = {"name": "Block D", "project_id": self.open_project.id}
        with self.assertRaises(AccessError):
            Location.with_user(self.munshi).create(vals)
        created = Location.with_user(self.engineer).create(vals)
        with self.assertRaises(AccessError):
            created.with_user(self.engineer).unlink()
        created.with_user(self.pm).unlink()

    # Units -----------------------------------------------------------------
    def test_nepali_units_convert(self):
        kg = self.env.ref("uom.product_uom_kgm")
        self.assertAlmostEqual(self.env.ref("cm_base.uom_bag")._compute_quantity(2, kg, round=False), 100)
        self.assertAlmostEqual(self.env.ref("cm_base.uom_quintal")._compute_quantity(1, kg, round=False), 100)
        cft = self.env.ref("uom.product_uom_cubic_foot")
        m3 = self.env.ref("uom.product_uom_cubic_meter")
        self.assertAlmostEqual(cft._compute_quantity(1, m3, round=False), 0.0283168, places=6)

    # Sites (M01-02, M01-11) and site assignments (M01-15) ------------------
    def test_top_level_location_is_a_site_or_crusher(self):
        self.assertEqual(self.block.site_type, "site")
        self.assertFalse(self.floor.site_type)
        crusher = self.env["cm.location"].create(
            {"name": "Crusher Plant", "project_id": self.open_project.id, "site_type": "crusher"})
        self.assertEqual(crusher.site_type, "crusher")
        with self.assertRaises(ValidationError):
            self.floor.site_type = "crusher"

    def test_users_are_assigned_to_sites_only(self):
        self.block.user_ids = self.munshi
        self.assertEqual(self.env["cm.location"].search([("user_ids", "=", self.munshi.id)]), self.block)
        with self.assertRaises(ValidationError):
            self.floor.user_ids = self.munshi
