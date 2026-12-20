import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

// Every state has an icon and a word: colour is never the only signal.
const DAY_STATE = {
    approved: { icon: "fa-check", label: "Approved" },
    submitted: { icon: "fa-paper-plane", label: "Submitted" },
    draft: { icon: "fa-pencil", label: "Draft" },
    missing: { icon: "fa-times", label: "No log" },
    holiday: { icon: "fa-minus", label: "Saturday" },
    none: { icon: "fa-circle-o", label: "Not yet" },
};
const ALERT_ICON = { finding: "fa-shield", approval: "fa-check-square-o", missing: "fa-calendar-times-o", bill: "fa-money",
    stock: "fa-cubes", price: "fa-line-chart", delivery: "fa-truck", request: "fa-shopping-cart", budget: "fa-exclamation-circle", mismatch: "fa-balance-scale",
    revision: "fa-history", finance: "fa-calculator", retention: "fa-lock", idle: "fa-pause-circle", expiry: "fa-hourglass-half" };
const AGEING = [
    { key: "0-30", label: "0–30 days" },
    { key: "31-60", label: "31–60 days" },
    { key: "61-90", label: "61–90 days" },
    { key: "90+", label: "Over 90 days" },
];
const UNPAID = [["state", "in", ["submitted", "certified"]]];

/** Money the way Nepali site teams read it: lakh (L) and crore (Cr). */
export function formatNpr(value, symbol = "Rs") {
    const abs = Math.abs(value);
    if (abs >= 1e7) {
        return `${symbol} ${(value / 1e7).toFixed(2)} Cr`;
    }
    if (abs >= 1e5) {
        return `${symbol} ${(value / 1e5).toFixed(2)} L`;
    }
    return `${symbol} ${Math.round(value).toLocaleString("en-IN")}`;
}

export class ConstructionOverview extends Component {
    static template = "cm_dashboard.Overview";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null });
        this.dayState = DAY_STATE;
        this.alertIcon = ALERT_ICON;
        this.ageing = AGEING;
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("cm.dashboard", "get_overview", []);
    }

    money(value) {
        return formatNpr(value, this.state.data.currency.symbol);
    }

    barWidth(progress) {
        return `width: ${Math.min(Math.max(progress, 0), 100)}%`;
    }

    openList(name, resModel, domain = [], context = {}) {
        this.action.doAction({
            type: "ir.actions.act_window", name, res_model: resModel,
            views: [[false, "list"], [false, "form"]], domain, context,
        });
    }

    openRecord(resModel, resId) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: resModel, res_id: resId, views: [[false, "form"]] });
    }

    newRecord(resModel, context = {}) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: resModel, views: [[false, "form"]], context });
    }

    // Key figures
    openTodayLogs() {
        this.openList("Today's daily logs", "cm.site.log", [["date", "=", this.state.data.today]]);
    }
    openToApprove() {
        this.openList("Waiting for approval", "cm.site.log", [["state", "=", "submitted"]]);
    }
    openRevisions() {
        this.action.doAction("cm_dashboard.cm_revision_action", { additionalContext: { search_default_waiting: 1 } });
    }
    openDelays() {
        this.openList("Delays this week", "cm.site.log", [["delay_hours", ">", 0], ["date", ">=", this.state.data.week_start]]);
    }
    openFindings(risk) {
        const domain = [["state", "!=", "closed"]];
        if (risk) {
            domain.push(["risk", "=", risk]);
        }
        this.openList("Open findings", "cm.audit.finding", domain);
    }
    openOverdue() {
        this.openList("Overdue findings", "cm.audit.finding", [["is_overdue", "=", true]]);
    }
    openBills(row) {
        const domain = row ? [...UNPAID, ["partner_id", "=", row.partner_id || false]] : UNPAID;
        this.openList(row ? `Unpaid bills · ${row.name}` : "Unpaid bills", "cm.bill", domain);
    }

    // Project cards
    openProjectHome(card) {
        this.action.doAction({ type: "ir.actions.client", tag: "cm_dashboard.project_home", name: card.name,
            params: { project_id: card.id }, context: { active_id: card.id } });
    }
    openProjectLogs(card) {
        this.openList(`Daily logs · ${card.name}`, "cm.site.log", [["project_id", "=", card.id]], { default_project_id: card.id });
    }
    openProjectBoq(card) {
        this.openList(`BOQ · ${card.name}`, "cm.boq.item", [["project_id", "=", card.id]],
            { default_project_id: card.id, search_default_group_section: 1 });
    }
    openProjectFindings(card) {
        this.openList(`Findings · ${card.name}`, "cm.audit.finding", [["project_id", "=", card.id], ["state", "!=", "closed"]]);
    }
    openDay(card, day) {
        if (day.log_id) {
            this.openRecord("cm.site.log", day.log_id);
        } else if (day.state !== "holiday") {
            this.newRecord("cm.site.log", { default_project_id: card.id, default_date: day.date });
        }
    }

    openAttention(item) {
        if (item.kind === "missing") {
            this.newRecord("cm.site.log", { default_project_id: item.res_id });
        } else {
            this.openRecord(item.res_model, item.res_id);
        }
    }
}

registry.category("actions").add("cm_dashboard.overview", ConstructionOverview);
