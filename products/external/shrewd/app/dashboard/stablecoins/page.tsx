'use client'

import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { 
  Coins, 
  ArrowRightLeft, 
  DollarSign, 
  TrendingUp, 
  TrendingDown,
  Copy,
  ExternalLink,
  Shield,
  Clock,
  CheckCircle,
  AlertCircle,
  Wallet,
  Send,
  Download
} from 'lucide-react'

export default function StablecoinsPage() {
  const [conversionType, setConversionType] = useState<'usd-to-usdt' | 'usdt-to-usd'>('usd-to-usdt')
  const [amount, setAmount] = useState('')
  const [isConverting, setIsConverting] = useState(false)
  const [exchangeRate, setExchangeRate] = useState(1.00)
  const [usdBalance, setUsdBalance] = useState(12500.00)
  const [usdtBalance, setUsdtBalance] = useState(8500.00)
  const [walletAddress, setWalletAddress] = useState('0x742d35Cc6634C0532925a3b8D4C9db96C4b4d8b6')

  const stablecoins = [
    {
      symbol: 'USDT',
      name: 'Tether USD',
      balance: usdtBalance,
      rate: 1.00,
      change: 0.02,
      icon: '🟢'
    },
    {
      symbol: 'USDC',
      name: 'USD Coin',
      balance: 0,
      rate: 1.00,
      change: -0.01,
      icon: '🔵'
    },
    {
      symbol: 'DAI',
      name: 'Dai Stablecoin',
      balance: 0,
      rate: 1.00,
      change: 0.01,
      icon: '🟡'
    }
  ]

  const recentConversions = [
    { id: 1, from: 'USD', to: 'USDT', amount: 1000, rate: 1.00, time: '2 hours ago', status: 'completed' },
    { id: 2, from: 'USDT', to: 'USD', amount: 500, rate: 1.00, time: '1 day ago', status: 'completed' },
    { id: 3, from: 'USD', to: 'USDT', amount: 2000, rate: 1.00, time: '3 days ago', status: 'completed' },
  ]

  useEffect(() => {
    // Simulate real-time exchange rate updates
    const interval = setInterval(() => {
      setExchangeRate(1.00 + (Math.random() - 0.5) * 0.002) // ±0.1% variation
    }, 5000)
    return () => clearInterval(interval)
  }, [])

  const handleConversion = async () => {
    if (!amount || parseFloat(amount) <= 0) return
    
    setIsConverting(true)
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 2000))
    
    const conversionAmount = parseFloat(amount)
    if (conversionType === 'usd-to-usdt') {
      setUsdBalance(prev => prev - conversionAmount)
      setUsdtBalance(prev => prev + conversionAmount)
    } else {
      setUsdtBalance(prev => prev - conversionAmount)
      setUsdBalance(prev => prev + conversionAmount)
    }
    
    setAmount('')
    setIsConverting(false)
  }

  const handleCopyAddress = () => {
    navigator.clipboard.writeText(walletAddress)
    // You could add a toast notification here
  }

  const convertedAmount = amount ? (parseFloat(amount) * exchangeRate).toFixed(2) : '0.00'

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Stablecoin Exchange</h1>
        <p className="text-gray-600">Convert between USD and stablecoins seamlessly</p>
      </div>

      {/* Balances Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="grid grid-cols-1 md:grid-cols-3 gap-6"
      >
        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-green-100 rounded-full flex items-center justify-center">
                <DollarSign className="w-5 h-5 text-green-600" />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900">USD Balance</h3>
                <p className="text-sm text-gray-600">Virtual Account</p>
              </div>
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">
            ${usdBalance.toLocaleString('en-US', { minimumFractionDigits: 2 })}
          </div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-blue-100 rounded-full flex items-center justify-center">
                <Coins className="w-5 h-5 text-blue-600" />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900">USDT Balance</h3>
                <p className="text-sm text-gray-600">Crypto Wallet</p>
              </div>
            </div>
          </div>
            <div className="text-2xl font-bold text-gray-900">
              {usdtBalance.toLocaleString('en-US', { minimumFractionDigits: 2 })} USDT
            </div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-purple-100 rounded-full flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-purple-600" />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900">Exchange Rate</h3>
                <p className="text-sm text-gray-600">USD/USDT</p>
              </div>
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">
            {exchangeRate.toFixed(4)}
          </div>
        </div>
      </motion.div>

      {/* Conversion Interface */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Convert Currency</h2>
        
        <div className="space-y-6">
          {/* Conversion Type Toggle */}
          <div className="flex justify-center">
            <div className="bg-gray-100 rounded-lg p-1">
              <button
                onClick={() => setConversionType('usd-to-usdt')}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                  conversionType === 'usd-to-usdt'
                    ? 'bg-white text-gray-900 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                USD → USDT
              </button>
              <button
                onClick={() => setConversionType('usdt-to-usd')}
                className={`px-4 py-2 rounded-md text-sm font-medium transition-colors ${
                  conversionType === 'usdt-to-usd'
                    ? 'bg-white text-gray-900 shadow-sm'
                    : 'text-gray-600 hover:text-gray-900'
                }`}
              >
                USDT → USD
              </button>
            </div>
          </div>

          {/* Amount Input */}
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Amount to Convert
              </label>
              <div className="relative">
                <DollarSign className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
                <input
                  type="number"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  placeholder="Enter amount"
                  step="0.01"
                  min="0"
                />
              </div>
              <div className="text-xs text-gray-500 mt-1">
                Available: {conversionType === 'usd-to-usdt' 
                  ? `$${usdBalance.toLocaleString('en-US', { minimumFractionDigits: 2 })}`
                  : `${usdtBalance.toLocaleString('en-US', { minimumFractionDigits: 2 })} USDT`
                }
              </div>
            </div>

            {/* Conversion Preview */}
            {amount && (
              <div className="bg-gray-50 rounded-lg p-4">
                <div className="flex items-center justify-between">
                  <div className="text-sm text-gray-600">
                    {conversionType === 'usd-to-usdt' ? 'You will receive' : 'You will receive'}
                  </div>
                  <div className="text-lg font-semibold text-gray-900">
                    {conversionType === 'usd-to-usdt' 
                      ? `${convertedAmount} USDT`
                      : `$${convertedAmount}`
                    }
                  </div>
                </div>
                <div className="text-xs text-gray-500 mt-1">
                  Exchange rate: 1 {conversionType === 'usd-to-usdt' ? 'USD' : 'USDT'} = {exchangeRate.toFixed(4)} {conversionType === 'usd-to-usdt' ? 'USDT' : 'USD'}
                </div>
              </div>
            )}

            {/* Convert Button */}
            <button
              onClick={handleConversion}
              disabled={!amount || parseFloat(amount) <= 0 || isConverting}
              className="w-full bg-primary-600 text-white py-3 px-4 rounded-lg font-semibold hover:bg-primary-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center space-x-2"
            >
              {isConverting ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
                  <span>Converting...</span>
                </>
              ) : (
                <>
                  <ArrowRightLeft className="w-4 h-4" />
                  <span>Convert Now</span>
                </>
              )}
            </button>
          </div>
        </div>
      </motion.div>

      {/* Wallet Address */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">USDT Wallet Address</h2>
        
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Your USDT Wallet Address
            </label>
            <div className="flex items-center space-x-2">
              <input
                type="text"
                value={walletAddress}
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
              Use this address to receive USDT from other wallets or exchanges
            </p>
          </div>

          <div className="flex space-x-4">
            <button className="flex items-center space-x-2 px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 transition-colors">
              <Download className="w-4 h-4" />
              <span>Receive USDT</span>
            </button>
            <button className="flex items-center space-x-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors">
              <Send className="w-4 h-4" />
              <span>Send USDT</span>
            </button>
          </div>
        </div>
      </motion.div>

      {/* Supported Stablecoins */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Supported Stablecoins</h2>
        
        <div className="space-y-4">
          {stablecoins.map((coin, index) => (
            <div key={coin.symbol} className="flex items-center justify-between p-4 border border-gray-200 rounded-lg">
              <div className="flex items-center space-x-3">
                <div className="text-2xl">{coin.icon}</div>
                <div>
                  <h3 className="font-semibold text-gray-900">{coin.symbol}</h3>
                  <p className="text-sm text-gray-600">{coin.name}</p>
                </div>
              </div>
              <div className="text-right">
                <div className="text-lg font-semibold text-gray-900">
                  {coin.balance.toLocaleString('en-US', { minimumFractionDigits: 2 })} {coin.symbol}
                </div>
                <div className={`text-sm flex items-center space-x-1 ${
                  coin.change >= 0 ? 'text-success-600' : 'text-error-600'
                }`}>
                  {coin.change >= 0 ? (
                    <TrendingUp className="w-3 h-3" />
                  ) : (
                    <TrendingDown className="w-3 h-3" />
                  )}
                  <span>{coin.change >= 0 ? '+' : ''}{coin.change}%</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Recent Conversions */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.4 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Recent Conversions</h2>
          <a href="/dashboard/transactions" className="text-primary-600 hover:text-primary-700 text-sm font-medium">
            View All
          </a>
        </div>

        <div className="space-y-4">
          {recentConversions.map((conversion) => (
            <div key={conversion.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 bg-primary-100 rounded-full flex items-center justify-center">
                  <ArrowRightLeft className="w-5 h-5 text-primary-600" />
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">
                    {conversion.from} → {conversion.to}
                  </div>
                  <div className="text-xs text-gray-500">{conversion.time}</div>
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm font-semibold text-gray-900">
                  {conversion.amount.toLocaleString('en-US', { minimumFractionDigits: 2 })} {conversion.from}
                </div>
                <div className="flex items-center space-x-1">
                  <CheckCircle className="w-3 h-3 text-success-500" />
                  <span className="text-xs text-gray-500 capitalize">{conversion.status}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>
    </div>
  )
}
