'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  TrendingUp, 
  TrendingDown, 
  Search, 
  Filter, 
  Star, 
  Plus,
  Minus,
  BarChart3,
  PieChart,
  DollarSign,
  Calendar,
  ArrowUpRight,
  ArrowDownRight,
  Eye,
  EyeOff
} from 'lucide-react'

export default function InvestmentsPage() {
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('all')
  const [showBalances, setShowBalances] = useState(true)
  const [selectedAsset, setSelectedAsset] = useState(null)

  const categories = [
    { id: 'all', name: 'All', count: 12 },
    { id: 'stocks', name: 'Stocks', count: 8 },
    { id: 'etfs', name: 'ETFs', count: 3 },
    { id: 'bonds', name: 'Bonds', count: 1 },
    { id: 'commodities', name: 'Commodities', count: 0 }
  ]

  const investments = [
    {
      id: 1,
      symbol: 'AAPL',
      name: 'Apple Inc.',
      category: 'stocks',
      price: 150.25,
      change: 2.45,
      changePercent: 1.66,
      shares: 10,
      value: 1502.50,
      dayHigh: 152.10,
      dayLow: 148.90,
      volume: '45.2M',
      marketCap: '2.4T',
      pe: 28.5,
      dividend: 0.96,
      isFavorite: true
    },
    {
      id: 2,
      symbol: 'TSLA',
      name: 'Tesla Inc.',
      category: 'stocks',
      price: 245.80,
      change: -5.20,
      changePercent: -2.07,
      shares: 5,
      value: 1229.00,
      dayHigh: 252.30,
      dayLow: 240.15,
      volume: '78.5M',
      marketCap: '780B',
      pe: 45.2,
      dividend: 0.00,
      isFavorite: false
    },
    {
      id: 3,
      symbol: 'SPY',
      name: 'SPDR S&P 500 ETF',
      category: 'etfs',
      price: 425.67,
      change: 1.23,
      changePercent: 0.29,
      shares: 3,
      value: 1277.01,
      dayHigh: 427.45,
      dayLow: 423.12,
      volume: '52.1M',
      marketCap: '400B',
      pe: 22.1,
      dividend: 1.85,
      isFavorite: true
    },
    {
      id: 4,
      symbol: 'QQQ',
      name: 'Invesco QQQ Trust',
      category: 'etfs',
      price: 378.92,
      change: 0.88,
      changePercent: 0.23,
      shares: 2,
      value: 757.84,
      dayHigh: 380.15,
      dayLow: 376.50,
      volume: '28.7M',
      marketCap: '180B',
      pe: 25.3,
      dividend: 0.68,
      isFavorite: false
    },
    {
      id: 5,
      symbol: 'TLT',
      name: 'iShares 20+ Year Treasury Bond ETF',
      category: 'bonds',
      price: 98.45,
      change: 0.32,
      changePercent: 0.33,
      shares: 10,
      value: 984.50,
      dayHigh: 99.12,
      dayLow: 97.89,
      volume: '12.3M',
      marketCap: '8.5B',
      pe: 0,
      dividend: 2.85,
      isFavorite: false
    }
  ]

  const portfolioSummary = {
    totalValue: 5750.85,
    totalChange: 15.68,
    totalChangePercent: 0.27,
    dayChange: 2.45,
    dayChangePercent: 0.04
  }

  const filteredInvestments = investments.filter(investment => {
    const matchesSearch = investment.symbol.toLowerCase().includes(searchTerm.toLowerCase()) ||
                         investment.name.toLowerCase().includes(searchTerm.toLowerCase())
    const matchesCategory = selectedCategory === 'all' || investment.category === selectedCategory
    return matchesSearch && matchesCategory
  })

  const handleBuy = (asset: any) => {
    setSelectedAsset(asset)
    // Open buy modal
  }

  const handleSell = (asset: any) => {
    setSelectedAsset(asset)
    // Open sell modal
  }

  const toggleFavorite = (id: number) => {
    // Toggle favorite status
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Investments</h1>
          <p className="text-gray-600">Manage your investment portfolio</p>
        </div>
        <div className="flex items-center space-x-4">
          <button
            onClick={() => setShowBalances(!showBalances)}
            className="flex items-center space-x-2 text-gray-600 hover:text-gray-900"
          >
            {showBalances ? <Eye className="w-5 h-5" /> : <EyeOff className="w-5 h-5" />}
            <span>{showBalances ? 'Hide' : 'Show'} Values</span>
          </button>
          <button className="flex items-center space-x-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors">
            <Plus className="w-4 h-4" />
            <span>Add Investment</span>
          </button>
        </div>
      </div>

      {/* Portfolio Summary */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Portfolio Summary</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6">
          <div className="text-center">
            <div className="text-3xl font-bold text-gray-900 mb-2">
              {showBalances ? `$${portfolioSummary.totalValue.toLocaleString('en-US', { minimumFractionDigits: 2 })}` : '••••••'}
            </div>
            <div className="text-sm text-gray-600">Total Value</div>
          </div>

          <div className="text-center">
            <div className={`text-2xl font-bold mb-2 ${
              portfolioSummary.totalChange >= 0 ? 'text-success-600' : 'text-error-600'
            }`}>
              {showBalances ? `$${portfolioSummary.totalChange.toFixed(2)}` : '••••'}
            </div>
            <div className="text-sm text-gray-600">Total Gain/Loss</div>
          </div>

          <div className="text-center">
            <div className={`text-2xl font-bold mb-2 ${
              portfolioSummary.totalChangePercent >= 0 ? 'text-success-600' : 'text-error-600'
            }`}>
              {showBalances ? `${portfolioSummary.totalChangePercent >= 0 ? '+' : ''}${portfolioSummary.totalChangePercent.toFixed(2)}%` : '•••'}
            </div>
            <div className="text-sm text-gray-600">Total Return</div>
          </div>

          <div className="text-center">
            <div className={`text-2xl font-bold mb-2 ${
              portfolioSummary.dayChange >= 0 ? 'text-success-600' : 'text-error-600'
            }`}>
              {showBalances ? `$${portfolioSummary.dayChange.toFixed(2)}` : '••••'}
            </div>
            <div className="text-sm text-gray-600">Day Change</div>
          </div>
        </div>
      </motion.div>

      {/* Search and Filters */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex flex-col md:flex-row gap-4">
          <div className="flex-1">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
              <input
                type="text"
                placeholder="Search investments..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-10 pr-4 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
              />
            </div>
          </div>
          
          <div className="flex space-x-2">
            {categories.map((category) => (
              <button
                key={category.id}
                onClick={() => setSelectedCategory(category.id)}
                className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                  selectedCategory === category.id
                    ? 'bg-primary-600 text-white'
                    : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
                }`}
              >
                {category.name} ({category.count})
              </button>
            ))}
          </div>
        </div>
      </motion.div>

      {/* Investments List */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg overflow-hidden"
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-gray-50">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Symbol
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Price
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Change
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Shares
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Value
                </th>
                <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase tracking-wider">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-200">
              {filteredInvestments.map((investment) => (
                <tr key={investment.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="flex items-center">
                      <div className="flex-shrink-0 h-10 w-10">
                        <div className="h-10 w-10 rounded-full bg-gray-200 flex items-center justify-center">
                          <span className="text-sm font-medium text-gray-700">
                            {investment.symbol.charAt(0)}
                          </span>
                        </div>
                      </div>
                      <div className="ml-4">
                        <div className="text-sm font-medium text-gray-900 flex items-center space-x-2">
                          <span>{investment.symbol}</span>
                          <button
                            onClick={() => toggleFavorite(investment.id)}
                            className="text-gray-400 hover:text-yellow-500"
                          >
                            <Star className={`w-4 h-4 ${investment.isFavorite ? 'fill-current text-yellow-500' : ''}`} />
                          </button>
                        </div>
                        <div className="text-sm text-gray-500">{investment.name}</div>
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">
                      {showBalances ? `$${investment.price.toFixed(2)}` : '••••'}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className={`text-sm font-medium flex items-center space-x-1 ${
                      investment.change >= 0 ? 'text-success-600' : 'text-error-600'
                    }`}>
                      {investment.change >= 0 ? (
                        <ArrowUpRight className="w-4 h-4" />
                      ) : (
                        <ArrowDownRight className="w-4 h-4" />
                      )}
                      <span>
                        {showBalances ? `$${Math.abs(investment.change).toFixed(2)} (${investment.changePercent.toFixed(2)}%)` : '••••'}
                      </span>
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm text-gray-900">
                      {showBalances ? investment.shares : '•••'}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap">
                    <div className="text-sm font-medium text-gray-900">
                      {showBalances ? `$${investment.value.toFixed(2)}` : '••••'}
                    </div>
                  </td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium">
                    <div className="flex space-x-2">
                      <button
                        onClick={() => handleBuy(investment)}
                        className="text-success-600 hover:text-success-900 flex items-center space-x-1"
                      >
                        <Plus className="w-4 h-4" />
                        <span>Buy</span>
                      </button>
                      <button
                        onClick={() => handleSell(investment)}
                        className="text-error-600 hover:text-error-900 flex items-center space-x-1"
                      >
                        <Minus className="w-4 h-4" />
                        <span>Sell</span>
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </motion.div>

      {/* Market Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="grid grid-cols-1 lg:grid-cols-2 gap-6"
      >
        <div className="bg-white rounded-2xl shadow-lg p-6">
          <h2 className="text-xl font-semibold text-gray-900 mb-6">Top Movers</h2>
          <div className="space-y-4">
            {investments.slice(0, 3).map((investment) => (
              <div key={investment.id} className="flex items-center justify-between">
                <div className="flex items-center space-x-3">
                  <div className="w-8 h-8 bg-gray-200 rounded-full flex items-center justify-center">
                    <span className="text-xs font-medium text-gray-700">
                      {investment.symbol.charAt(0)}
                    </span>
                  </div>
                  <div>
                    <div className="text-sm font-medium text-gray-900">{investment.symbol}</div>
                    <div className="text-xs text-gray-500">{investment.name}</div>
                  </div>
                </div>
                <div className={`text-sm font-medium ${
                  investment.change >= 0 ? 'text-success-600' : 'text-error-600'
                }`}>
                  {investment.change >= 0 ? '+' : ''}{investment.changePercent.toFixed(2)}%
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <h2 className="text-xl font-semibold text-gray-900 mb-6">Market News</h2>
          <div className="space-y-4">
            <div className="border-l-4 border-primary-500 pl-4">
              <h3 className="text-sm font-medium text-gray-900">Tech Stocks Rally</h3>
              <p className="text-xs text-gray-600 mt-1">
                Major tech companies see gains as earnings season approaches
              </p>
            </div>
            <div className="border-l-4 border-success-500 pl-4">
              <h3 className="text-sm font-medium text-gray-900">ETF Inflows Surge</h3>
              <p className="text-xs text-gray-600 mt-1">
                Investors continue to favor low-cost index funds
              </p>
            </div>
            <div className="border-l-4 border-warning-500 pl-4">
              <h3 className="text-sm font-medium text-gray-900">Bond Yields Rise</h3>
              <p className="text-xs text-gray-600 mt-1">
                Treasury yields increase as inflation concerns persist
              </p>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
