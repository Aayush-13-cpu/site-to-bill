// Left sidebar for the office app (replaces the top menu bar from 992px up). Two modes, like the reference layout:
// company mode (our menus and the other apps) and project mode (one project's screens, already filtered).
import { Component, onWillStart, useState } from "@odoo/owl";
import { Domain } from "@web/core/domain";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { WebClient } from "@web/webclient/webclient";

const ROOT = "cm_base.menu_cm_root";
const KEY = "cm_sidebar";
const HOME = "cm_dashboard.project_home";

// Project screens: label, menu that must be visible to the user, field holding the project.
export const PROJECT_SCREENS = [
    ["Today", "cm_labour.menu_cm_today", "project_id"],
    ["BOQ", "cm_boq.menu_cm_boq", "project_id"],
    ["BOQ tree", "cm_planning.menu_cm_boq_tree", "project_id"],
    ["Schedule", "cm_planning.menu_cm_schedule", "project_id"],
    ["Daily logs", "cm_dpr.menu_cm_site_log", "project_id"],
    ["Attendance", "cm_labour.menu_cm_attendance", "project_id"],
    ["Material requests", "cm_procurement.menu_cm_requisition", "project_id"],
    ["Purchase orders", "cm_procurement.menu_cm_orders", "cm_project_id"],
    ["Measurement book", "cm_billing.menu_cm_measurement", "project_id"],
    ["Bills", "cm_billing.menu_cm_bill", "project_id"],
    ["Documents", "cm_documents.menu_cm_document_root", "project_id"],
    ["Quality and safety", "cm_quality.menu_quality_tests", "project_id"],
    ["Findings", "cm_audit.menu_cm_audit_findings", "project_id"],
    ["Closeout", "cm_dashboard.menu_cm_closeout", "project_id"],
];

function load() {
    try {
        return JSON.parse(localStorage.getItem(KEY)) || {};
    } catch {
        return {};
    }
}

export class CmSidebar extends Component {
    static template = "cm_theme.Sidebar";
    static props = {};

    setup() {
        this.menus = useService("menu");
        this.action = useService("action");
        this.orm = useService("orm");
        const saved = load();
        this.state = useState({
            open: saved.open || {},
            collapsed: !!saved.collapsed,
            project: saved.project || null, // {id, name}
            screen: saved.screen || null, // menu id of the filtered project screen
            query: "",
            active: null,
            projects: [],
        });
        // the URL keeps only the plain action, so after a reload put the project filter back
        let restore = !!(this.state.project && this.state.screen);
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.active = this.currentActionId();
            if (restore) {
                restore = false;
                const s = this.screens.find((x) => x.menu.id === this.state.screen);
                if (s && s.menu.actionID === this.state.active) {
                    this.openScreen(s);
                }
            }
        });
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.render());
        onWillStart(async () => {
            this.state.projects = await this.orm.searchRead("project.project", [], ["name"], { limit: 12, order: "name" });
        });
        document.body.classList.add("cm_side_on");
        document.body.classList.toggle("cm_side_collapsed", this.state.collapsed);
    }

    save() {
        const { open, collapsed, project, screen } = this.state;
        localStorage.setItem(KEY, JSON.stringify({ open, collapsed, project, screen }));
    }

    currentActionId() {
        return this.action.currentController?.action.id || null;
    }

    byXmlid(xmlid) {
        return this.menus.getAll().find((m) => m.xmlid === xmlid);
    }

    // ---- company mode ----
    get root() {
        const m = this.byXmlid(ROOT);
        return m && this.menus.getMenuAsTree(m.id);
    }

    get otherApps() {
        const root = this.root;
        return this.menus.getApps().filter((a) => !root || a.id !== root.id).map((a) => this.menus.getMenuAsTree(a.id));
    }

    get matches() {
        const q = this.state.query.trim().toLowerCase();
        return this.menus.getAll().filter((m) => m.id !== "root" && m.actionID && m.name.toLowerCase().includes(q)).slice(0, 30);
    }

    appName(menu) {
        return menu.appID !== menu.id ? this.menus.getMenu(menu.appID)?.name : "";
    }

    isActive(menu) {
        return !!menu.actionID && menu.actionID === this.state.active;
    }

    toggle(menu) {
        this.state.open[menu.id] = !this.state.open[menu.id];
        this.save();
    }

    async openMenu(menu) {
        this.state.query = "";
        this.state.screen = null;
        this.save();
        await this.menus.selectMenu(menu);
    }

    collapse() {
        this.state.collapsed = !this.state.collapsed;
        document.body.classList.toggle("cm_side_collapsed", this.state.collapsed);
        this.save();
    }

    // ---- project mode ----
    enterProject(p) {
        this.state.project = { id: p.id, name: p.name };
        this.save();
        this.openOverview();
    }

    leaveProject() {
        this.state.project = null;
        this.state.screen = null;
        this.save();
    }

    get screens() {
        return PROJECT_SCREENS.map(([label, xmlid, field]) => ({ label, field, menu: this.byXmlid(xmlid) })).filter(
            (s) => s.menu && s.menu.actionID
        );
    }

    async openOverview() {
        const id = this.state.project.id;
        this.state.screen = null;
        this.save();
        this.state.active = "overview";
        if (registry.category("actions").contains(HOME)) {
            await this.action.doAction(
                { type: "ir.actions.client", tag: HOME, params: { project_id: id }, context: { default_project_id: id } },
                { clearBreadcrumbs: true }
            );
        } else {
            await this.action.doAction(
                { type: "ir.actions.act_window", res_model: "project.project", res_id: id, views: [[false, "form"]] },
                { clearBreadcrumbs: true }
            );
        }
        this.state.active = "overview";
    }

    async openScreen(s) {
        const id = this.state.project.id;
        const ctx = { default_project_id: id, ["default_" + s.field]: id };
        const action = await this.action.loadAction(s.menu.actionID, ctx);
        action.domain = Domain.and([action.domain || [], [[s.field, "=", id]]]).toString();
        action.display_name = `${action.display_name || action.name} · ${this.state.project.name}`;
        await this.action.doAction(action, { clearBreadcrumbs: true, additionalContext: ctx });
        this.menus.setCurrentMenu(s.menu);
        this.state.screen = s.menu.id;
        this.save();
        this.state.active = "p" + s.menu.id;
    }
}

WebClient.components = { ...WebClient.components, CmSidebar };
