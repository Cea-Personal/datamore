'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  CreditCard, 
  DollarSign, 
  Eye, 
  EyeOff, 
  Copy, 
  Download, 
  Plus, 
  ArrowUpRight, 
  ArrowDownRight,
  Shield,
  Clock,
  CheckCircle,
  AlertCircle
} from 'lucide-react'

export default function AccountPage() {
  const [showCardNumber, setShowCardNumber] = useState(false)
  const [showCVV, setShowCVV] = useState(false)
  const [isLoading, setIsLoading] = useState(false)

  const accountData = {
    accountNumber: '1234567890',
    routingNumber: '021000021',
    balance: 12500.00,
    availableBalance: 12000.00,
    cardNumber: '4532 1234 5678 9012',
    expiryDate: '12/26',
    cvv: '123',
    cardStatus: 'active',
    accountStatus: 'verified'
  }

  const recentTransactions = [
    { id: 1, type: 'deposit', description: 'Bank Transfer', amount: 2500.00, date: '2024-01-15', status: 'completed' },
    { id: 2, type: 'withdrawal', description: 'ATM Withdrawal', amount: -200.00, date: '2024-01-14', status: 'completed' },
    { id: 3, type: 'transfer', description: 'P2P Transfer to John', amount: -500.00, date: '2024-01-13', status: 'completed' },
    { id: 4, type: 'deposit', description: 'Mobile Deposit', amount: 1000.00, date: '2024-01-12', status: 'pending' },
  ]

  const handleCopy = (text: string) => {
    navigator.clipboard.writeText(text)
    // You could add a toast notification here
  }

  const handleAddFunds = () => {
    setIsLoading(true)
    // Simulate API call
    setTimeout(() => setIsLoading(false), 2000)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Virtual USD Account</h1>
        <p className="text-gray-600">Manage your virtual USD account and card</p>
      </div>

      {/* Account Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-start mb-6">
          <div>
            <h2 className="text-xl font-semibold text-gray-900 mb-2">Account Overview</h2>
            <div className="flex items-center space-x-2">
              <div className={`w-2 h-2 rounded-full ${
                accountData.accountStatus === 'verified' ? 'bg-success-500' : 'bg-warning-500'
              }`}></div>
              <span className="text-sm text-gray-600 capitalize">{accountData.accountStatus}</span>
            </div>
          </div>
          <button
            onClick={handleAddFunds}
            disabled={isLoading}
            className="bg-primary-600 text-white px-4 py-2 rounded-lg hover:bg-primary-700 transition-colors disabled:opacity-50 flex items-center space-x-2"
          >
            <Plus className="w-4 h-4" />
            <span>{isLoading ? 'Processing...' : 'Add Funds'}</span>
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-gray-50 rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-gray-600">Total Balance</span>
              <DollarSign className="w-4 h-4 text-gray-400" />
            </div>
            <div className="text-2xl font-bold text-gray-900">
              ${accountData.balance.toLocaleString('en-US', { minimumFractionDigits: 2 })}
            </div>
          </div>

          <div className="bg-gray-50 rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-gray-600">Available Balance</span>
              <ArrowUpRight className="w-4 h-4 text-success-500" />
            </div>
            <div className="text-2xl font-bold text-gray-900">
              ${accountData.availableBalance.toLocaleString('en-US', { minimumFractionDigits: 2 })}
            </div>
          </div>

          <div className="bg-gray-50 rounded-xl p-4">
            <div className="flex items-center justify-between mb-2">
              <span className="text-sm text-gray-600">Account Number</span>
              <button
                onClick={() => handleCopy(accountData.accountNumber)}
                className="text-gray-400 hover:text-gray-600"
              >
                <Copy className="w-4 h-4" />
              </button>
            </div>
            <div className="text-lg font-mono text-gray-900">
              {accountData.accountNumber}
            </div>
          </div>
        </div>
      </motion.div>

      {/* Virtual Card */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-gradient-to-r from-primary-600 to-primary-800 rounded-2xl shadow-lg p-6 text-white"
      >
        <div className="flex justify-between items-start mb-6">
          <div>
            <h2 className="text-xl font-semibold mb-2">Virtual Card</h2>
            <div className="flex items-center space-x-2">
              <div className={`w-2 h-2 rounded-full ${
                accountData.cardStatus === 'active' ? 'bg-success-400' : 'bg-warning-400'
              }`}></div>
              <span className="text-sm capitalize">{accountData.cardStatus}</span>
            </div>
          </div>
          <div className="flex space-x-2">
            <button
              onClick={() => handleCopy(accountData.cardNumber)}
              className="p-2 bg-white/20 rounded-lg hover:bg-white/30 transition-colors"
            >
              <Copy className="w-4 h-4" />
            </button>
            <button className="p-2 bg-white/20 rounded-lg hover:bg-white/30 transition-colors">
              <Download className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <div className="text-sm text-primary-100 mb-1">Card Number</div>
            <div className="text-xl font-mono">
              {showCardNumber ? accountData.cardNumber : '•••• •••• •••• ••••'}
              <button
                onClick={() => setShowCardNumber(!showCardNumber)}
                className="ml-2 text-primary-100 hover:text-white"
              >
                {showCardNumber ? <EyeOff className="w-4 h-4 inline" /> : <Eye className="w-4 h-4 inline" />}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm text-primary-100 mb-1">Expiry Date</div>
              <div className="text-lg font-mono">{accountData.expiryDate}</div>
            </div>
            <div>
              <div className="text-sm text-primary-100 mb-1">CVV</div>
              <div className="text-lg font-mono flex items-center">
                {showCVV ? accountData.cvv : '•••'}
                <button
                  onClick={() => setShowCVV(!showCVV)}
                  className="ml-2 text-primary-100 hover:text-white"
                >
                  {showCVV ? <EyeOff className="w-4 h-4 inline" /> : <Eye className="w-4 h-4 inline" />}
                </button>
              </div>
            </div>
          </div>
        </div>
      </motion.div>

      {/* Account Details */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Account Details</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Account Number</label>
              <div className="flex items-center space-x-2">
                <input
                  type="text"
                  value={accountData.accountNumber}
                  readOnly
                  className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono"
                />
                <button
                  onClick={() => handleCopy(accountData.accountNumber)}
                  className="p-2 text-gray-400 hover:text-gray-600"
                >
                  <Copy className="w-4 h-4" />
                </button>
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Routing Number</label>
              <div className="flex items-center space-x-2">
                <input
                  type="text"
                  value={accountData.routingNumber}
                  readOnly
                  className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono"
                />
                <button
                  onClick={() => handleCopy(accountData.routingNumber)}
                  className="p-2 text-gray-400 hover:text-gray-600"
                >
                  <Copy className="w-4 h-4" />
                </button>
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <div className="bg-success-50 border border-success-200 rounded-lg p-4">
              <div className="flex items-center space-x-2 mb-2">
                <CheckCircle className="w-5 h-5 text-success-600" />
                <span className="text-sm font-medium text-success-800">Account Verified</span>
              </div>
              <p className="text-sm text-success-700">
                Your account has been verified and is ready for use.
              </p>
            </div>

            <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
              <div className="flex items-center space-x-2 mb-2">
                <Shield className="w-5 h-5 text-blue-600" />
                <span className="text-sm font-medium text-blue-800">FDIC Insured</span>
              </div>
              <p className="text-sm text-blue-700">
                Your funds are protected up to $250,000 by FDIC insurance.
              </p>
            </div>
          </div>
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
            <div key={transaction.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center ${
                  transaction.type === 'deposit' ? 'bg-success-100' :
                  transaction.type === 'withdrawal' ? 'bg-error-100' : 'bg-blue-100'
                }`}>
                  {transaction.type === 'deposit' ? (
                    <ArrowUpRight className="w-5 h-5 text-success-600" />
                  ) : transaction.type === 'withdrawal' ? (
                    <ArrowDownRight className="w-5 h-5 text-error-600" />
                  ) : (
                    <CreditCard className="w-5 h-5 text-blue-600" />
                  )}
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">{transaction.description}</div>
                  <div className="text-xs text-gray-500">{transaction.date}</div>
                </div>
              </div>
              <div className="text-right">
                <div className={`text-sm font-semibold ${
                  transaction.amount >= 0 ? 'text-success-600' : 'text-error-600'
                }`}>
                  {transaction.amount >= 0 ? '+' : ''}${transaction.amount.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                </div>
                <div className="flex items-center space-x-1">
                  {transaction.status === 'completed' ? (
                    <CheckCircle className="w-3 h-3 text-success-500" />
                  ) : (
                    <Clock className="w-3 h-3 text-warning-500" />
                  )}
                  <span className="text-xs text-gray-500 capitalize">{transaction.status}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>
    </div>
  )
}
