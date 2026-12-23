import './styles.css'
import './screens.css'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { requestPersistentStorage } from './outbox'

createRoot(document.getElementById('root')!).render(<App />)
requestPersistentStorage() // CONTRACT.md: keep the offline queue safe from eviction

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('./sw.js').catch(() => {
    /* not available on plain http (except localhost); the app still works online */
  })
  // The short address /site is outside the folder sw.js may control, so it has its own small worker.
  navigator.serviceWorker.register('/site-sw.js', { scope: '/site' }).catch(() => {})
}
