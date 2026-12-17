import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

/** One table for every report. The server decides columns and rights; "Not available" is never shown as zero. */
export class CmReports extends Component {
    static template = "cm_finance.Reports";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ menu: [], report: null, from: "", to: "", loading: false });
        onWillStart(async () => {
            this.state.menu = await this.orm.call("cm.finance.report", "menu", []);
            await this.open(this.props.action.params?.report || "weekly");
        });
    }
    async open(name, from = null, to = null) {
        this.state.loading = true;
        const report = await this.orm.call("cm.finance.report", "run", [name, from, to]);
        Object.assign(this.state, { report, from: report.date_from, to: report.date_to, loading: false });
    }
    show(value, type) {
        if (value === null || value === undefined) {
            return "Not available";
        }
        if (type === "text") {
            return value || "";
        }
        const digits = type === "money" ? 0 : type === "pct" ? 1 : 2;
        const text = Number(value).toLocaleString("en-IN", { maximumFractionDigits: digits });
        return type === "pct" ? `${text}%` : text;
    }
    export() {
        const { columns, rows, total, name, date_to } = this.state.report;
        const cell = (v) => `"${String(v ?? "").replace(/^([=+\-@])(?![\d.])/, "'$1").replace(/"/g, '""')}"`; // a leading = must not run as a formula
        const lines = [columns.map((c) => cell(c.label)), ...rows.map((r) => columns.map((c) => cell(r[c.key])))];
        if (Object.keys(total).length) {
            lines.push(columns.map((c, i) => cell(i ? total[c.key] : "Total")));
        }
        const link = document.createElement("a");
        link.href = URL.createObjectURL(new Blob(["﻿" + lines.map((l) => l.join(",")).join("\r\n")], { type: "text/csv" }));
        link.download = `${name}-${date_to}.csv`;
        link.click();
        URL.revokeObjectURL(link.href);
    }
}
registry.category("actions").add("cm_finance.reports", CmReports);
