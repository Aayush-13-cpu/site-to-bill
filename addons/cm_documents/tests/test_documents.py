import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestDocuments(TransactionCase):
    """M12-01: versioned drawings/contracts/approvals/correspondence; no overwrite."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.qs = new_test_user(cls.env, "doc_qs", groups="cm_base.group_qs")
        cls.project = cls.env["project.project"].create({"name": "Test Project Docs", "privacy_visibility": "employees"})
        cls.project.message_subscribe(cls.qs.partner_id.ids)
        cls.v1_content = base64.b64encode(b"drawing rev A")

    def _make_doc(self, **extra):
        vals = {
            "name": "Foundation plan", "category": "drawing", "project_id": self.project.id,
            "file_data": self.v1_content, "file_name": "plan-a.pdf",
        }
        vals.update(extra)
        return self.env["cm.document"].with_user(self.qs).create(vals)

    def test_new_version_supersedes_without_changing_the_old_one(self):
        v1 = self._make_doc()
        self.assertEqual((v1.version, v1.is_latest), (1, True))
        v2_content = base64.b64encode(b"drawing rev B")
        v2 = v1.with_user(self.qs).action_new_version(v2_content, "plan-b.pdf", note="Rev B after RFI-12")
        self.assertEqual((v2.version, v2.is_latest, v2.previous_version_id), (2, True, v1))
        self.assertEqual(base64.b64decode(v2.file_data), b"drawing rev B")
        v1.invalidate_recordset()
        self.assertFalse(v1.is_latest)
        self.assertEqual(base64.b64decode(v1.file_data), b"drawing rev A")  # untouched

    def test_old_version_cannot_be_edited(self):
        v1 = self._make_doc()
        with self.assertRaises(UserError):
            v1.with_user(self.qs).write({"name": "Renamed"})

    def test_note_can_still_be_added(self):
        v1 = self._make_doc()
        v1.with_user(self.qs).write({"note": "Approved by consultant"})
        self.assertEqual(v1.note, "Approved by consultant")

    def test_cannot_delete_a_version(self):
        v1 = self._make_doc()
        with self.assertRaises(UserError):
            v1.with_user(self.qs).unlink()

    def test_cannot_supersede_an_already_superseded_version(self):
        v1 = self._make_doc()
        v1.with_user(self.qs).action_new_version(base64.b64encode(b"rev B"), "plan-b.pdf")
        with self.assertRaises(UserError):
            v1.with_user(self.qs).action_new_version(base64.b64encode(b"rev C"), "plan-c.pdf")

    def test_hidden_project_is_not_visible(self):
        private = self.env["project.project"].create({"name": "Private Project", "privacy_visibility": "followers"})
        doc = self.env["cm.document"].create({
            "name": "Confidential", "category": "contract", "project_id": private.id,
            "file_data": self.v1_content, "file_name": "nda.pdf",
        })
        with self.assertRaises(AccessError):
            doc.with_user(self.qs).read(["name"])
