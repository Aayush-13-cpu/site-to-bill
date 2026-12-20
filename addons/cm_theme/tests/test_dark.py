from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestDarkMode(HttpCase):

    def test_cookie_picks_the_dark_stylesheet(self):
        self.authenticate("admin", "admin")
        self.assertNotIn("web.assets_web_dark", self.url_open("/odoo").text)
        self.opener.cookies.set("color_scheme", "dark")
        self.assertIn("web.assets_web_dark", self.url_open("/odoo").text)
