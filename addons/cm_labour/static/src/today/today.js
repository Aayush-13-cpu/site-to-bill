// Today: one project's day (attendance, materials used, the compiled daily log). All writes go through the
// normal ORM, so the daily log's lock and roles apply as in its form.
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const { DateTime } = luxon;
const TABS = [["attendance", "Attendance"], ["materials", "Materials used"], ["day", "Compiled day"]];

export class CmToday extends Component {
    static template = "cm_labour.Today";
    static props = { ...standardActionServiceProps };

    setup() {
        this.tabs = TABS;
        this.orm = useService("orm");
        this.action = useService("action");
        const ctx = this.props.action.context || {};
        const back = this.props.state || {}; // day and tab kept when coming back from the daily log form
        // from the project sidebar the project is given; from the menu the user picks it here
        const given = ctx.default_project_id || this.props.action.params?.project_id || ctx.active_id || null;
        this.pickable = !given;
        this.state = useState({
            data: null, projects: [], tab: back.tab || "attendance", busy: false,
            project: back.project || given,
            day: back.day || null,
        });
        useSetupAction({ getLocalState: () => ({ day: this.state.day, project: this.state.project, tab: this.state.tab }) });
        onWillStart(async () => {
            if (this.pickable) {
                this.state.projects = await this.orm.searchRead("project.project", [], ["name"], { order: "name" });
                this.state.project ||= this.state.projects[0]?.id || null;
            }
            await this.load();
        });
    }

    async load() {
        if (!this.state.project) {
            return;
        }
        this.state.data = await this.orm.call("cm.site.log", "cm_today", [this.state.project, this.state.day]);
        this.state.day = this.state.data.day;
    }

    // serialise taps; after any error show what the server now holds
    async run(fn) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await fn();
        } finally {
            this.state.busy = false;
            await this.load();
        }
    }

    shift(days) {
        this.state.day = DateTime.fromISO(this.state.day).plus({ days }).toISODate();
        this.load();
    }

    pickDay(ev) {
        if (ev.target.value) {
            this.state.day = ev.target.value;
            this.load();
        }
    }

    pickProject(ev) {
        this.state.project = Number(ev.target.value);
        this.load();
    }

    get absentIds() {
        return this.state.data.workers.filter((w) => !w.present).map((w) => w.employee_id);
    }

    mark(ids, present) {
        const d = this.state.data;
        return this.run(() => this.orm.call("cm.site.log", "cm_today_mark", [d.project.id, d.day, ids, present]));
    }

    bulk() {
        return this.mark(this.absentIds, true);
    }

    saveLine(row, field, value) {
        const vals = { [field]: field === "ot_hours" ? Number(value) || 0 : value };
        return this.run(() => this.orm.write("cm.site.log.labour", [row.line_id], vals));
    }

    saveRemarks(ev) {
        const d = this.state.data;
        if (ev.target.value !== d.remarks) {
            return this.run(() => this.orm.write("cm.site.log", [d.log_id], { remarks: ev.target.value }));
        }
    }

    submit() {
        return this.run(() => this.orm.call("cm.site.log", "action_submit", [this.state.data.log_id]));
    }

    openLog() {
        const d = this.state.data;
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "cm.site.log", res_id: d.log_id || undefined, views: [[false, "form"]],
            context: { default_project_id: d.project.id, default_date: d.day },
        });
    }

    count(tab) {
        const f = this.state.data.figures;
        return { attendance: f.present, materials: f.materials, day: f.work }[tab];
    }
}

registry.category("actions").add("cm_labour.today", CmToday);
