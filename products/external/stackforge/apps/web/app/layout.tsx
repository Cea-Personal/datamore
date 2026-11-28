import type { Metadata } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'Stackforge — AI-native data platform',
  description: 'Build, operate, and understand modern data platforms with AI agents.',
}

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>
}
