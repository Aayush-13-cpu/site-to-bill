import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/** The crusher's own screen: what is in the yard, what was made and sent today, and the two daily jobs. */
export class CrusherHome extends Component {
    static template = "cm_crusher.Home";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null });
        onWillStart(async () => {
            this.state.data = await this.orm.call("cm.location", "cm_crusher_home", []);
        });
    }

    money(v) {
        return `${this.state.data.symbol} ${Math.round(v).toLocaleString("en-IN")}`;
    }

    record(resModel, crusher, extra = {}) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: resModel, views: [[false, "form"]],
            context: { default_location_id: crusher.id, ...extra } });
    }

    list(resModel, crusher, name, domain = []) {
        this.action.doAction({ type: "ir.actions.act_window", name: `${name} · ${crusher.name}`, res_model: resModel,
            views: [[false, "list"], [false, "form"]], domain: [["location_id", "=", crusher.id], ...domain],
            context: { default_location_id: crusher.id } });
    }

    open(crusher) {
        this.action.doAction("cm_crusher.action_cm_crusher", { props: { resId: crusher.id }, viewType: "form" });
    }

    addCrusher() {
        this.action.doAction("cm_crusher.action_cm_crusher", { viewType: "form" });
    }
}

registry.category("actions").add("cm_crusher.home", CrusherHome);
