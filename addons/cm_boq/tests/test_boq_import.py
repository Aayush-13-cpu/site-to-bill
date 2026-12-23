import base64
import csv
import io
import subprocess

import cv2
import numpy as np
import openpyxl
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

from odoo.exceptions import UserError
from odoo.tests import new_test_user
from odoo.tests.common import TransactionCase

from .. import boq_reader

HEAD = ["S.n", "Item Name & Description", "Quantity", "Unit", "Rate", "Amount", "Remarks"]
ROWS = [
    ["1", "Providing and laying of a geotextile filter as per Drawing [SS/SP- 2404]", "490.00", "Sqm", "100.00", "49,000.00", ""],
    ["2", "Providing and laying granular sub-base on prepared surface", "5010.19", "Cum", "700.00", "35,07,133.00", ""],
    ["3", "Providing and applying prime coat with Hot Bitumen", "23651.27", "Lit", "115.00", "27,19,896.05", ""],
    ["4", "HYSD bar reinforcement complete as per drawing", "39.10", "MT", "1,10,000.00", "43,01,000.00", ""],
    ["5", "Unskilled Labour", "50.00", "Md", "500.00", "25,000.00", ""],
]
TOTAL = ["", "Total With PS", "", "", "", "1,06,02,029.05", ""]


def make_pdf(*pages):
    style, out, story = getSampleStyleSheet()["Normal"], io.BytesIO(), []
    for rows in pages:
        table = Table([[Paragraph(c.replace("&", "&amp;"), style) if i == 1 else c for i, c in enumerate(r)] for r in rows],
                      colWidths=[30, 210, 60, 35, 65, 80, 50])
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, (0, 0, 0))]))
        story += [table, PageBreak()]
    SimpleDocTemplate(out, pagesize=A4, leftMargin=20, rightMargin=20).build(story)
    return out.getvalue()


def scan(pdf):
    """The first page as a photo: no text in it, and a little crooked."""
    png = subprocess.run(["pdftoppm", "-r", "250", "-gray", "-png", "-l", "1", "-singlefile", "-"], input=pdf, capture_output=True, check=True).stdout
    page = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    h, w = page.shape
    turned = cv2.warpAffine(page, cv2.getRotationMatrix2D((w / 2, h / 2), 0.6, 1), (w, h), borderValue=255)
    return cv2.imencode(".png", (turned * 0.8 + 20).astype(np.uint8))[1].tobytes()


class TestBoqImport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create({"name": "Gulmi Road"})
        cls.qs = new_test_user(cls.env, "boq_reader_qs", groups="cm_base.group_qs")
        cls.project.message_subscribe(cls.qs.partner_id.ids)

    def upload(self, data, project=None):
        rec = self.env["cm.boq.import"].with_user(self.qs).create(
            {"project_id": (project or self.project).id, "file": base64.b64encode(data), "file_name": "boq.pdf"})
        rec.action_read()
        return rec

    def test_numbers(self):
        for text, value in (("1,30,69,800.00", 13069800), ("25.000.00", 25000), ("Rs. 500", 500), ("५०.२५", 50.25), ("ten", None), ("", None)):
            self.assertEqual(boq_reader.number(text), value, text)

    def test_readings_that_agree_are_chosen(self):
        values, problem = boq_reader.settle({"quantity": ["39.10"], "rate": ["1,18,000.00", "1,10,000.00"], "amount": ["43,01,000.00"]})
        self.assertEqual((values["rate"], problem), (110000, ""))
        values, problem = boq_reader.settle({"quantity": ["490.00"], "rate": ["590.00"], "amount": ["49,000.00"]})
        self.assertEqual(values["rate"], 100)
        self.assertTrue(problem)  # worked out, so a person must look at it

    def test_clean_pdf(self):
        rec = self.upload(make_pdf([HEAD, *ROWS[:3]], [*ROWS[3:], TOTAL]))  # the second page has no heading row
        self.assertEqual((rec.state, rec.message, rec.problem_count), ("review", "", 0))
        self.assertFalse(self.env["cm.boq.item"].search([("project_id", "=", self.project.id)]))  # nothing before a person saves
        rec.action_load()
        items = self.env["cm.boq.item"].search([("project_id", "=", self.project.id)])
        self.assertEqual(items.mapped("code"), ["1", "2", "3", "4", "5"])
        self.assertEqual(items.mapped("quantity"), [490, 5010.19, 23651.27, 39.1, 50])
        self.assertAlmostEqual(sum(items.mapped("amount")), 10602029.05, 2)
        self.assertTrue(all(items.mapped("uom_id")))
        self.assertTrue(items[0].name.endswith("[SS/SP- 2404]"))
        self.assertEqual(items.cost_code_id.mapped("code"), ["1", "2", "3", "4", "5"])
        self.assertEqual(self.env["cm.location"].search([("project_id", "=", self.project.id)]).name, "Gulmi Road")
        # the same file again changes nothing
        items[0].rate = 120
        self.upload(make_pdf([HEAD, *ROWS, TOTAL])).action_load()
        self.assertEqual(self.env["cm.boq.item"].search_count([("project_id", "=", self.project.id)]), 5)
        self.assertEqual(items[0].rate, 120)

    def test_crooked_scan(self):
        rec = self.upload(scan(make_pdf([HEAD, *ROWS, TOTAL])))
        self.assertEqual(rec.line_ids.mapped("code"), ["1", "2", "3", "4", "5"])
        self.assertEqual([(line.quantity, line.rate) for line in rec.line_ids],
                         [(490, 100), (5010.19, 700), (23651.27, 115), (39.1, 110000), (50, 500)])
        self.assertIn("granular sub-base", rec.line_ids[1].name)

    def test_doubtful_lines_wait_for_a_person(self):
        bad = [*ROWS[:3], ["4", "Wrong amount", "10.00", "Cum", "50.00", "900.00", ""], ["6", "Odd unit", "2.00", "Trolley", "10.00", "20.00", ""]]
        rec = self.upload(make_pdf([HEAD, *bad, TOTAL]))
        self.assertEqual((rec.state, rec.problem_count), ("review", 2))
        self.assertIn("5", rec.message)  # item 5 is missing
        with self.assertRaises(UserError):
            rec.action_load()
        self.assertFalse(self.env["cm.boq.item"].search([("project_id", "=", self.project.id)]))
        rec.line_ids[3].rate = 90
        rec.line_ids[4].checked = True
        rec.action_load()
        items = self.env["cm.boq.item"].search([("project_id", "=", self.project.id)])
        self.assertEqual(items[-1].uom_id.name, "Trolley")  # the unit was created
        with self.assertRaises(UserError):
            rec.line_ids[0].rate = 1

    def test_edit_add_delete_and_reorder_before_saving(self):
        rec = self.upload(make_pdf([HEAD, *ROWS, TOTAL]))
        rec.write({"line_ids": [
            (1, rec.line_ids[0].id, {"name": "Geotextile, changed", "quantity": 500}),
            (2, rec.line_ids[4].id),
            (0, 0, {"code": "6", "name": "Signboard", "unit": "No", "quantity": 2, "rate": 5000, "sequence": 0}),
        ]})
        changed = rec.line_ids.filtered(lambda line: line.code == "1")
        self.assertEqual(rec.line_ids.filtered("problem"), changed)  # differs from the file, so it asks once
        changed.checked = True
        rec.action_load()
        items = self.env["cm.boq.item"].search([("project_id", "=", self.project.id)])
        self.assertEqual(items.mapped("code"), ["6", "1", "2", "3", "4"])
        self.assertEqual((items[1].name, items[1].quantity), ("Geotextile, changed", 500))

    def test_sections_and_sub_items(self):
        rec = self.upload(make_pdf([HEAD, ["5", "Earthwork", "", "", "", "", ""], ["a", "Soil", "2.00", "Cum", "10.00", "20.00", ""],
                                    ["b", "Rock", "1.00", "Cum", "30.00", "30.00", ""], ["", "Total", "", "", "", "50.00", ""]]))
        self.assertEqual(rec.line_ids.mapped("code"), ["5.a", "5.b"])
        self.assertEqual(set(rec.line_ids.mapped("section")), {"Earthwork"})

    def test_long_file_continues_in_the_background(self):
        rec = self.env["cm.boq.import"].with_user(self.qs).create(
            {"project_id": self.project.id, "file": base64.b64encode(make_pdf([HEAD, *ROWS[:3]], [*ROWS[3:], TOTAL])), "file_name": "boq.pdf"})
        self.patch(self.env.registry["cm.boq.import"], "_cm_read_next", lambda rec, data: None)
        from odoo.addons.cm_boq.models import cm_boq_import
        self.patch(cm_boq_import, "REQUEST_SECONDS", 0)
        rec.action_read()
        self.assertEqual((rec.state, rec.page_count, rec.pages_read), ("reading", 2, 0))

    def test_excel_and_csv(self):
        book = openpyxl.Workbook()
        book.active.append(["Department of Roads"])
        for row in (HEAD, ["1", "2", "3", "4", "5", "6", "7"], *ROWS, TOTAL):
            book.active.append([float(c.replace(",", "")) if i in (2, 4, 5) and c.replace(",", "").replace(".", "").isdigit() else c for i, c in enumerate(row)])
        out = io.BytesIO()
        book.save(out)
        text = io.StringIO()
        csv.writer(text).writerows([HEAD, *ROWS, TOTAL])
        for name, data in (("Excel", out.getvalue()), ("CSV", text.getvalue().encode("utf-8-sig"))):
            project = self.env["project.project"].create({"name": name, "message_partner_ids": [(4, self.qs.partner_id.id)]})
            rec = self.upload(data, project)
            self.assertEqual((name, rec.state, rec.message, rec.problem_count), (name, "review", "", 0))
            rec.action_load()
            items = self.env["cm.boq.item"].search([("project_id", "=", project.id)])
            self.assertEqual((len(items), round(sum(items.mapped("amount")), 2)), (5, 10602029.05))

    def test_unreadable_files(self):
        with self.assertRaises(UserError):
            self.upload(b"%PDF-1.4 broken")
        with self.assertRaises(UserError):
            self.upload(b"PK broken")
        self.assertEqual(self.upload(b"not a table").state, "failed")
        rec = self.upload(make_pdf([["Just", "a", "letter", "", "", "", ""]]))
        self.assertEqual(rec.state, "failed")
