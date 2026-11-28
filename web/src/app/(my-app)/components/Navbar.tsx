'use client'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useState } from 'react'

const navItems = [
  { href: '/', label: 'Home' },
  { href: '/solutions', label: 'Solutions' },
  { href: '/products', label: 'Products' },
  { href: '/about', label: 'Company' },
]
const groups: Record<string, { href: string; label: string }[]> = {
  '/solutions': [
    { href: '/solutions/data-analytics', label: 'Data & Analytics' },
    { href: '/solutions/ai-automation', label: 'AI Automation' },
    { href: '/solutions/system-integration', label: 'System Integration' },
    { href: '/solutions/managed-services', label: 'Managed Services' },
    { href: '/services', label: 'Service packages' },
  ],
  '/about': [
    { href: '/about', label: 'About Datamore' },
    { href: '/trust', label: 'Security & Trust' },
    { href: '/contact', label: 'Contact Us' },
  ],
}
export default function Navbar() {
  const pathname = usePathname()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [openGroup, setOpenGroup] = useState<string | null>(null)
  const isActive = (href: string) =>
    href === '/'
      ? pathname === '/'
      : pathname.startsWith(href) ||
        (href === '/solutions' && pathname.startsWith('/services')) ||
        (href === '/about' && ['/trust', '/contact'].includes(pathname))
  const closeMenus = () => {
    setMobileOpen(false)
    setOpenGroup(null)
  }
  const linkClass = (href: string) =>
    `text-body-md transition-colors hover:text-secondary ${isActive(href) ? 'text-secondary' : 'text-on-surface-variant'}`
  return (
    <nav
      aria-label="Main navigation"
      className="bg-surface shadow-sm w-full relative z-50"
      onKeyDown={(e) => {
        if (e.key === 'Escape') closeMenus()
      }}
    >
      <div className="page-container py-4 flex justify-between items-center gap-4">
        <Link
          href="/"
          aria-label="Datamore home"
          onClick={closeMenus}
          className="flex items-center shrink-0"
        >
          <img alt="" className="h-8 w-auto" src="/logo.svg" />
          <span
            className="-ml-0.5 text-headline-md font-bold text-primary"
            style={{ fontSize: '2rem' }}
          >
            atamore
          </span>
        </Link>
        <div className="hidden xl:flex gap-5 items-center">
          {navItems.map((item) => (
            <div
              key={item.href}
              className="relative"
              onBlur={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget))
                  setOpenGroup(null)
              }}
            >
              <div className="flex items-center">
                <Link
                  href={item.href}
                  className={linkClass(item.href)}
                  onClick={closeMenus}
                  aria-current={pathname === item.href ? 'page' : undefined}
                >
                  {item.label}
                </Link>
                {groups[item.href] && (
                  <button
                    type="button"
                    aria-label={`Show ${item.label.toLowerCase()} links`}
                    aria-expanded={openGroup === item.href}
                    aria-controls={`nav-${item.label}`}
                    onClick={() =>
                      setOpenGroup(openGroup === item.href ? null : item.href)
                    }
                    className="p-2 text-secondary"
                  >
                    <span
                      aria-hidden="true"
                      className="material-symbols-outlined text-sm"
                    >
                      expand_more
                    </span>
                  </button>
                )}
              </div>
              {openGroup === item.href && (
                <div
                  id={`nav-${item.label}`}
                  className="absolute top-full right-0 w-64 bg-white rounded-lg shadow-lg border border-outline-variant p-4 space-y-3"
                >
                  {groups[item.href].map((link) => (
                    <Link
                      key={link.href}
                      href={link.href}
                      onClick={closeMenus}
                      className="block text-body-md hover:text-secondary"
                    >
                      {link.label}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          ))}
          <Link
            href="/contact"
            onClick={closeMenus}
            className="glassy-button text-on-primary px-4 py-3 rounded-lg text-label-md"
          >
            Free Data &amp; AI Assessment
          </Link>
        </div>
        <button
          type="button"
          className="xl:hidden flex items-center justify-center w-11 h-11 text-primary"
          onClick={() => setMobileOpen(!mobileOpen)}
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileOpen}
          aria-controls="mobile-navigation"
        >
          <span aria-hidden="true" className="material-symbols-outlined">
            {mobileOpen ? 'close' : 'menu'}
          </span>
        </button>
      </div>
      {mobileOpen && (
        <div
          id="mobile-navigation"
          className="xl:hidden px-margin-mobile py-6 border-t border-outline-variant space-y-4"
        >
          {navItems.map((item) => (
            <div key={item.href}>
              <Link
                href={item.href}
                onClick={closeMenus}
                className={`block ${linkClass(item.href)}`}
              >
                {item.label}
              </Link>
              {groups[item.href] && (
                <div className="pl-4 mt-3 space-y-3">
                  {groups[item.href].map((link) => (
                    <Link
                      key={link.href}
                      href={link.href}
                      onClick={closeMenus}
                      className="block text-body-md text-on-surface-variant"
                    >
                      {link.label}
                    </Link>
                  ))}
                </div>
              )}
            </div>
          ))}
          <Link
            href="/contact"
            onClick={closeMenus}
            className="inline-block glassy-button text-on-primary px-5 py-3 rounded-lg text-label-md"
          >
            Free Data &amp; AI Assessment
          </Link>
        </div>
      )}
    </nav>
  )
}
