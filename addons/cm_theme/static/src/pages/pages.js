// One page layout for every construction list and form (docs/ui-reference/SITORA_UI_REPORT.md §8.2):
// title and one plain line, the one "New" button at the right, a joined figure strip (count per state, money),
// the usual search, the table in a card, a plain empty state. Done once here, on Odoo's own control panel.
import { markup, onWillStart, useState } from "@odoo/owl";
import { currencies } from "@web/core/currency";
import { Domain } from "@web/core/domain";
import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { useBus, useService } from "@web/core/utils/hooks";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { ListController } from "@web/views/list/list_controller";
import { monetaryField } from "@web/views/fields/monetary/monetary_field";

// model: [what the page is for, state field or "", money field or ""]. Only real fields; no strip without either.
export const PAGES = {
    // our own screens
    "cm.site.log": ["Each day's work, labour, materials and weather, sent for approval.", "state", ""],
    "cm.site.log.labour": ["Workers on each daily log.", "", ""],
    "cm.site.log.delay": ["Hours lost on site and why, for extension of time claims.", "", ""],
    "cm.boq.item": ["The bill of quantities: each item, its unit, quantity and rate.", "", "amount"],
    "cm.boq.import": ["BOQ files read from PDF, photo or spreadsheet, checked before they become items.", "state", ""],
    "cm.cost.code": ["Cost codes that sort every rupee spent on a project.", "", ""],
    "cm.location": ["Places where work happens: sites, blocks, floors and crushers.", "", ""],
    "cm.activity": ["The work programme: activities, their dates and links.", "", ""],
    "cm.material.plan": ["Materials each activity needs, and when.", "", ""],
    "cm.requisition": ["Materials the site asks for, before anything is bought.", "state", ""],
    "cm.measurement": ["Measured quantities, checked before they go into a bill.", "state", ""],
    "cm.bill": ["Running bills (RA / IPC) sent to the client.", "state", "net_payable"],
    "cm.wage.rate": ["Approved daily and overtime rates for each trade.", "state", ""],
    "cm.wage.entry": ["Days and overtime worked, waiting for payroll.", "state", "amount"],
    "cm.payroll": ["Wage runs for a period: who is paid what.", "state", "net"],
    "cm.payroll.rule": ["Deductions and additions used in every payroll run.", "state", ""],
    "cm.tender": ["Tenders we are pricing, bidding or have won.", "state", "bid_amount"],
    "cm.estimate": ["Cost estimates and rates behind each bid.", "state", "price"],
    "cm.contract": ["Signed contracts and their value.", "", "revised_amount"],
    "cm.variation": ["Changes to the contract: extra or omitted work.", "state", "amount"],
    "cm.claim": ["Claims for extra money or time.", "state", "amount_claimed"],
    "cm.subcontract": ["Work given to subcontractors: billed, paid and still to pay.", "state", ""],
    "cm.loan": ["Loans taken for the business and what is still owed.", "", "principal"],
    "cm.guarantee": ["Bank guarantees given for bids, advances and performance.", "state", "amount"],
    "cm.site.expense": ["Small cash spent on site, sent for approval.", "state", "amount"],
    "cm.equipment.rental": ["Machines hired in, at what rate and for how long.", "state", ""],
    "cm.transport.trip": ["Truck and tipper trips and what they cost.", "", "total_cost"],
    "cm.crusher.batch": ["Crusher production runs and their cost per tonne.", "state", "total_cost"],
    "cm.crusher.dispatch": ["Aggregate sent from the crusher to sites.", "state", "total_value"],
    "cm.crusher.grade.stock": ["Stock of each aggregate grade at the crusher.", "", ""],
    "cm.quality.test": ["Material and work tests, and whether they passed.", "state", ""],
    "cm.safety.checklist": ["Safety checks done on site.", "state", ""],
    "cm.safety.incident": ["Accidents and near misses, and what was done.", "status", ""],
    "cm.compliance.permit": ["Permits and licences, and when they run out.", "state", ""],
    "cm.document": ["Drawings, letters and files for each project.", "", ""],
    "cm.audit.run": ["Checks run over the books, with what they found.", "state", ""],
    "cm.audit.finding": ["Problems the checks found, until someone fixes them.", "state", "amount"],
    "cm.audit.log": ["Every change, in a chain that cannot be edited.", "", ""],
    "cm.revision": ["Changes asked for on approved records.", "state", ""],
    // core screens our menus open
    "project.project": ["Every project, its client and dates.", "", ""],
    "purchase.order": ["Orders sent to suppliers.", "state", "amount_total"],
    "account.move": ["Invoices, bills and journal entries in the books.", "state", "amount_total_signed"],
    "account.analytic.line": ["Cost posted to each project.", "", "amount"],
    "stock.move": ["Material moved in, out and between stores.", "state", ""],
    "hr.employee": ["Staff and workers.", "", ""],
    "maintenance.equipment": ["Machines and equipment, and where they are.", "", ""],
    "res.partner": ["People and companies we work with.", "", ""],
    "product.template": ["Materials, products and services we buy, store and use.", "", ""],
    "uom.uom": ["Units used for every quantity.", "", ""],
};

// same money format as the dashboard (cm_dashboard/overview.js formatNpr)
function money(value) {
    const symbol = currencies[user.activeCompany?.currency_id]?.symbol || "Rs";
    const abs = Math.abs(value);
    if (abs >= 1e7) {
        return `${symbol} ${(value / 1e7).toFixed(2)} Cr`;
    }
    if (abs >= 1e5) {
        return `${symbol} ${(value / 1e5).toFixed(2)} L`;
    }
    return `${symbol} ${Math.round(value).toLocaleString("en-IN")}`;
}

// the page entry for a main screen; dialogs (and x2many lists, which have no control panel) are left alone
function pageFor(env) {
    const model = env.searchModel?.resModel;
    if (env.inDialog || !model || !PAGES[model]) {
        return null;
    }
    const [about, state, amount] = PAGES[model];
    return { model, about, state, amount };
}

const fieldsCache = new Map();

patch(ControlPanel.prototype, {
    setup() {
        super.setup();
        this.cmPage = pageFor(this.env);
        const page = this.cmPage;
        if (!page || !(page.state || page.amount) || !["list", "kanban"].includes(this.env.config.viewType)) {
            return;
        }
        this.cmOrm = useService("orm");
        this.cmStrip = useState({ figures: [] });
        onWillStart(() => this.cmLoad());
        useBus(this.env.searchModel, "update", () => this.cmLoad());
    },

    // counts follow the action domain (the project chosen in the sidebar), not the search, so they stay put while filtering
    async cmLoad() {
        const { model, state, amount } = this.cmPage;
        try {
            // cache the answer, never the promise: this orm's promises stay pending once the panel is destroyed
            let fields = fieldsCache.get(model);
            if (!fields) {
                fields = await this.cmOrm.call(model, "fields_get", [[state, amount].filter(Boolean)], {
                    attributes: ["string", "selection"],
                });
                fieldsCache.set(model, fields);
            }
            const groups = await this.cmOrm.formattedReadGroup(
                model,
                this.env.searchModel.globalDomain,
                state ? [state] : [],
                ["__count", ...(amount ? [`${amount}:sum`] : [])]
            );
            const sum = (rows, key) => rows.reduce((t, r) => t + (r[key] || 0), 0);
            const note = (rows) => (amount ? money(sum(rows, `${amount}:sum`)) : "");
            const total = sum(groups, "__count");
            // with states, money goes under each count; without, it is a figure of its own
            const figures = [{ key: "all", label: _t("Total"), value: total, note: state && total ? note(groups) : "" }];
            if (state) {
                const options = fields[state].selection;
                for (const [value, label] of options) {
                    const rows = groups.filter((g) => g[state] === value);
                    const count = sum(rows, "__count");
                    if (count || options.length <= 6) {
                        figures.push({ key: value, label, value: count, note: count ? note(rows) : "", domain: [[state, "=", value]] });
                    }
                }
            }
            if (amount && state) {
                figures[0].noteLabel = fields[amount].string;
            } else if (amount) {
                figures.push({ key: "amount", label: fields[amount].string, value: note(groups) });
            }
            this.cmStrip.figures = figures;
        } catch {
            this.cmStrip.figures = []; // no strip rather than a broken page
        }
    },

    // the strip's own filter, if one is on
    get cmActive() {
        const sm = this.env.searchModel;
        const ids = new Set(sm.query.map((q) => q.searchItemId));
        return Object.values(sm.searchItems).find((i) => i.cmKey && ids.has(i.id));
    },

    cmFilter(figure) {
        const sm = this.env.searchModel;
        const active = this.cmActive;
        if (active) {
            sm.deactivateGroup(active.groupId);
        }
        if (figure.domain && active?.cmKey !== figure.key) {
            sm.createNewFilters([{ description: figure.label, domain: new Domain(figure.domain).toString(), cmKey: figure.key }]);
        }
    },
});

// plain empty state where the action has none of its own
patch(ListController.prototype, {
    get cmNoContent() {
        return pageFor(this.env)
            ? markup(`<p>${_t("Nothing here yet.")}</p><p>${_t("Add one with New, or clear the search filters.")}</p>`)
            : undefined;
    },
});

// Odoo fixes money columns at 105px; "2,031,200.00 ₨" in our font needs more.
monetaryField.listViewWidth = 125;
