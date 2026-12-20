import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { formatNpr } from "./overview";

const RISK = { high: "cm_high", medium: "cm_medium", low: "" };

class CmScreen extends Component {
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, filter: "all", type: "", project: "" });
        onWillStart(() => this.load());
    }

    money(value) {
        return value === null || value === undefined ? "–" : formatNpr(value, this.state.data.currency.symbol);
    }

    open(resModel, resId, context = {}) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: resModel, res_id: resId || undefined,
            views: [[false, "form"]], context });
    }

    openList(name, resModel, domain, context = {}) {
        this.action.doAction({ type: "ir.actions.act_window", name, res_model: resModel,
            views: [[false, "list"], [false, "form"]], domain, context });
    }
}

export class CmProjectHome extends CmScreen {
    static template = "cm_dashboard.ProjectHome";

    setup() {
        this.risk = RISK;
        super.setup();
    }

    get projectId() {
        // params on the first open; after a reload the router gives it back as active_id
        return this.props.action.params?.project_id || this.props.action.context?.active_id;
    }

    async load() {
        this.state.data = await this.orm.call("cm.dashboard", "get_project_home", [this.projectId]);
        this.env.config.setDisplayName?.(this.state.data.name); // the breadcrumb, also after a reload
    }

    get schedule() {
        const rows = this.state.data.schedule;
        return this.state.filter === "all" ? rows : rows.filter((r) => r.delayed === (this.state.filter === "delayed"));
    }

    count(filter) {
        const rows = this.state.data.schedule;
        return filter === "all" ? rows.length : rows.filter((r) => r.delayed === (filter === "delayed")).length;
    }

    newLog() {
        const d = this.state.data;
        if (d.today_log_id) {
            this.open("cm.site.log", d.today_log_id);
        } else {
            this.open("cm.site.log", false, { default_project_id: d.id });
        }
    }

    fix(item) {
        if (item.res_id) {
            this.open(item.res_model, item.res_id);
        } else {
            this.newLog();
        }
    }

    // figures open the records behind them
    openLogs(domain, name) {
        const d = this.state.data;
        this.openList(`${name} · ${d.name}`, "cm.site.log", [["project_id", "=", d.id], ...domain], { default_project_id: d.id });
    }
    openFindings() {
        const d = this.state.data;
        this.openList(`Findings · ${d.name}`, "cm.audit.finding", [["project_id", "=", d.id], ["state", "!=", "closed"]]);
    }
    openBills() {
        const d = this.state.data;
        this.openList(`Bills · ${d.name}`, "cm.bill", [["project_id", "=", d.id]], { default_project_id: d.id });
    }
    openBoq() {
        const d = this.state.data;
        this.openList(`BOQ · ${d.name}`, "cm.boq.item", [["project_id", "=", d.id]], { default_project_id: d.id });
    }
    openActivity(row) {
        this.open("cm.activity", row.id);
    }
}

export class CmInbox extends CmScreen {
    static template = "cm_dashboard.Inbox";

    async load() {
        this.state.data = await this.orm.call("cm.dashboard", "get_inbox", []);
    }

    get rows() {
        const { type, project } = this.state;
        return this.state.data.rows.filter((r) => (!type || r.type === type) && (!project || String(r.project_id) === project));
    }

    get types() {
        return [...new Set(this.state.data.rows.map((r) => r.type))].sort();
    }

    get projects() {
        const seen = new Map(this.state.data.rows.filter((r) => r.project_id).map((r) => [String(r.project_id), r.project]));
        return [...seen].sort((a, b) => a[1].localeCompare(b[1]));
    }

    count(type) {
        return this.state.data.rows.filter((r) => r.type === type).length;
    }
}

registry.category("actions").add("cm_dashboard.project_home", CmProjectHome);
registry.category("actions").add("cm_dashboard.inbox", CmInbox);
