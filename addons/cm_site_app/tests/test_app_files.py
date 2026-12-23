import json

from odoo.tests import HttpCase, new_test_user, tagged

APP = "/cm_site_app/static/app/"


@tagged("post_install", "-at_install")
class TestAppFiles(HttpCase):
    """What a phone downloads on its first visit to work offline."""

    def test_short_address_and_its_worker(self):
        self.assertTrue(self.url_open("/site").url.endswith(APP + "index.html"))
        worker = self.url_open("/site-sw.js")
        self.assertEqual(worker.status_code, 200)
        self.assertIn("text/javascript", worker.headers["Content-Type"])
        self.assertIn(APP + "index.html", worker.text)

    def test_every_listed_file_is_served(self):
        files = json.loads(self.url_open(APP + "assets.json").text)
        names = {n for f in files.values() for n in [f["file"], *f.get("css", []), *f.get("assets", [])]}
        self.assertTrue(any(n.endswith(".js") for n in names) and any(n.endswith(".css") for n in names))
        for name in names:
            self.assertEqual(self.url_open(APP + name).status_code, 200, name)

    def test_login_form_only_when_logged_out(self):
        form = self.url_open("/web/login?redirect=/site")
        self.assertIn('name="password"', form.text)
        self.assertEqual(form.headers["Cache-Control"], "no-store")
        new_test_user(self.env, "phone_login", groups="cm_base.group_munshi")
        self.authenticate("phone_login", "phone_login")
        self.assertTrue(self.url_open("/web/login?redirect=/site").url.endswith(APP + "index.html"))
        plain = self.url_open("/web/login", allow_redirects=False)
        self.assertEqual((plain.status_code, plain.headers["Location"].endswith("/odoo")), (303, True))

    def test_only_management_opens_the_office(self):
        office = ("/", "/odoo", "/web", "/odoo/action-project.open_view_project_all", "/odoo/settings", "/my")
        for role in ("cm_base.group_munshi", "cm_base.group_storekeeper", "cm_base.group_site_engineer", "cm_base.group_crusher",
                     "cm_base.group_qs", "cm_base.group_pm"):
            login = role.split("_")[-1] + "_gate"
            new_test_user(self.env, login, groups=role)
            self.authenticate(login, login)
            for path in office:
                self.assertTrue(self.url_open(path).url.endswith(APP + "index.html"), f"{role} {path}")
        new_test_user(self.env, "owner_gate", groups="cm_base.group_management")
        self.authenticate("owner_gate", "owner_gate")
        self.assertIn("/odoo", self.url_open("/odoo").url)
