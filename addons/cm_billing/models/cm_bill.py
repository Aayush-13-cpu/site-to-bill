from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from odoo.addons.cm_base.bikram_sambat import bs_date_field

from .cm_measurement import QTY

_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")
_WORKFLOW_FIELDS = {"state", "name", "submitted_by_id", "submitted_on", "certified_by_id", "certified_on",
                    "paid_on", "advance_available", "due_date"}
_TERMS = ("cm_retention_pct", "cm_advance_recovery_pct", "cm_tds_pct", "cm_vat_pct")
UNPAID = ("submitted", "certified")
AGEING = [("0-30", "0–30 days"), ("31-60", "31–60 days"), ("61-90", "61–90 days"), ("90+", "Over 90 days")]


def _bucket(days):
    return "0-30" if days <= 30 else "31-60" if days <= 60 else "61-90" if days <= 90 else "90+"


class CmBill(models.Model):
    _name = "cm.bill"
    _description = "Running Account Bill (RA / IPC)"
    _inherit = ["cm.draft.mixin", "mail.thread", "mail.activity.mixin", "cm.audit.mixin"]
    _order = "date desc, id desc"

    name = fields.Char(default="Draft", readonly=True, copy=False, tracking=True)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict", tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    date = fields.Date("Bill date", required=True, default=fields.Date.context_today)
    period_to = fields.Date("Work measured up to", required=True, default=fields.Date.context_today)
    date_bs = bs_date_field("date", "date_bs", "Bill date (BS)")
    period_to_bs = bs_date_field("period_to", "period_to_bs", "Measured up to (BS)")
    state = fields.Selection([("draft", "Draft"), ("submitted", "Submitted"), ("certified", "Certified"),
                              ("paid", "Paid")], default="draft", required=True, readonly=True, tracking=True, copy=False)
    line_ids = fields.One2many("cm.bill.line", "bill_id", "Bill lines", readonly=True, copy=False)
    measurement_ids = fields.One2many("cm.measurement", "bill_id", "Measurements billed", readonly=True)

    cm_retention_pct = fields.Float("Retention %", compute="_compute_terms", store=True, readonly=False, tracking=True)
    cm_advance_recovery_pct = fields.Float("Advance recovery %", compute="_compute_terms", store=True,
                                           readonly=False, tracking=True)
    cm_tds_pct = fields.Float("TDS %", compute="_compute_terms", store=True, readonly=False, tracking=True)
    cm_vat_pct = fields.Float("VAT %", compute="_compute_terms", store=True, readonly=False, tracking=True)
    advance_available = fields.Monetary("Advance left to recover", readonly=True, copy=False)

    previous_amount = fields.Monetary("Up to previous bill", compute="_compute_amounts", store=True)
    gross_amount = fields.Monetary("Work value this bill", compute="_compute_amounts", store=True)
    cumulative_amount = fields.Monetary("Cumulative work value", compute="_compute_amounts", store=True)
    retention_amount = fields.Monetary("Retention", compute="_compute_amounts", store=True)
    advance_recovery_amount = fields.Monetary("Advance recovery", compute="_compute_amounts", store=True)
    vat_amount = fields.Monetary("VAT", compute="_compute_amounts", store=True)
    tds_amount = fields.Monetary("TDS", compute="_compute_amounts", store=True)
    net_payable = fields.Monetary("Net payable", compute="_compute_amounts", store=True, tracking=True)

    submitted_by_id = fields.Many2one("res.users", "Submitted by", readonly=True, copy=False)
    submitted_on = fields.Datetime(readonly=True, copy=False)
    certified_by_id = fields.Many2one("res.users", "Certified by", readonly=True, copy=False)
    certified_on = fields.Datetime(readonly=True, copy=False)
    paid_on = fields.Date("Payment received on", readonly=True, copy=False)
    payment_ref = fields.Char("Payment reference", tracking=True)

    # Receivables (A4): late client payment is a top cause of contractor cash crunch in Nepal.
    partner_id = fields.Many2one(related="project_id.partner_id", string="Client", store=True, index=True)
    due_date = fields.Date("Payment due", readonly=True, copy=False, tracking=True,
                           help="Submission date + the project's payment days, fixed when the bill is submitted.")
    due_date_bs = bs_date_field("due_date", "due_date_bs", "Payment due (BS)")
    days_outstanding = fields.Integer("Days outstanding", compute="_compute_ageing",
                                      help="Days since submission; for a paid bill, the days it took to get paid.")
    ageing = fields.Selection(AGEING, compute="_compute_ageing")
    is_overdue = fields.Boolean("Payment overdue", compute="_compute_ageing", search="_search_is_overdue")

    @api.depends("project_id")
    def _compute_terms(self):
        for bill in self:
            for term in _TERMS:
                bill[term] = bill.project_id[term]

    @api.depends("line_ids.current_amount", "line_ids.previous_amount", "advance_available", "currency_id", *_TERMS)
    def _compute_amounts(self):
        for bill in self:
            r = bill.currency_id.round if bill.currency_id else (lambda v: round(v, 2))
            gross = r(sum(bill.line_ids.mapped("current_amount")))
            previous = r(sum(bill.line_ids.mapped("previous_amount")))
            retention = r(gross * bill.cm_retention_pct / 100)
            advance = r(min(gross * bill.cm_advance_recovery_pct / 100, bill.advance_available))
            vat = r(gross * bill.cm_vat_pct / 100)
            tds = r(gross * bill.cm_tds_pct / 100)
            bill.update({
                "previous_amount": previous, "gross_amount": gross, "cumulative_amount": r(previous + gross),
                "retention_amount": retention, "advance_recovery_amount": advance, "vat_amount": vat,
                "tds_amount": tds, "net_payable": r(gross + vat - retention - advance - tds),
            })

    @api.depends("state", "submitted_on", "paid_on", "due_date")
    def _compute_ageing(self):
        today = fields.Date.context_today(self)
        for bill in self:
            start = bill.submitted_on and fields.Date.context_today(bill, bill.submitted_on)
            end = bill.paid_on if bill.state == "paid" else today
            days = max((end - start).days, 0) if start and end and bill.state != "draft" else 0
            unpaid = bill.state in UNPAID
            bill.days_outstanding = days
            bill.ageing = _bucket(days) if unpaid else False
            bill.is_overdue = bool(unpaid and bill.due_date and bill.due_date < today)

    def _search_is_overdue(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise UserError(_("Unsupported search on overdue bills."))
        overdue = ["&", ("due_date", "<", fields.Date.context_today(self)), ("state", "in", UNPAID)]
        return overdue if (operator == "=") == value else ["!", *overdue]

    @api.model
    def cm_receivables(self):
        """Unpaid net amounts per client by age, plus retention the client still holds. Read as the current user."""
        rows = {}
        for bill in self.search([("state", "in", (*UNPAID, "paid"))]):
            row = rows.setdefault(bill.partner_id.id, {
                "partner_id": bill.partner_id.id, "name": bill.partner_id.display_name or _("No client set"),
                "buckets": dict.fromkeys(dict(AGEING), 0.0), "total": 0.0, "overdue": 0.0, "retention": 0.0,
            })
            # shortcut: retention release is not recorded yet, so this is all retention withheld to date.
            row["retention"] += bill.retention_amount
            if bill.state in UNPAID:
                row["buckets"][bill.ageing] += bill.net_payable
                row["total"] += bill.net_payable
                row["overdue"] += bill.net_payable if bill.is_overdue else 0.0
        r = self.env.company.currency_id.round
        for row in rows.values():
            row.update(total=r(row["total"]), overdue=r(row["overdue"]), retention=r(row["retention"]),
                       buckets={k: r(v) for k, v in row["buckets"].items()})
        return sorted(rows.values(), key=lambda row: (-row["overdue"], -row["total"], row["name"]))

    @api.model
    def _cron_overdue_reminders(self):
        """Keep one open to-do per overdue bill, for the project manager (or whoever submitted it)."""
        todo = self.env.ref("mail.mail_activity_data_todo")
        today = fields.Date.context_today(self)
        for bill in self.search([("is_overdue", "=", True)]):
            if bill.activity_ids.filtered(lambda a: a.activity_type_id == todo):
                continue
            bill.activity_schedule(
                "mail.mail_activity_data_todo", date_deadline=today,
                summary=_("Payment overdue: %s", bill.name),
                note=_("Due on %(due)s (%(days)s days late). Follow up with %(client)s.", due=bill.due_date,
                       days=(today - bill.due_date).days, client=bill.partner_id.display_name or _("the client")),
                user_id=(bill.project_id.user_id or bill.submitted_by_id).id,
            )

    @api.depends("name", "project_id")
    def _compute_display_name(self):
        for bill in self:
            bill.display_name = f"{bill.name} · {bill.project_id.name or ''}"

    # Locks -----------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any((_WORKFLOW_FIELDS - {"state", "name"}) & set(vals) or
                                   vals.get("state", "draft") != "draft" for vals in vals_list):
            raise UserError(_("A new bill always starts as a draft."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if "project_id" in vals and any(b.project_id.id != vals["project_id"] for b in self):
                raise UserError(_("A bill cannot be moved to another project."))
            keys = {k for k in vals if not k.startswith(_ALWAYS_WRITABLE)}
            if keys & _WORKFLOW_FIELDS:
                raise UserError(_("Use the bill's buttons to change its status."))
            for bill in self.filtered(lambda b: b.state != "draft"):
                if keys - ({"payment_ref"} if bill.state == "certified" else set()):
                    raise UserError(_("Bill %s is no longer a draft and cannot be changed.", bill.name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(b.state != "draft" for b in self):
            raise UserError(_("Only draft bills can be deleted."))

    def _require_group(self, xmlid):
        if not self.env.su and not self.env.user.has_group(xmlid):
            raise AccessError(_("Your role is not allowed to do this on bills."))

    # Workflow --------------------------------------------------------------
    def action_compute(self):
        self._require_group("cm_base.group_qs")
        for bill in self:
            if bill.state != "draft":
                raise UserError(_("Only draft bills can be recalculated."))
            bill._cm_fill_lines()

    def _cm_fill_lines(self):
        """(Re)build the lines from approved, unbilled contract measurements. Returns those measurements."""
        self.ensure_one()
        measurements = self.env["cm.measurement"].sudo().search([
            ("project_id", "=", self.project_id.id), ("state", "=", "approved"), ("bill_id", "=", False),
            ("date", "<=", self.period_to),
            "|", ("boq_item_id.is_extra", "=", False), ("boq_item_id.cm_variation_approved", "=", True),  # no billing before approval
        ])
        previous_bills = self.sudo().search([("project_id", "=", self.project_id.id), ("state", "!=", "draft"),
                                             ("id", "!=", self.id)])
        previous_lines = previous_bills.line_ids
        items = (measurements.boq_item_id | previous_lines.boq_item_id).sorted(lambda i: (i.sequence, i.id))
        lines = []
        for item in items:
            mine = measurements.filtered(lambda m: m.boq_item_id == item)
            before = previous_lines.filtered(lambda line: line.boq_item_id == item)
            refs = sorted({" p.".join(filter(None, [m.mb_no, m.mb_page])) for m in mine} - {""})
            lines.append({
                "boq_item_id": item.id, "rate": item.rate, "boq_qty": item.quantity, "mb_refs": ", ".join(refs),
                "previous_qty": sum(before.mapped("current_qty")), "previous_amount": sum(before.mapped("current_amount")),
                "current_qty": sum(mine.mapped("quantity")),
            })
        recovered = sum(previous_bills.mapped("advance_recovery_amount"))
        self.sudo().write({
            "line_ids": [(5, 0, 0)] + [(0, 0, vals) for vals in lines],
            "advance_available": max(self.project_id.cm_advance_amount - recovered, 0.0),
        })
        return measurements

    def action_submit(self):
        self._require_group("cm_base.group_qs")
        for bill in self:
            if bill.state != "draft":
                raise UserError(_("Only draft bills can be submitted."))
            if not bill.project_id.cm_billing_terms_confirmed:
                raise UserError(_("Confirm the project's billing terms (retention, advance, TDS, VAT, payment days) "
                                  "before submitting a bill."))
            measurements = bill._cm_fill_lines()
            if not any(line.current_qty > 0 for line in bill.line_ids):
                raise UserError(_("Nothing new to bill: no approved, unbilled measurements up to %s.", bill.period_to))
            over = bill.line_ids.filtered(lambda line: float_compare(line.cumulative_qty, line.boq_qty, precision_digits=3) > 0)
            if over:
                raise UserError(_("Cumulative quantity exceeds the BOQ for %s. Raise a variation before billing it.",
                                  ", ".join(f"{line.code} ({line.cumulative_qty:.3f} > {line.boq_qty:.3f} {line.unit})"
                                            for line in over)))
            # Lock the rows: two people submitting at once can never bill the same measurement twice.
            self.env.cr.execute("SELECT id FROM cm_measurement WHERE id IN %s AND bill_id IS NULL FOR UPDATE",
                                [tuple(measurements.ids)])
            if {row[0] for row in self.env.cr.fetchall()} != set(measurements.ids):
                raise UserError(_("Some measurements were billed meanwhile. Recalculate this bill."))
            number = bill.sudo().search_count([("project_id", "=", bill.project_id.id), ("state", "!=", "draft")]) + 1
            measurements.sudo().write({"bill_id": bill.id})
            today = fields.Date.context_today(self)
            bill.sudo().write({"state": "submitted", "name": f"RA-{number:02d}", "submitted_by_id": self.env.uid,
                               "submitted_on": fields.Datetime.now(),
                               "due_date": today + timedelta(days=bill.project_id.cm_payment_days)})

    def action_reset_draft(self):
        self._require_group("cm_base.group_qs")
        if any(b.state != "submitted" for b in self):
            raise UserError(_("Only a submitted bill can be sent back. Certified bills are final."))
        self.sudo().measurement_ids.write({"bill_id": False})
        self.sudo().write({"state": "draft", "name": "Draft", "submitted_by_id": False, "submitted_on": False,
                           "due_date": False})

    def action_certify(self):
        self._require_group("cm_base.group_pm")
        if any(b.state != "submitted" for b in self):
            raise UserError(_("Only submitted bills can be certified."))
        self.sudo().write({"state": "certified", "certified_by_id": self.env.uid, "certified_on": fields.Datetime.now()})

    def action_mark_paid(self):
        self._require_group("cm_base.group_pm")
        if any(b.state != "certified" for b in self):
            raise UserError(_("Only certified bills can be marked as paid."))
        self.sudo().write({"state": "paid", "paid_on": fields.Date.context_today(self)})


class CmBillLine(models.Model):
    """Calculated from measurements only: nobody types quantities into a bill."""

    _name = "cm.bill.line"
    _description = "RA Bill Line"
    _inherit = ["cm.audit.mixin"]
    _order = "id"

    bill_id = fields.Many2one("cm.bill", required=True, index=True, ondelete="cascade")
    boq_item_id = fields.Many2one("cm.boq.item", "BOQ Item", required=True, ondelete="restrict")
    code = fields.Char(related="boq_item_id.code")
    name = fields.Text(related="boq_item_id.name")
    unit = fields.Char(related="boq_item_id.unit")
    currency_id = fields.Many2one(related="bill_id.currency_id")
    rate = fields.Monetary()
    boq_qty = fields.Float("BOQ qty", digits=QTY)
    previous_qty = fields.Float("Previous qty", digits=QTY)
    current_qty = fields.Float("This bill qty", digits=QTY)
    cumulative_qty = fields.Float("Cumulative qty", digits=QTY, compute="_compute_totals", store=True)
    previous_amount = fields.Monetary("Previous amount")
    current_amount = fields.Monetary("This bill amount", compute="_compute_totals", store=True)
    cumulative_amount = fields.Monetary("Cumulative amount", compute="_compute_totals", store=True)
    mb_refs = fields.Char("MB references")

    @api.depends("previous_qty", "current_qty", "rate", "previous_amount", "currency_id")
    def _compute_totals(self):
        for line in self:
            r = line.currency_id.round if line.currency_id else (lambda v: round(v, 2))
            line.cumulative_qty = line.previous_qty + line.current_qty
            line.current_amount = r(line.current_qty * line.rate)
            line.cumulative_amount = r(line.previous_amount + line.current_amount)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise UserError(_("Bill lines are calculated from approved measurements. Recalculate the bill instead."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            raise UserError(_("Bill lines are calculated from approved measurements. Recalculate the bill instead."))
        return super().write(vals)

    def unlink(self):
        if not self.env.su:
            raise UserError(_("Bill lines are calculated from approved measurements. Recalculate the bill instead."))
        return super().unlink()
