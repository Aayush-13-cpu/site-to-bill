import '@fontsource/fira-sans/latin-400.css'
import '@fontsource/fira-sans/latin-600.css'
import '@fontsource/fira-sans/latin-700.css'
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
}
