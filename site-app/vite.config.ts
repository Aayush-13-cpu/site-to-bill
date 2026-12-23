import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// Built into the Odoo addon so Odoo serves the app (same origin as the API, no CORS).
export default defineConfig({
  base: '/cm_site_app/static/app/',
  plugins: [react()],
  build: { outDir: '../addons/cm_site_app/static/app', emptyOutDir: true, manifest: 'assets.json' },
  server: {
    // `npm run dev`: forward API/login calls to the local Odoo.
    proxy: { '/cm': 'http://127.0.0.1:8069', '/web': 'http://127.0.0.1:8069' },
    fs: { allow: ['..'] }, // bs_calendar.json lives in addons/cm_base (one source for office + site)
  },
  test: { environment: 'node', setupFiles: ['fake-indexeddb/auto'] },
})
