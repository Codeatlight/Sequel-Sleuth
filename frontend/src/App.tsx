import { useEffect, useState } from 'react'
import { Footer } from './components/About'
import { Home } from './components/Home'
import { Investigate } from './components/Investigate'
import { useReveal } from './motion'

// Two pages, chosen by the address: "#/investigate" is the tool, anything else is the home page.
// Plain anchors such as "#how" stay on the home page and scroll to their section.
interface Route {
  page: 'home' | 'investigate'
  db: string | null
}

function readRoute(): Route {
  const hash = window.location.hash
  if (!hash.startsWith('#/investigate')) return { page: 'home', db: null }
  const db = new URLSearchParams(hash.split('?')[1] ?? '').get('db')
  return { page: 'investigate', db }
}

export default function App() {
  const [route, setRoute] = useState(readRoute)

  useEffect(() => {
    const onHash = () => setRoute(readRoute())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    // A new page starts at the top; a section link on the home page scrolls to its section
    const hash = window.location.hash
    const target = route.page === 'home' && hash.length > 1 && !hash.startsWith('#/') ? document.querySelector(hash) : null
    if (target) target.scrollIntoView()
    else window.scrollTo(0, 0)
  }, [route])

  useReveal(route)

  const onTool = route.page === 'investigate'

  return (
    <>
      <header className="topbar">
        <div className="container topbar__inner">
          <a className="wordmark" href="#/">
            SEQUEL Sleuth
          </a>
          <nav aria-label="Main">
            <a href="#how">How it works</a>
            <a href="#results">Results</a>
            <a href="#/investigate" aria-current={onTool ? 'page' : undefined} className="nav__action">
              Open a case
            </a>
          </nav>
        </div>
      </header>

      <main id="top" key={route.page} className="page-in">
        {onTool ? <Investigate key={route.db ?? ''} initialDb={route.db} /> : <Home />}
      </main>
      <Footer />
    </>
  )
}
