'use client'

import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { Smartphone, Wifi, WifiOff, Download } from 'lucide-react'

export default function PWAStatus() {
  const [isOnline, setIsOnline] = useState(true)
  const [isPWA, setIsPWA] = useState(false)
  const [isInstalled, setIsInstalled] = useState(false)

  useEffect(() => {
    // Check if running as PWA
    const checkPWA = () => {
      const isStandalone = window.matchMedia('(display-mode: standalone)').matches
      const isIOS = /iPad|iPhone|iPod/.test(navigator.userAgent)
      const isInStandaloneMode = ('standalone' in window.navigator) && (window.navigator as any).standalone
      
      setIsPWA(isStandalone || (isIOS && isInStandaloneMode))
      setIsInstalled(isPWA)
    }

    // Check online status
    const checkOnline = () => {
      setIsOnline(navigator.onLine)
    }

    checkPWA()
    checkOnline()

    window.addEventListener('online', checkOnline)
    window.addEventListener('offline', checkOnline)

    return () => {
      window.removeEventListener('online', checkOnline)
      window.removeEventListener('offline', checkOnline)
    }
  }, [isPWA])

  return (
    <motion.div
      initial={{ opacity: 0, y: -20 }}
      animate={{ opacity: 1, y: 0 }}
      className="fixed top-4 right-4 z-40"
    >
      <div className="flex items-center space-x-2 bg-white/90 backdrop-blur-sm rounded-lg px-3 py-2 shadow-lg border border-gray-200">
        <div className="flex items-center space-x-2">
          {isPWA ? (
            <div className="flex items-center space-x-1 text-green-600">
              <Smartphone className="w-4 h-4" />
              <span className="text-xs font-medium">PWA</span>
            </div>
          ) : (
            <div className="flex items-center space-x-1 text-blue-600">
              <Download className="w-4 h-4" />
              <span className="text-xs font-medium">Web</span>
            </div>
          )}
        </div>
        
        <div className="w-px h-4 bg-gray-300"></div>
        
        <div className="flex items-center space-x-1">
          {isOnline ? (
            <Wifi className="w-4 h-4 text-green-600" />
          ) : (
            <WifiOff className="w-4 h-4 text-red-600" />
          )}
          <span className="text-xs text-gray-600">
            {isOnline ? 'Online' : 'Offline'}
          </span>
        </div>
      </div>
    </motion.div>
  )
}
