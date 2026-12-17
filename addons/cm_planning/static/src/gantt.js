import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const DAY = 86400000;
const days = (a, b) => Math.round((new Date(b) - new Date(a)) / DAY);

/** Planned and actual bars per activity. The critical path has a word and an outline, not only a colour. */
export class CmGantt extends Component {
    static template = "cm_planning.Gantt";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ rows: [], today: "" });
        onWillStart(async () => {
            Object.assign(this.state, await this.orm.call("cm.activity", "cm_gantt", [this.props.action.params.project_id]));
            this.first = this.state.rows.reduce((min, r) => (r.start < min ? r.start : min), this.state.rows[0]?.start);
            const last = this.state.rows.reduce((max, r) => (r.end > max ? r.end : max), "");
            this.total = this.first ? days(this.first, last) + 1 : 1;
        });
    }
    bar(row, pct = 100) {
        const width = ((days(row.start, row.end) + 1) / this.total) * 100;
        return `left: ${(days(this.first, row.start) / this.total) * 100}%; width: ${(width * pct) / 100}%`;
    }
    get todayStyle() {
        const at = this.first ? days(this.first, this.state.today) : -1;
        return at >= 0 && at <= this.total ? `left: ${(at / this.total) * 100}%` : "display: none";
    }
    edit() {
        this.action.doAction("cm_planning.cm_activity_action", {
            additionalContext: { search_default_project_id: this.props.action.params.project_id } });
    }
}
registry.category("actions").add("cm_planning.gantt", CmGantt);
