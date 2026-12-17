from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_compare, float_round

from odoo.addons.cm_base.bikram_sambat import bs_date_field
from odoo.addons.cm_boq.models.cm_masters import check_unit_compatible

_WORKFLOW = {"state", "approved_by_id", "approved_on", "reject_reason"}
_ALWAYS_WRITABLE = ("message_", "activity_", "website_message")


class CmRequisition(models.Model):
    """Material request by work item (M04-01..03). Approval routes each line; nothing is bought or issued by itself."""

    _name = "cm.requisition"
    _description = "Material Request"
    _inherit = ["mail.thread", "mail.activity.mixin", "cm.audit.mixin"]
    _order = "needed_by, id desc"

    name = fields.Char(default="New", readonly=True, copy=False)
    client_uuid = fields.Char(copy=False, index=True)
    project_id = fields.Many2one("project.project", required=True, index=True, ondelete="restrict", tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    boq_item_id = fields.Many2one("cm.boq.item", "For work item", required=True, ondelete="restrict", tracking=True,
                                  domain="[('project_id', '=', project_id)]")
    cost_code_id = fields.Many2one(related="boq_item_id.cost_code_id")
    kind = fields.Selection([("purchase", "Material request"), ("issue", "Issue request")], default="purchase", required=True)
    needed_by = fields.Date(required=True, tracking=True)
    needed_by_bs = bs_date_field("needed_by", "needed_by_bs", "Needed by (BS)")
    priority = fields.Selection([("normal", "Normal"), ("urgent", "Urgent")], default="normal", required=True, tracking=True)
    note = fields.Char("Note for approver")
    state = fields.Selection([("draft", "Draft"), ("submitted", "Waiting for approval"), ("approved", "Approved"),
                              ("rejected", "Rejected"), ("done", "Done")], default="draft", readonly=True, copy=False, tracking=True)
    requested_by_id = fields.Many2one("res.users", default=lambda self: self.env.user, readonly=True)
    approved_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    approved_on = fields.Datetime(readonly=True, copy=False)
    reject_reason = fields.Char(readonly=True, copy=False, tracking=True)
    line_ids = fields.One2many("cm.requisition.line", "requisition_id", "Items")
    order_ids = fields.One2many("purchase.order", "cm_requisition_id", "Quotes and orders")
    order_count = fields.Integer(compute="_compute_order_count")
    estimated_cost = fields.Monetary(compute="_compute_budget", help="At the latest purchase price, where one exists.")
    budget_left = fields.Monetary(compute="_compute_budget")
    budget_known = fields.Boolean(compute="_compute_budget")

    _unique_client_uuid = models.Constraint("UNIQUE(client_uuid)", "This request was already synced.")

    @api.depends("order_ids")
    def _compute_order_count(self):
        for req in self:
            req.order_count = len(req.order_ids)

    @api.depends("boq_item_id", "line_ids.quantity", "line_ids.product_id")
    def _compute_budget(self):
        for req in self:
            left = req.boq_item_id._cm_budget_left()
            req.budget_known = left is not None
            req.budget_left = left or 0.0
            req.estimated_cost = sum(line.estimated_cost for line in req.line_ids)

    @api.constrains("project_id", "boq_item_id")
    def _check_project(self):
        if any(req.boq_item_id.project_id != req.project_id for req in self):
            raise ValidationError(_("The work item belongs to another project."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(vals.get("state", "draft") != "draft" or set(vals) & (_WORKFLOW - {"state"}) for vals in vals_list):
            raise UserError(_("A new request always starts as a draft."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            keys = {k for k in vals if not k.startswith(_ALWAYS_WRITABLE)}
            if keys & _WORKFLOW:
                raise UserError(_("Use the buttons to change the status."))
            if keys and any(req.state not in ("draft", "rejected") for req in self):
                raise UserError(_("Request %s was already sent and can no longer be changed.", self[:1].name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(req.state != "draft" for req in self):
            raise UserError(_("Only draft requests can be deleted."))

    # Workflow --------------------------------------------------------------
    def action_submit(self):
        for req in self:
            if req.state not in ("draft", "rejected"):
                raise UserError(_("Only a draft request can be sent for approval."))
            if not req.line_ids:
                raise UserError(_("Add at least one item."))
            req.check_access("write")
            req.line_ids._cm_route()
            name = req.name if req.name != "New" else self.env["ir.sequence"].sudo().next_by_code("cm.requisition")
            # sudo: status changes go through here only; the role was checked above.
            req.sudo().write({"state": "submitted", "name": name, "reject_reason": False})

    def _require_manager(self):
        # No amount limits are configured (PROGRESS.md Q1), so every request needs the manager.
        if not self.env.su and not self.env.user.has_group("cm_base.group_pm"):
            raise AccessError(_("Only the project manager can approve this."))

    def action_approve(self):
        self._require_manager()
        for req in self:
            if req.state != "submitted":
                raise UserError(_("%s is not waiting for approval.", req.name))
            req.line_ids._cm_route()  # stock may have changed since it was sent
            req.sudo().write({"state": "approved", "approved_by_id": self.env.uid, "approved_on": fields.Datetime.now()})
            crusher = req.line_ids.filtered(lambda line: line.qty_crusher > 0)
            if crusher:
                picking = self.env["cm.supply"].create_transfer(req, crusher)
                crusher.sudo().write({"picking_id": picking.id})

    def cm_reject(self, reason):
        self._require_manager()
        if not (reason or "").strip():
            raise UserError(_("Give a reason so the site knows what to change."))
        if any(req.state != "submitted" for req in self):
            raise UserError(_("Only a request waiting for approval can be rejected."))
        self.sudo().write({"state": "rejected", "reject_reason": reason.strip()})

    def action_reject(self):
        return self.env["cm.reason.wizard"]._cm_open(self, "cm_reject", _("Reject request"))

    def action_mark_done(self):
        if any(req.state != "approved" for req in self):
            raise UserError(_("Only an approved request can be closed."))
        self.sudo().write({"state": "done"})

    def action_new_quote(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Ask a vendor for a quote"), "res_model": "cm.rfq.wizard",
                "view_mode": "form", "target": "new", "context": {"default_requisition_id": self.id}}

    def action_open_orders(self):
        self.ensure_one()
        return {"type": "ir.actions.act_window", "name": _("Quotes for %s", self.name), "res_model": "purchase.order",
                "view_mode": "list,form", "domain": [("cm_requisition_id", "=", self.id)],
                "views": [(self.env.ref("cm_procurement.quote_compare_list").id, "list"), (False, "form")]}

    def cm_create_quote(self, vendor):
        """One RFQ per vendor for what still has to be bought."""
        self.ensure_one()
        if self.state != "approved":
            raise UserError(_("The request must be approved before asking for quotes."))
        lines = self.line_ids.filtered(lambda line: line.qty_purchase > 0)
        if not lines:
            raise UserError(_("Nothing to buy: every item comes from own stock."))
        if vendor in self.order_ids.filtered(lambda o: o.state != "cancel").partner_id:
            raise UserError(_("%s already has a quote for this request.", vendor.display_name))
        vals = {"partner_id": vendor.id, "cm_project_id": self.project_id.id, "cm_requisition_id": self.id,
                "company_id": self.company_id.id, "origin": self.name, "date_planned": self.needed_by,
                "order_line": [(0, 0, {"product_id": line.product_id.id, "product_qty": line.qty_purchase,
                                       "product_uom_id": line.product_id.uom_id.id, "date_planned": self.needed_by,
                                       "cm_boq_item_id": self.boq_item_id.id, "cm_requisition_line_id": line.id,
                                       "price_unit": 0.0}) for line in lines]}
        store = self.env["cm.supply"]._locations(self.project_id)[:1]
        if store.warehouse_id:
            vals["picking_type_id"] = store.warehouse_id.in_type_id.id
        return self.env["purchase.order"].create(vals)

    # Phone sync: action requisition.upsert (docs/api/sync.md) ---------------
    @api.model
    def _cm_sync_push(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
            raise UserError(_("Invalid request."))
        uuid = data.get("uuid")
        if not isinstance(uuid, str) or not 0 < len(uuid) <= 64:
            raise UserError(_("Invalid sync id."))
        req = self.search([("client_uuid", "=", uuid)], limit=1)
        if req and req.state not in ("draft", "rejected"):
            return {"id": req.id, "state": req.state, "name": req.name,
                    "error": _("%s was already sent for approval and can no longer be changed.", req.name)}
        try:
            vals = {"project_id": int(data["project_id"]), "boq_item_id": int(data["boq_item_id"]),
                    "needed_by": fields.Date.to_date(data["needed_by"]), "note": str(data.get("note") or "")[:500],
                    "kind": data.get("kind") or "purchase", "priority": data.get("priority") or "normal"}
            lines = [{"client_uuid": str(line["uuid"])[:64], "product_id": int(line["product_id"]),
                      "quantity": float(line["quantity"]), "uom_id": int(line.get("uom_id") or 0)} for line in data["lines"]]
        except (KeyError, TypeError, ValueError) as error:
            raise UserError(_("Invalid request: %s.", error)) from None
        for line in lines:
            line["uom_id"] = line["uom_id"] or self.env["product.product"].browse(line["product_id"]).uom_id.id
        if req:
            req.write(vals)
        else:
            req = self.create({**vals, "client_uuid": uuid})
        # The phone always sends the full list, so lines it no longer has were removed there.
        known = {line.client_uuid: line for line in req.line_ids}
        (req.line_ids - req.line_ids.browse([known[l["client_uuid"]].id for l in lines if l["client_uuid"] in known])).unlink()
        for line in lines:
            if line["client_uuid"] in known:
                known[line["client_uuid"]].write(line)
            else:
                self.env["cm.requisition.line"].create({**line, "requisition_id": req.id})
        result = {"id": req.id}
        if data.get("submit"):
            try:
                with self.env.cr.savepoint():
                    req.action_submit()
            except UserError as error:
                result["warning"] = error.args[0]
        return {**result, "state": req.state, "name": req.name}


class CmRequisitionLine(models.Model):
    _name = "cm.requisition.line"
    _description = "Material Request Line"
    _inherit = ["cm.audit.mixin"]

    requisition_id = fields.Many2one("cm.requisition", required=True, index=True, ondelete="cascade")
    project_id = fields.Many2one(related="requisition_id.project_id", store=True, index=True)
    client_uuid = fields.Char(copy=False, index=True)
    product_id = fields.Many2one("product.product", "Material", required=True, ondelete="restrict")
    quantity = fields.Float(digits="Product Unit", required=True)
    uom_id = fields.Many2one("uom.uom", "Unit", required=True, compute="_compute_uom_id", store=True, readonly=False,
                             precompute=True)
    on_site_qty = fields.Float("On site", digits="Product Unit", compute="_compute_on_site")
    # Routing, in the product's own unit, fixed when sent and refreshed on approval.
    qty_store = fields.Float("From site store", digits="Product Unit", readonly=True, copy=False)
    qty_crusher = fields.Float("From crusher", digits="Product Unit", readonly=True, copy=False)
    qty_purchase = fields.Float("To buy", digits="Product Unit", readonly=True, copy=False)
    route = fields.Selection([("store", "From store"), ("crusher", "From crusher"), ("purchase", "Needs PO"),
                              ("mixed", "Split")], readonly=True, copy=False)
    picking_id = fields.Many2one("stock.picking", "Transfer", readonly=True, copy=False)
    estimated_cost = fields.Monetary(compute="_compute_estimated_cost")
    currency_id = fields.Many2one(related="requisition_id.currency_id")

    _quantity_positive = models.Constraint("CHECK(quantity > 0)", "Quantity must be more than zero.")
    _unique_client_uuid = models.Constraint("UNIQUE(client_uuid)", "This request line was already synced.")
    _unique_product = models.Constraint("UNIQUE(requisition_id, product_id)", "This material is already in the request.")

    @api.depends("product_id")
    def _compute_uom_id(self):
        for line in self:
            line.uom_id = line.uom_id or line.product_id.uom_id

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        check_unit_compatible(self)

    def _compute_on_site(self):
        for line in self:
            line.on_site_qty = self.env["cm.supply"].stock(line.product_id, line.project_id).get(line.product_id.id, 0.0)

    @api.depends("product_id", "quantity", "uom_id")
    def _compute_estimated_cost(self):
        for line in self:
            latest = line.product_id._cm_price_stats()["latest"]
            line.estimated_cost = (latest or 0.0) * line._cm_stock_qty()

    def _cm_stock_qty(self):
        self.ensure_one()
        return self.uom_id._compute_quantity(self.quantity, self.product_id.uom_id) if self.uom_id else self.quantity

    def write(self, vals):
        if not self.env.su and any(line.requisition_id.state not in ("draft", "rejected") for line in self):
            raise UserError(_("This request was already sent and can no longer be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_drafts(self):
        if any(line.requisition_id.state not in ("draft", "rejected") for line in self):
            raise UserError(_("This request was already sent and can no longer be changed."))

    def _cm_route(self):
        """Own stock first: site store (issue requests only), then crusher, then purchase (M04-03)."""
        supply = self.env["cm.supply"]
        crusher = supply.stock(self.product_id)
        for line in self:
            rounding = line.product_id.uom_id.rounding
            need = line._cm_stock_qty()
            store = 0.0
            if line.requisition_id.kind == "issue":
                store = min(max(supply.stock(line.product_id, line.project_id)[line.product_id.id], 0.0), need)
            own = min(max(crusher[line.product_id.id], 0.0), need - store)
            parts = {"store": store, "crusher": own, "purchase": float_round(need - store - own, precision_rounding=rounding)}
            used = [k for k, qty in parts.items() if float_compare(qty, 0.0, precision_rounding=rounding) > 0]
            # sudo: routing is the system's decision, not editable by the requester.
            line.sudo().write({"qty_store": store, "qty_crusher": own, "qty_purchase": max(parts["purchase"], 0.0),
                               "route": used[0] if len(used) == 1 else "mixed"})
