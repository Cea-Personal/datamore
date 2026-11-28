'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  Wallet, 
  Copy, 
  Download, 
  QrCode, 
  Send, 
  Eye, 
  EyeOff, 
  RefreshCw, 
  ExternalLink,
  Shield,
  CheckCircle,
  AlertCircle,
  Clock,
  DollarSign,
  Coins,
  TrendingUp,
  TrendingDown
} from 'lucide-react'

export default function WalletPage() {
  const [showPrivateKey, setShowPrivateKey] = useState(false)
  const [isGenerating, setIsGenerating] = useState(false)

  const walletData = {
    address: '0x742d35Cc6634C0532925a3b8D4C9db96C4b4d8b6',
    privateKey: '0x1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef',
    balance: {
      usdt: 8500.00,
      usdc: 0.00,
      dai: 0.00
    },
    totalValue: 8500.00,
    network: 'Ethereum',
    status: 'active'
  }

  const supportedTokens = [
    {
      symbol: 'USDT',
      name: 'Tether USD',
      balance: 8500.00,
      value: 8500.00,
      change: 0.02,
      icon: '🟢',
      contract: '0xdAC17F958D2ee523a2206206994597C13D831ec7'
    },
    {
      symbol: 'USDC',
      name: 'USD Coin',
      balance: 0.00,
      value: 0.00,
      change: -0.01,
      icon: '🔵',
      contract: '0xA0b86a33E6441b8C4C8C0C4C8C0C4C8C0C4C8C0C4'
    },
    {
      symbol: 'DAI',
      name: 'Dai Stablecoin',
      balance: 0.00,
      value: 0.00,
      change: 0.01,
      icon: '🟡',
      contract: '0x6B175474E89094C44Da98b954EedeAC495271d0F'
    }
  ]

  const recentTransactions = [
    {
      id: 1,
      type: 'received',
      token: 'USDT',
      amount: 1000.00,
      from: '0x1234...5678',
      hash: '0xabcd...efgh',
      time: '2 hours ago',
      status: 'confirmed',
      block: 18500000
    },
    {
      id: 2,
      type: 'sent',
      token: 'USDT',
      amount: 500.00,
      to: '0x8765...4321',
      hash: '0xijkl...mnop',
      time: '1 day ago',
      status: 'confirmed',
      block: 18499950
    },
    {
      id: 3,
      type: 'received',
      token: 'USDT',
      amount: 2000.00,
      from: '0x1111...2222',
      hash: '0xqrst...uvwx',
      time: '3 days ago',
      status: 'confirmed',
      block: 18499800
    }
  ]

  const handleCopyAddress = () => {
    navigator.clipboard.writeText(walletData.address)
    // You could add a toast notification here
  }

  const handleCopyPrivateKey = () => {
    navigator.clipboard.writeText(walletData.privateKey)
    // You could add a toast notification here
  }

  const handleGenerateNewWallet = async () => {
    setIsGenerating(true)
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 2000))
    setIsGenerating(false)
  }

  const handleExportWallet = () => {
    const exportData = {
      address: walletData.address,
      privateKey: walletData.privateKey,
      network: walletData.network
    }
    
    const dataStr = JSON.stringify(exportData, null, 2)
    const dataUri = 'data:application/json;charset=utf-8,'+ encodeURIComponent(dataStr)
    
    const exportFileDefaultName = 'shrewd-wallet-backup.json'
    
    const linkElement = document.createElement('a')
    linkElement.setAttribute('href', dataUri)
    linkElement.setAttribute('download', exportFileDefaultName)
    linkElement.click()
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Crypto Wallet</h1>
        <p className="text-gray-600">Manage your stablecoin wallet and transactions</p>
      </div>

      {/* Wallet Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Wallet Overview</h2>
          <div className="flex items-center space-x-2">
            <div className={`w-2 h-2 rounded-full ${
              walletData.status === 'active' ? 'bg-success-500' : 'bg-error-500'
            }`}></div>
            <span className="text-sm text-gray-600 capitalize">{walletData.status}</span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="text-center">
            <div className="text-3xl font-bold text-gray-900 mb-2">
              ${walletData.totalValue.toLocaleString('en-US', { minimumFractionDigits: 2 })}
            </div>
            <div className="text-sm text-gray-600">Total Value</div>
          </div>

          <div className="text-center">
            <div className="text-3xl font-bold text-gray-900 mb-2">
              {walletData.network}
            </div>
            <div className="text-sm text-gray-600">Network</div>
          </div>

          <div className="text-center">
            <div className="text-3xl font-bold text-gray-900 mb-2">
              {supportedTokens.filter(token => token.balance > 0).length}
            </div>
            <div className="text-sm text-gray-600">Active Tokens</div>
          </div>
        </div>
      </motion.div>

      {/* Wallet Address */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Wallet Address</h2>
        
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Public Address
            </label>
            <div className="flex items-center space-x-2">
              <input
                type="text"
                value={walletData.address}
                readOnly
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono text-sm"
              />
              <button
                onClick={handleCopyAddress}
                className="p-2 text-gray-400 hover:text-gray-600"
              >
                <Copy className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Share this address to receive stablecoins
            </p>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Private Key
            </label>
            <div className="flex items-center space-x-2">
              <input
                type={showPrivateKey ? 'text' : 'password'}
                value={walletData.privateKey}
                readOnly
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono text-sm"
              />
              <button
                onClick={() => setShowPrivateKey(!showPrivateKey)}
                className="p-2 text-gray-400 hover:text-gray-600"
              >
                {showPrivateKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
              <button
                onClick={handleCopyPrivateKey}
                className="p-2 text-gray-400 hover:text-gray-600"
              >
                <Copy className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-gray-500 mt-1">
              Keep this private key secure and never share it
            </p>
          </div>

          <div className="flex space-x-4">
            <button className="flex items-center space-x-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors">
              <QrCode className="w-4 h-4" />
              <span>Show QR Code</span>
            </button>
            <button
              onClick={handleExportWallet}
              className="flex items-center space-x-2 px-4 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 transition-colors"
            >
              <Download className="w-4 h-4" />
              <span>Export Wallet</span>
            </button>
            <button
              onClick={handleGenerateNewWallet}
              disabled={isGenerating}
              className="flex items-center space-x-2 px-4 py-2 bg-warning-600 text-white rounded-lg hover:bg-warning-700 transition-colors disabled:opacity-50"
            >
              <RefreshCw className={`w-4 h-4 ${isGenerating ? 'animate-spin' : ''}`} />
              <span>{isGenerating ? 'Generating...' : 'Generate New'}</span>
            </button>
          </div>
        </div>
      </motion.div>

      {/* Supported Tokens */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Supported Tokens</h2>
        
        <div className="space-y-4">
          {supportedTokens.map((token, index) => (
            <div key={index} className="flex items-center justify-between p-4 border border-gray-200 rounded-lg">
              <div className="flex items-center space-x-3">
                <div className="text-2xl">{token.icon}</div>
                <div>
                  <h3 className="font-semibold text-gray-900">{token.symbol}</h3>
                  <p className="text-sm text-gray-600">{token.name}</p>
                </div>
              </div>
              <div className="text-right">
                <div className="text-lg font-semibold text-gray-900">
                  {token.balance.toLocaleString('en-US', { minimumFractionDigits: 2 })} {token.symbol}
                </div>
                <div className="text-sm text-gray-500">
                  ${token.value.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                </div>
                <div className={`text-xs flex items-center space-x-1 ${
                  token.change >= 0 ? 'text-success-600' : 'text-error-600'
                }`}>
                  {token.change >= 0 ? (
                    <TrendingUp className="w-3 h-3" />
                  ) : (
                    <TrendingDown className="w-3 h-3" />
                  )}
                  <span>{token.change >= 0 ? '+' : ''}{token.change}%</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Quick Actions */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Quick Actions</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <button className="flex items-center space-x-3 p-4 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors">
            <div className="w-10 h-10 bg-success-100 rounded-full flex items-center justify-center">
              <Download className="w-5 h-5 text-success-600" />
            </div>
            <div className="text-left">
              <h3 className="font-semibold text-gray-900">Download Tokens</h3>
              <p className="text-sm text-gray-600">Get your wallet address or QR code</p>
            </div>
          </button>

          <button className="flex items-center space-x-3 p-4 border border-gray-200 rounded-lg hover:bg-gray-50 transition-colors">
            <div className="w-10 h-10 bg-primary-100 rounded-full flex items-center justify-center">
              <Send className="w-5 h-5 text-primary-600" />
            </div>
            <div className="text-left">
              <h3 className="font-semibold text-gray-900">Send Tokens</h3>
              <p className="text-sm text-gray-600">Transfer tokens to another wallet</p>
            </div>
          </button>
        </div>
      </motion.div>

      {/* Recent Transactions */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.4 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Recent Transactions</h2>
          <button className="text-primary-600 hover:text-primary-700 text-sm font-medium">
            View All
          </button>
        </div>

        <div className="space-y-4">
          {recentTransactions.map((transaction) => (
            <div key={transaction.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center ${
                  transaction.type === 'received' ? 'bg-success-100' : 'bg-error-100'
                }`}>
                  {transaction.type === 'received' ? (
                    <Download className="w-5 h-5 text-success-600" />
                  ) : (
                    <Send className="w-5 h-5 text-error-600" />
                  )}
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">
                    {transaction.type === 'received' ? 'Downloadd' : 'Sent'} {transaction.token}
                  </div>
                  <div className="text-xs text-gray-500">
                    {transaction.time} • Block #{transaction.block}
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className={`text-sm font-semibold ${
                  transaction.type === 'received' ? 'text-success-600' : 'text-error-600'
                }`}>
                  {transaction.type === 'received' ? '+' : '-'}{transaction.amount.toFixed(2)} {transaction.token}
                </div>
                <div className="flex items-center space-x-1">
                  <CheckCircle className="w-3 h-3 text-success-500" />
                  <span className="text-xs text-gray-500 capitalize">{transaction.status}</span>
                </div>
                <button className="text-xs text-primary-600 hover:text-primary-700 flex items-center space-x-1">
                  <span>View on Explorer</span>
                  <ExternalLink className="w-3 h-3" />
                </button>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Security Warning */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.5 }}
        className="bg-warning-50 border border-warning-200 rounded-2xl p-6"
      >
        <div className="flex items-start space-x-3">
          <AlertCircle className="w-5 h-5 text-warning-600 mt-0.5" />
          <div>
            <h3 className="font-semibold text-warning-900 mb-2">Security Warning</h3>
            <p className="text-sm text-warning-700 mb-4">
              Your private key gives full access to your wallet. Never share it with anyone and always keep it secure.
            </p>
            <div className="space-y-2 text-sm text-warning-700">
              <div>• Store your private key in a secure location</div>
              <div>• Never share your private key with anyone</div>
              <div>• Consider using a hardware wallet for large amounts</div>
              <div>• Always verify transaction details before signing</div>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
