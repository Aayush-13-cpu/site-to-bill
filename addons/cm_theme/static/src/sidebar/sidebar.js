// Left sidebar for the office app (replaces the top menu bar from 992px up). Two modes, like the reference layout:
// company mode (our menus and the other apps) and project mode (one project's screens, already filtered).
import { Component, onWillStart, useState } from "@odoo/owl";
import { makeContext } from "@web/core/context";
import { Domain } from "@web/core/domain";
import { rpc, rpcBus } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
import { NavBar } from "@web/webclient/navbar/navbar";
import { WebClient } from "@web/webclient/webclient";

const ROOT = "cm_base.menu_cm_root";
const KEY = "cm_sidebar";
const HOME = "cm_dashboard.project_home";

// A project's screens, in the order the work happens: label, menu that must be visible to the user, field holding
// the project. A screen whose records belong to one project lives here and not in the company menu.
// Everything after "Set up" opens only once the project has its BOQ.
export const PROJECT_GROUPS = [
    ["Plan", [
        ["BOQ", "cm_boq.menu_cm_boq", "project_id"],
        ["BOQ tree", "cm_planning.menu_cm_boq_tree", "project_id"],
        ["Cost codes", "cm_boq.menu_cm_cost_code", "project_id"],
        ["Schedule", "cm_planning.menu_cm_schedule", "project_id"],
        ["Material plan", "cm_procurement.menu_cm_material_plan", "project_id"],
    ]],
    ["Contract", [
        ["Contracts", "cm_tender.menu_cm_contract", "project_id"],
        ["Variations", "cm_tender.menu_cm_variation", "project_id"],
        ["Extensions and claims", "cm_tender.menu_cm_claim", "project_id"],
        ["Delays", "cm_dpr.menu_cm_delay_register", "project_id"],
        ["EOT evidence pack", "cm_dpr.menu_cm_eot_pack", "project_id"],
    ]],
    ["Site", [
        ["Engineer assignments", "cm_dpr.menu_cm_site_assignment", "project_id"],
        ["Today", "cm_labour.menu_cm_today", "project_id"],
        ["Daily logs", "cm_dpr.menu_cm_site_log", "project_id"],
        ["Attendance", "cm_labour.menu_cm_attendance", "project_id"],
        ["Material requests", "cm_procurement.menu_cm_requisition", "project_id"],
        ["Purchase orders", "cm_procurement.menu_cm_orders", "cm_project_id"],
    ]],
    ["Equipment", [
        ["Machines", "cm_equipment.menu_cm_machines", "site_id.project_id"],
        ["Rental agreements", "cm_equipment.menu_cm_rentals", "equipment_id.site_id.project_id"],
        ["Transport trips", "cm_equipment.menu_cm_transport_trips", "project_id"],
    ]],
    ["Money", [
        ["Measurement book", "cm_billing.menu_cm_measurement", "project_id"],
        ["RA / IPC bills", "cm_billing.menu_cm_bill", "project_id"],
        ["Subcontracts", "cm_finance.menu_cm_subcontract", "project_id"],
        ["Site expenses", "cm_finance.menu_cm_expense", "project_id"],
        ["Wage entries", "cm_labour.menu_cm_wage_entries", "project_id"],
        ["Payroll", "cm_labour.menu_cm_payroll", "project_id"],
        ["Release retention", "cm_finance.menu_cm_retention", "project_id"],
        ["Cost ledger", "cm_ledger.menu_cm_cost_ledger", "cm_project_id"],
    ]],
    ["Records", [
        ["Documents", "cm_documents.menu_cm_document_root", "project_id"],
        ["Quality tests", "cm_quality.menu_quality_tests", "project_id"],
        ["Safety checklists", "cm_quality.menu_safety_checklists", "project_id"],
        ["Safety incidents", "cm_quality.menu_safety_incidents", "project_id"],
        ["Permits and licences", "cm_quality.menu_compliance_permits", "project_id"],
        ["Findings", "cm_audit.menu_cm_audit_findings", "project_id"],
        ["Closeout", "cm_dashboard.menu_cm_closeout", "project_id"],
    ]],
];
const SITE_LOCATIONS = ["Site locations", "cm_base.menu_cm_locations", "project_id"];
const UPLOAD_BOQ = ["Upload BOQ", "cm_boq.menu_cm_boq_import", "project_id"];

// Menus that only make sense inside one project: left out of the company menu. Payroll is run for the company too.
const SHARED = new Set(["cm_labour.menu_cm_payroll", "cm_equipment.menu_cm_machines", "cm_equipment.menu_cm_rentals"]);
const IN_PROJECT = new Set(
    [SITE_LOCATIONS, UPLOAD_BOQ, ...PROJECT_GROUPS.flatMap((g) => g[1])].map((s) => s[1]).filter((id) => !SHARED.has(id))
);
// The company menu, by what it is for. Anything not named here (a new module) lands under "More".
const COMPANY_SECTIONS = [
    [null, ["cm_dashboard.menu_cm_overview", "cm_dashboard.menu_cm_inbox"]],
    ["Business", ["cm_tender.menu_cm_contracts", "cm_ledger.menu_cm_finance"]],
    ["Resources", ["cm_procurement.menu_cm_procurement", "cm_equipment.menu_cm_equipment_root", "cm_labour.menu_cm_labour"]],
    ["Control", ["cm_audit.menu_cm_audit", "cm_dashboard.menu_cm_revisions"]],
    ["Settings", ["cm_base.menu_cm_config"]],
];
const NOT_LISTED = new Set(["cm_base.menu_cm_projects"]); // the Projects section already lists them
// BOQ work happens inside a project, so the top menu of small screens does not offer it either.
const BOQ_MENUS = new Set([UPLOAD_BOQ[1], "cm_boq.menu_cm_boq", "cm_planning.menu_cm_boq_tree", "cm_boq.menu_cm_cost_code"]);
patch(NavBar.prototype, {
    get currentAppSections() {
        return super.currentAppSections.filter((m) => !BOQ_MENUS.has(m.xmlid));
    },
});
const SAVES = new Set(["web_save", "action_load", "unlink", "name_create"]);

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
            section: saved.section || "Set up", // the one open section of a project
            query: "",
            active: null,
            setup: null, // res.company.cm_setup: what is set up so far
        });
        // the URL keeps only the plain action, so after a reload put the project filter back
        let restore = !!(this.state.project && this.state.screen);
        let firstPage = true;
        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => {
            this.state.active = this.currentActionId();
            if (firstPage) {
                firstPage = false;
                const company = this.byXmlid("cm_base.menu_cm_company");
                const [crusherHome] = this.crusherMenus;
                if (crusherHome && !window.location.pathname.includes("action-")) {
                    this.openMenu(crusherHome); // a crusher operator starts at the crusher
                } else if (this.stage === "company" && company) {
                    this.openMenu(company); // a new database starts at the company form
                }
            }
            if (restore) {
                restore = false;
                const s = this.screensOf([SITE_LOCATIONS, UPLOAD_BOQ, ...PROJECT_GROUPS.flatMap((g) => g[1])])
                    .find((x) => x.menu.id === this.state.screen);
                if (s && s.menu.actionID === this.state.active) {
                    this.openScreen(s);
                }
            }
        });
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.render());
        // the project dashboard can be opened from anywhere; the menu follows it (null = company dashboard)
        useBus(this.env.bus, "CM:PROJECT", ({ detail }) => this.follow(detail));
        // a saved company, project or BOQ can open the next step
        useBus(rpcBus, "RPC:RESPONSE", ({ detail }) => {
            if (!detail.error && SAVES.has(detail.data?.params?.method)) {
                this.loadSetup();
            }
        });
        onWillStart(() => this.loadSetup());
        document.body.classList.add("cm_side_on");
        document.body.classList.toggle("cm_side_collapsed", this.state.collapsed);
    }

    save() {
        const { open, collapsed, project, screen, section } = this.state;
        localStorage.setItem(KEY, JSON.stringify({ open, collapsed, project, screen, section }));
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

    async loadSetup() {
        this.state.setup = await this.orm.silent.call("res.company", "cm_setup", []);
        const p = this.state.project;
        if (p && !this.state.setup.projects.some((x) => x.id === p.id)) {
            this.leaveProject(); // deleted, archived or another database
        }
    }

    /** "company" (not set up yet), "project" (none yet) or "ready". */
    get stage() {
        const s = this.state.setup;
        return !s.company_ready ? "company" : !s.projects.length ? "project" : "ready";
    }

    get matches() {
        const q = this.state.query.trim().toLowerCase();
        return this.menus.getAll().filter((m) => m.id !== "root" && m.actionID && !IN_PROJECT.has(m.xmlid)
            && m.name.toLowerCase().includes(q)).slice(0, 30);
    }

    /** The company menu: project-only menus left out, and groups that end up empty with them. */
    get companyMenus() {
        return this.outsideProject(this.root?.childrenTree || []);
    }

    outsideProject(menus) {
        return menus.filter((m) => !IN_PROJECT.has(m.xmlid))
            .map((m) => (m.childrenTree.length ? { ...m, childrenTree: this.outsideProject(m.childrenTree) } : m))
            .filter((m) => m.actionID || m.childrenTree.length);
    }

    get companySections() {
        const menus = this.companyMenus.filter((m) => !NOT_LISTED.has(m.xmlid));
        const named = new Set(COMPANY_SECTIONS.flatMap((s) => s[1]));
        const sections = COMPANY_SECTIONS.map(([name, ids]) => ({ name, menus: ids.map((id) => menus.find((m) => m.xmlid === id)).filter(Boolean) }));
        sections.push({ name: "More", menus: menus.filter((m) => !named.has(m.xmlid)) });
        return sections.filter((s) => s.menus.length);
    }

    openSection(name) {
        this.state.section = this.state.section === name ? "" : name;
        this.save();
    }

    get settings() {
        return this.otherApps.filter((m) => m.xmlid === "base.menu_administration");
    }

    /** The whole menu of a crusher operator; empty for everyone else. */
    get crusherMenus() {
        const m = this.state.setup.crusher_only && this.byXmlid("cm_crusher.menu_crusher_root");
        return m ? this.menus.getMenuAsTree(m.id).childrenTree : [];
    }

    get companyMenu() {
        return this.byXmlid("cm_base.menu_cm_company");
    }

    newProject() {
        this.action.doAction({ type: "ir.actions.act_window", name: "New project", res_model: "project.project",
            views: [[false, "form"]] }, { clearBreadcrumbs: true });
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
        this.state.section = "Set up";
        this.save();
        this.openOverview();
    }

    leaveProject() {
        this.state.project = null;
        this.state.screen = null;
        this.save();
    }

    backToCompany() {
        this.leaveProject();
        const overview = this.byXmlid("cm_dashboard.menu_cm_overview");
        if (overview) {
            this.openMenu(overview);
        }
    }

    follow(project) {
        if (!project) {
            this.leaveProject();
        } else {
            if (this.state.project?.id !== project.id) {
                this.state.project = { id: project.id, name: project.name };
                this.state.screen = null;
                this.save();
            }
            this.state.active = "overview";
            this.loadSetup();
        }
    }

    /** True while the current project still has no BOQ (only Set up is offered then). */
    get needsBoq() {
        const withBoq = this.state.setup.with_boq;
        return !!withBoq && !!this.byXmlid(UPLOAD_BOQ[1]) && !withBoq.includes(this.state.project.id);
    }

    screensOf(list) {
        return list.map(([label, xmlid, field]) => ({ label, field, menu: this.byXmlid(xmlid) })).filter(
            (s) => s.menu && s.menu.actionID
        );
    }

    get setupScreens() {
        return this.screensOf([SITE_LOCATIONS, UPLOAD_BOQ]);
    }

    /** The sections of the open project, in work order. Set up also holds the project's own form. */
    get groups() {
        const work = this.needsBoq ? [] : PROJECT_GROUPS.map(([name, list]) => ({ name, screens: this.screensOf(list) }));
        return [{ name: "Set up", screens: this.setupScreens, details: true }, ...work].filter((g) => g.details || g.screens.length);
    }

    openDetails() {
        this.state.screen = null;
        this.save();
        this.action.doAction({ type: "ir.actions.act_window", res_model: "project.project", res_id: this.state.project.id,
            views: [[false, "form"]] }, { clearBreadcrumbs: true });
        this.state.active = "details";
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
        // a dotted field ("site_id.project_id") only filters: it is nothing a new record can be given
        const ctx = s.field.includes(".") ? { default_project_id: id } : { default_project_id: id, ["default_" + s.field]: id };
        let action = await this.action.loadAction(s.menu.actionID, ctx);
        if (action.type === "ir.actions.server") {
            action = await rpc("/web/action/run", { action_id: action.id, context: ctx });
        }
        action.domain = Domain.and([action.domain || [], [[s.field, "=", id]]]).toString();
        action.display_name = `${action.display_name || action.name} · ${this.state.project.name}`;
        // Grouping by project says nothing inside one project, and the collapsed group made "New" forget the project.
        const context = makeContext([action.context || {}, ctx]);
        delete context.search_default_g_project;
        delete context.search_default_group_project;
        action.context = context;
        await this.action.doAction(action, { clearBreadcrumbs: true, additionalContext: ctx });
        this.menus.setCurrentMenu(s.menu);
        this.state.screen = s.menu.id;
        this.save();
        this.state.active = "p" + s.menu.id;
    }
}

WebClient.components = { ...WebClient.components, CmSidebar };
