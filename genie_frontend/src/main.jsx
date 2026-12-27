import '@fontsource/baloo-2/600.css'
import '@fontsource/baloo-2/700.css'
import '@fontsource/mukta/400.css'
import '@fontsource/mukta/600.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App'
import './styles/base.css'
import './styles/app.css'

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
