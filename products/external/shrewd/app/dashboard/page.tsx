'use client'

import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { 
  TrendingUp, 
  TrendingDown, 
  DollarSign, 
  CreditCard, 
  Coins, 
  ArrowUpRight, 
  ArrowDownRight,
  Eye,
  EyeOff,
  Plus,
  ArrowRight
} from 'lucide-react'

export default function DashboardPage() {
  const [showBalances, setShowBalances] = useState(true)
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    // Simulate loading
    const timer = setTimeout(() => setIsLoading(false), 1000)
    return () => clearTimeout(timer)
  }, [])

  const portfolioData = [
    { name: 'USD Account', value: 12500, change: 2.5, type: 'account' },
    { name: 'USDT Wallet', value: 8500, change: -1.2, type: 'crypto' },
    { name: 'Stocks', value: 15600, change: 5.8, type: 'stocks' },
    { name: 'Bonds', value: 3200, change: 1.2, type: 'bonds' },
    { name: 'ETFs', value: 8900, change: 3.4, type: 'etfs' },
  ]

  const recentTransactions = [
    { id: 1, type: 'buy', asset: 'AAPL', amount: 500, price: 150.25, time: '2 hours ago' },
    { id: 2, type: 'sell', asset: 'TSLA', amount: 200, price: 245.80, time: '5 hours ago' },
    { id: 3, type: 'convert', asset: 'USD to USDT', amount: 1000, price: 1.00, time: '1 day ago' },
    { id: 4, type: 'deposit', asset: 'Bank Transfer', amount: 2500, price: 1.00, time: '2 days ago' },
  ]

  const quickActions = [
    { name: 'Add Funds', icon: Plus, color: 'bg-primary-600' },
    { name: 'Convert USD', icon: Coins, color: 'bg-green-600' },
    { name: 'Invest Now', icon: TrendingUp, color: 'bg-blue-600' },
    { name: 'Send Money', icon: ArrowRight, color: 'bg-purple-600' },
  ]

  const totalValue = portfolioData.reduce((sum, item) => sum + item.value, 0)
  const totalChange = portfolioData.reduce((sum, item) => sum + (item.value * item.change / 100), 0)

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-600">Welcome back! Here's your investment overview.</p>
        </div>
        <div className="flex items-center space-x-4">
          <button
            onClick={() => setShowBalances(!showBalances)}
            className="flex items-center space-x-2 text-gray-600 hover:text-gray-900"
          >
            {showBalances ? <Eye className="w-5 h-5" /> : <EyeOff className="w-5 h-5" />}
            <span>{showBalances ? 'Hide' : 'Show'} Balances</span>
          </button>
        </div>
      </div>

      {/* Portfolio Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Portfolio Overview</h2>
          <div className="flex items-center space-x-2">
            <DollarSign className="w-5 h-5 text-gray-400" />
            <span className="text-sm text-gray-500">Total Value</span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          <div className="text-center">
            <div className="text-3xl font-bold text-gray-900 mb-2">
              {showBalances ? `$${totalValue.toLocaleString()}` : '••••••'}
            </div>
            <div className="flex items-center justify-center space-x-1">
              {totalChange >= 0 ? (
                <ArrowUpRight className="w-4 h-4 text-success-500" />
              ) : (
                <ArrowDownRight className="w-4 h-4 text-error-500" />
              )}
              <span className={`text-sm font-medium ${
                totalChange >= 0 ? 'text-success-600' : 'text-error-600'
              }`}>
                {showBalances ? `${totalChange >= 0 ? '+' : ''}${totalChange.toFixed(2)}%` : '•••'}
              </span>
            </div>
            <div className="text-xs text-gray-500 mt-1">24h change</div>
          </div>

          {portfolioData.slice(0, 3).map((item, index) => (
            <div key={index} className="text-center">
              <div className="text-2xl font-bold text-gray-900 mb-2">
                {showBalances ? `$${item.value.toLocaleString()}` : '••••••'}
              </div>
              <div className="flex items-center justify-center space-x-1">
                {item.change >= 0 ? (
                  <ArrowUpRight className="w-4 h-4 text-success-500" />
                ) : (
                  <ArrowDownRight className="w-4 h-4 text-error-500" />
                )}
                <span className={`text-sm font-medium ${
                  item.change >= 0 ? 'text-success-600' : 'text-error-600'
                }`}>
                  {showBalances ? `${item.change >= 0 ? '+' : ''}${item.change}%` : '•••'}
                </span>
              </div>
              <div className="text-xs text-gray-500 mt-1">{item.name}</div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Quick Actions */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Quick Actions</h2>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {quickActions.map((action, index) => (
            <button
              key={index}
              className="flex flex-col items-center p-4 rounded-xl hover:bg-gray-50 transition-colors"
            >
              <div className={`w-12 h-12 ${action.color} rounded-full flex items-center justify-center mb-3`}>
                <action.icon className="w-6 h-6 text-white" />
              </div>
              <span className="text-sm font-medium text-gray-900">{action.name}</span>
            </button>
          ))}
        </div>
      </motion.div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Portfolio Breakdown */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.2 }}
          className="bg-white rounded-2xl shadow-lg p-6"
        >
          <h2 className="text-xl font-semibold text-gray-900 mb-6">Portfolio Breakdown</h2>
          <div className="space-y-4">
            {portfolioData.map((item, index) => (
              <div key={index} className="flex items-center justify-between">
                <div className="flex items-center space-x-3">
                  <div className={`w-3 h-3 rounded-full ${
                    item.type === 'account' ? 'bg-blue-500' :
                    item.type === 'crypto' ? 'bg-green-500' :
                    item.type === 'stocks' ? 'bg-purple-500' :
                    item.type === 'bonds' ? 'bg-yellow-500' : 'bg-pink-500'
                  }`}></div>
                  <span className="text-sm font-medium text-gray-900">{item.name}</span>
                </div>
                <div className="text-right">
                  <div className="text-sm font-semibold text-gray-900">
                    {showBalances ? `$${item.value.toLocaleString()}` : '••••••'}
                  </div>
                  <div className={`text-xs ${
                    item.change >= 0 ? 'text-success-600' : 'text-error-600'
                  }`}>
                    {showBalances ? `${item.change >= 0 ? '+' : ''}${item.change}%` : '•••'}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Recent Transactions */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.3 }}
          className="bg-white rounded-2xl shadow-lg p-6"
        >
          <div className="flex justify-between items-center mb-6">
            <h2 className="text-xl font-semibold text-gray-900">Recent Transactions</h2>
            <a href="/dashboard/transactions" className="text-primary-600 hover:text-primary-700 text-sm font-medium">
              View All
            </a>
          </div>
          <div className="space-y-4">
            {recentTransactions.map((transaction) => (
              <div key={transaction.id} className="flex items-center justify-between py-2">
                <div className="flex items-center space-x-3">
                  <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                    transaction.type === 'buy' ? 'bg-success-100' :
                    transaction.type === 'sell' ? 'bg-error-100' :
                    transaction.type === 'convert' ? 'bg-blue-100' : 'bg-gray-100'
                  }`}>
                    {transaction.type === 'buy' ? (
                      <ArrowUpRight className="w-4 h-4 text-success-600" />
                    ) : transaction.type === 'sell' ? (
                      <ArrowDownRight className="w-4 h-4 text-error-600" />
                    ) : (
                      <Coins className="w-4 h-4 text-blue-600" />
                    )}
                  </div>
                  <div>
                    <div className="text-sm font-medium text-gray-900">{transaction.asset}</div>
                    <div className="text-xs text-gray-500">{transaction.time}</div>
                  </div>
                </div>
                <div className="text-right">
                  <div className={`text-sm font-semibold ${
                    transaction.type === 'buy' ? 'text-success-600' :
                    transaction.type === 'sell' ? 'text-error-600' : 'text-gray-900'
                  }`}>
                    {transaction.type === 'buy' ? '+' : transaction.type === 'sell' ? '-' : ''}
                    ${transaction.amount.toLocaleString()}
                  </div>
                  <div className="text-xs text-gray-500">
                    {transaction.type !== 'deposit' && `@ $${transaction.price}`}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </motion.div>
      </div>
    </div>
  )
}
