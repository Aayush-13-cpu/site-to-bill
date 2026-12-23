from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home

# Contract: docs/api/sync.md. Logic lives in cm.site.log._cm_sync_* and runs as the logged-in user.

APP_URL = "/cm_site_app/static/app/index.html"
# Opens the saved app when /site is typed with no signal. Served from the root because a worker only controls its own folder.
SITE_WORKER = """self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('fetch', (event) => {
  if (event.request.mode === 'navigate' && new URL(event.request.url).pathname === '/site') {
    event.respondWith(Response.redirect('%s'))
  }
})
""" % APP_URL


class SiteApp(http.Controller):
    @http.route("/site", type="http", auth="public", sitemap=False)
    def site(self, **kwargs):
        return request.redirect(APP_URL)

    @http.route("/site-sw.js", type="http", auth="public", sitemap=False)
    def site_worker(self):
        return request.make_response(SITE_WORKER, [("Content-Type", "text/javascript"), ("Cache-Control", "no-cache")])

    @http.route("/cm/api/v1/masters", type="jsonrpc", auth="user")
    def masters(self):
        return request.env["cm.site.log"]._cm_sync_masters()

    @http.route("/cm/api/v1/logs/push", type="jsonrpc", auth="user")
    def push_log(self, log):
        return request.env["cm.site.log"]._cm_sync_push(log)

    @http.route("/cm/api/v1/photos/push", type="jsonrpc", auth="user")
    def push_photo(self, log_id, uuid, name, mimetype, data):
        return request.env["cm.site.log"]._cm_sync_photo(log_id, uuid, name, mimetype, data)

    @http.route("/cm/api/v1/ops/push", type="jsonrpc", auth="user")
    def push_ops(self, ops):
        return request.env["cm.sync.operation"]._cm_push(ops)

    @http.route("/cm/api/v1/desk/<string:call>", type="jsonrpc", auth="user")
    def desk(self, call, **params):
        """The role's work pages (docs/api/sync.md §7). They need a signal: nothing here is queued on the phone."""
        if call not in ("menu", "rows", "form", "save", "delete", "press", "options", "reports", "report"):
            raise request.not_found()
        return getattr(request.env["cm.desk"], call)(**params)


class Login(Home):
    @http.route()
    def web_login(self, *args, **kw):
        """Somebody who is logged in never sees the login form again, not even with the Back button."""
        if request.httprequest.method == "GET" and request.session.uid:
            return request.redirect(self._login_redirect(request.session.uid, redirect=kw.get("redirect")))
        response = super().web_login(*args, **kw)
        response.headers["Cache-Control"] = "no-store"  # or the phone shows its saved copy on Back
        return response
