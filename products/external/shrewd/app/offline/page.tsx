'use client'

import { motion } from 'framer-motion'
import { Wifi, WifiOff, RefreshCw, Home, TrendingUp, CreditCard, Coins } from 'lucide-react'
import Link from 'next/link'

export default function OfflinePage() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-blue-50 to-indigo-100 flex items-center justify-center p-4">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="max-w-md w-full text-center"
      >
        {/* Icon */}
        <div className="w-24 h-24 bg-warning-100 rounded-full flex items-center justify-center mx-auto mb-6">
          <WifiOff className="w-12 h-12 text-warning-600" />
        </div>

        {/* Content */}
        <h1 className="text-3xl font-bold text-gray-900 mb-4">You're Offline</h1>
        <p className="text-gray-600 mb-8">
          It looks like you're not connected to the internet. Some features may not be available.
        </p>

        {/* Quick Actions */}
        <div className="space-y-4 mb-8">
          <button
            onClick={() => window.location.reload()}
            className="w-full flex items-center justify-center space-x-2 px-6 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
          >
            <RefreshCw className="w-5 h-5" />
            <span>Try Again</span>
          </button>

          <Link
            href="/"
            className="w-full flex items-center justify-center space-x-2 px-6 py-3 border border-gray-300 text-gray-700 rounded-lg hover:bg-gray-50 transition-colors"
          >
            <Home className="w-5 h-5" />
            <span>Go Home</span>
          </Link>
        </div>

        {/* Available Offline Features */}
        <div className="bg-white rounded-2xl shadow-lg p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Available Offline</h2>
          <div className="space-y-3">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-success-100 rounded-full flex items-center justify-center">
                <TrendingUp className="w-4 h-4 text-success-600" />
              </div>
              <span className="text-sm text-gray-700">View Portfolio (Cached)</span>
            </div>
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-success-100 rounded-full flex items-center justify-center">
                <CreditCard className="w-4 h-4 text-success-600" />
              </div>
              <span className="text-sm text-gray-700">View Account Details</span>
            </div>
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-success-100 rounded-full flex items-center justify-center">
                <Coins className="w-4 h-4 text-success-600" />
              </div>
              <span className="text-sm text-gray-700">View Wallet Address</span>
            </div>
          </div>
        </div>

        {/* Connection Status */}
        <div className="mt-6 flex items-center justify-center space-x-2 text-sm text-gray-500">
          <Wifi className="w-4 h-4" />
          <span>Waiting for connection...</span>
        </div>
      </motion.div>
    </div>
  )
}
