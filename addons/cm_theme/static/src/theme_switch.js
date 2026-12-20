/** @odoo-module **/
import { browser } from "@web/core/browser/browser";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

// Light / dark for this browser; the server picks the matching stylesheet from the cookie.
registry.category("user_menuitems").add("cm_color_scheme", () => {
    const dark = cookie.get("color_scheme") === "dark";
    return {
        type: "item",
        id: "cm_color_scheme",
        description: dark ? _t("Light mode") : _t("Dark mode"),
        callback: () => {
            cookie.set("color_scheme", dark ? "light" : "dark");
            browser.location.reload();
        },
        sequence: 45,
    };
});
