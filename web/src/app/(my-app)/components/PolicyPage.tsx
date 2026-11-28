import Link from 'next/link'
import type { ReactNode } from 'react'
export default function PolicyPage({
  title,
  intro,
  children,
}: {
  title: string
  intro: string
  children: ReactNode
}) {
  return (
    <article className="reading-container py-16 md:py-20">
      <Link
        href="/trust"
        className="text-secondary text-label-md underline underline-offset-4"
      >
        Security & Trust
      </Link>
      <h1 className="text-display-lg-mobile md:text-display-lg mt-8 mb-5">
        {title}
      </h1>
      <p className="text-label-md text-on-surface-variant mb-6">
        Effective and last updated: 28 November 2026 · Version 1.0
      </p>
      <p className="text-body-lg text-on-surface-variant mb-12">{intro}</p>
      <div className="policy-content space-y-10 text-body-lg text-on-surface-variant">
        {children}
      </div>
    </article>
  )
}
