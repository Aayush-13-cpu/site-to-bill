import re

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path


@tagged("post_install", "-at_install")
class TestPageTable(TransactionCase):
    def test_strip_fields_are_real(self):
        """Every state and money field named in pages.js exists, is stored (it is grouped and summed) and has the right type."""
        with open(file_path("cm_theme/static/src/pages/pages.js")) as f:
            rows = re.findall(r'"([a-z_.]+)": \["[^"]+", "([a-z_]*)", "([a-z_]*)"\]', f.read())
        self.assertGreater(len(rows), 40)
        for model, state, amount in rows:
            if model not in self.env:  # addon not installed
                continue
            fields = self.env[model]._fields
            for name, ftype in ((state, "selection"), (amount, "monetary")):
                if name:
                    with self.subTest(model=model, field=name):
                        self.assertIn(name, fields)
                        self.assertEqual(fields[name].type, ftype)
                        self.assertTrue(fields[name].store)

    def test_plain_empty_state(self):
        """A construction list without its own help says what to do instead of mail's "Create new document"."""
        name = next(n for n, m in self.env.registry.items() if n.startswith("cm.") and issubclass(m, self.env.registry["mail.thread"]) and not m._abstract)
        help_html = self.env[name].get_empty_list_help("")
        self.assertIn("Nothing here yet.", help_html)
        self.assertNotIn("Create new", help_html)
        self.assertIn("Own help", self.env[name].get_empty_list_help("<p>Own help</p>"))
