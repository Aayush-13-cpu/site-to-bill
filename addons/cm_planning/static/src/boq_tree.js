import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const num = (value, digits = 2) =>
    (value || 0).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** BOQ as a tree: sections > items, with subtotals. Planned dates save as soon as they are picked. */
export class CmBoqTree extends Component {
    static template = "cm_planning.BoqTree";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.num = num;
        // saving: rows being saved; saved: last save time; error: last refusal from the server
        this.state = useState({ data: null, closed: {}, query: "", saving: 0, saved: null, error: "", rowError: {}, projects: [] });
        onWillStart(() => this.load());
    }

    get projectId() {
        // the sidebar passes it in the context; the project form or a link in params; after a reload, active_id
        const { context = {}, params = {} } = this.props.action;
        return params.project_id || context.default_project_id || context.active_id;
    }

    async load() {
        if (!this.projectId) {
            this.state.projects = await this.orm.searchRead("project.project", [], ["name"], { order: "name", limit: 80 });
            return;
        }
        this.state.data = await this.orm.call("cm.boq.item", "cm_boq_tree", [this.projectId]);
        this.env.config.setDisplayName?.(`BOQ tree · ${this.state.data.name}`);
    }

    pick(ev) {
        const id = parseInt(ev.target.value);
        if (id) {
            this.action.doAction({ type: "ir.actions.client", tag: "cm_planning.boq_tree", params: { project_id: id } });
        }
    }

    money(value) {
        return `${this.state.data.currency.symbol} ${num(value)}`;
    }

    get sections() {
        const q = this.state.query.trim().toLowerCase();
        if (!q) {
            return this.state.data.sections;
        }
        return this.state.data.sections
            .map((s) => ({ ...s, items: s.items.filter((i) => `${i.code} ${i.name}`.toLowerCase().includes(q)) }))
            .filter((s) => s.items.length);
    }

    get planned() {
        return this.state.data.sections.reduce((n, s) => n + s.items.filter((i) => i.start).length, 0);
    }

    get itemCount() {
        return this.state.data.sections.reduce((n, s) => n + s.items.length, 0);
    }

    isOpen(section) {
        return !!this.state.query.trim() || !this.state.closed[section.name];
    }

    toggle(section) {
        this.state.closed[section.name] = !this.state.closed[section.name];
    }

    setAll(open) {
        for (const s of this.state.data.sections) {
            this.state.closed[s.name] = !open;
        }
    }

    async save(item, field, ev) {
        const value = ev.target.value;
        const start = field === "start" ? value : item.not_before || item.start;
        const end = field === "end" ? value : item.end;
        delete this.state.rowError[item.id];
        this.state.error = "";
        this.state.saving++;
        try {
            await this.orm.call("cm.boq.item", "cm_plan_dates", [item.id, start || false, end || false]);
            // the schedule may move other activities too, so read every row again
            const fresh = await this.orm.call("cm.boq.item", "cm_boq_tree", [this.projectId]);
            this.state.data.sections = fresh.sections;
            this.state.saved = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        } catch (e) {
            const message = e.data?.message || e.message || "Not saved";
            this.state.rowError[item.id] = message;
            this.state.error = message;
            ev.target.value = item[field]; // show what is really stored
        } finally {
            this.state.saving--;
        }
    }

    openSchedule() {
        this.action.doAction("cm_planning.cm_activity_action", {
            additionalContext: { search_default_project_id: this.projectId, default_project_id: this.projectId },
        });
    }
}

registry.category("actions").add("cm_planning.boq_tree", CmBoqTree);
