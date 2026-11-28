'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  PiggyBank, 
  TrendingUp, 
  Shield, 
  Target, 
  Edit3, 
  Save, 
  X,
  DollarSign,
  Percent,
  Calendar,
  AlertCircle,
  CheckCircle
} from 'lucide-react'

export default function SavingsPage() {
  const [isEditing, setIsEditing] = useState(false)
  const [savingsAllocation, setSavingsAllocation] = useState({
    emergency: 30,
    investment: 40,
    spending: 20,
    goals: 10
  })
  const [totalIncome, setTotalIncome] = useState(5000)
  const [isSaving, setIsSaving] = useState(false)

  const savingsCategories = [
    {
      id: 'emergency',
      name: 'Emergency Fund',
      description: 'For unexpected expenses and financial security',
      icon: Shield,
      color: 'bg-red-500',
      recommended: 20
    },
    {
      id: 'investment',
      name: 'Investment Fund',
      description: 'For long-term wealth building and growth',
      icon: TrendingUp,
      color: 'bg-green-500',
      recommended: 30
    },
    {
      id: 'spending',
      name: 'Spending Money',
      description: 'For daily expenses and discretionary spending',
      icon: DollarSign,
      color: 'bg-blue-500',
      recommended: 30
    },
    {
      id: 'goals',
      name: 'Goals & Dreams',
      description: 'For specific financial goals and aspirations',
      icon: Target,
      color: 'bg-purple-500',
      recommended: 20
    }
  ]

  const totalAllocation = Object.values(savingsAllocation).reduce((sum, value) => sum + value, 0)
  const isValidAllocation = totalAllocation === 100

  const handleAllocationChange = (category: string, value: number) => {
    setSavingsAllocation(prev => ({
      ...prev,
      [category]: value
    }))
  }

  const handleSave = async () => {
    if (!isValidAllocation) return
    
    setIsSaving(true)
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 1000))
    setIsSaving(false)
    setIsEditing(false)
  }

  const calculateAmount = (percentage: number) => {
    return (totalIncome * percentage) / 100
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Savings Allocation</h1>
          <p className="text-gray-600">Set how you want to allocate your USD income</p>
        </div>
        <button
          onClick={() => setIsEditing(!isEditing)}
          className="flex items-center space-x-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
        >
          {isEditing ? <X className="w-4 h-4" /> : <Edit3 className="w-4 h-4" />}
          <span>{isEditing ? 'Cancel' : 'Edit Allocation'}</span>
        </button>
      </div>

      {/* Income Input */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-4">Monthly Income</h2>
        <div className="flex items-center space-x-4">
          <div className="flex-1">
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Enter your monthly USD income
            </label>
            <div className="relative">
              <DollarSign className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
              <input
                type="number"
                value={totalIncome}
                onChange={(e) => setTotalIncome(Number(e.target.value))}
                className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                placeholder="5000"
              />
            </div>
          </div>
          <div className="text-sm text-gray-500">
            <div>Total: ${totalIncome.toLocaleString()}</div>
            <div>Per week: ${(totalIncome / 4).toLocaleString()}</div>
          </div>
        </div>
      </motion.div>

      {/* Allocation Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Allocation Overview</h2>
          <div className="flex items-center space-x-2">
            <div className={`w-3 h-3 rounded-full ${isValidAllocation ? 'bg-success-500' : 'bg-error-500'}`}></div>
            <span className={`text-sm font-medium ${isValidAllocation ? 'text-success-600' : 'text-error-600'}`}>
              {totalAllocation}% allocated
            </span>
          </div>
        </div>

        <div className="space-y-4">
          {savingsCategories.map((category, index) => {
            const Icon = category.icon
            const percentage = savingsAllocation[category.id as keyof typeof savingsAllocation]
            const amount = calculateAmount(percentage)
            
            return (
              <div key={category.id} className="border border-gray-200 rounded-xl p-4">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center space-x-3">
                    <div className={`w-10 h-10 ${category.color} rounded-full flex items-center justify-center`}>
                      <Icon className="w-5 h-5 text-white" />
                    </div>
                    <div>
                      <h3 className="font-semibold text-gray-900">{category.name}</h3>
                      <p className="text-sm text-gray-600">{category.description}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-lg font-bold text-gray-900">
                      ${amount.toLocaleString('en-US', { minimumFractionDigits: 2 })}
                    </div>
                    <div className="text-sm text-gray-500">{percentage}%</div>
                  </div>
                </div>

                {isEditing && (
                  <div className="mt-4">
                    <div className="flex items-center space-x-4">
                      <div className="flex-1">
                        <input
                          type="range"
                          min="0"
                          max="100"
                          value={percentage}
                          onChange={(e) => handleAllocationChange(category.id, Number(e.target.value))}
                          className="w-full h-2 bg-gray-200 rounded-lg appearance-none cursor-pointer slider"
                        />
                      </div>
                      <div className="w-20">
                        <input
                          type="number"
                          min="0"
                          max="100"
                          value={percentage}
                          onChange={(e) => handleAllocationChange(category.id, Number(e.target.value))}
                          className="w-full px-2 py-1 border border-gray-300 rounded text-center"
                        />
                      </div>
                      <span className="text-sm text-gray-500">%</span>
                    </div>
                    <div className="flex items-center space-x-2 mt-2">
                      <span className="text-xs text-gray-500">Recommended: {category.recommended}%</span>
                      {percentage === category.recommended && (
                        <CheckCircle className="w-3 h-3 text-success-500" />
                      )}
                    </div>
                  </div>
                )}

                {/* Progress Bar */}
                <div className="mt-3">
                  <div className="w-full bg-gray-200 rounded-full h-2">
                    <div
                      className={`h-2 rounded-full ${category.color}`}
                      style={{ width: `${percentage}%` }}
                    ></div>
                  </div>
                </div>
              </div>
            )
          })}
        </div>

        {!isValidAllocation && (
          <div className="mt-4 p-4 bg-error-50 border border-error-200 rounded-lg">
            <div className="flex items-center space-x-2">
              <AlertCircle className="w-5 h-5 text-error-600" />
              <span className="text-sm text-error-800">
                Total allocation must equal 100%. Currently at {totalAllocation}%.
              </span>
            </div>
          </div>
        )}

        {isEditing && (
          <div className="mt-6 flex justify-end space-x-4">
            <button
              onClick={() => setIsEditing(false)}
              className="px-4 py-2 text-gray-600 hover:text-gray-800 transition-colors"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={!isValidAllocation || isSaving}
              className="flex items-center space-x-2 px-6 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors disabled:opacity-50"
            >
              <Save className="w-4 h-4" />
              <span>{isSaving ? 'Saving...' : 'Save Allocation'}</span>
            </button>
          </div>
        )}
      </motion.div>

      {/* Savings Goals */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Savings Goals</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="space-y-4">
            <h3 className="font-semibold text-gray-900">Emergency Fund</h3>
            <div className="bg-red-50 border border-red-200 rounded-lg p-4">
              <div className="flex justify-between items-center mb-2">
                <span className="text-sm font-medium text-red-800">Target: 6 months expenses</span>
                <span className="text-sm text-red-600">$15,000</span>
              </div>
              <div className="w-full bg-red-200 rounded-full h-2">
                <div className="bg-red-500 h-2 rounded-full" style={{ width: '60%' }}></div>
              </div>
              <div className="text-xs text-red-600 mt-1">$9,000 saved (60%)</div>
            </div>
          </div>

          <div className="space-y-4">
            <h3 className="font-semibold text-gray-900">Investment Fund</h3>
            <div className="bg-green-50 border border-green-200 rounded-lg p-4">
              <div className="flex justify-between items-center mb-2">
                <span className="text-sm font-medium text-green-800">Target: $50,000</span>
                <span className="text-sm text-green-600">$20,000</span>
              </div>
              <div className="w-full bg-green-200 rounded-full h-2">
                <div className="bg-green-500 h-2 rounded-full" style={{ width: '40%' }}></div>
              </div>
              <div className="text-xs text-green-600 mt-1">$20,000 saved (40%)</div>
            </div>
          </div>
        </div>
      </motion.div>

      {/* Tips */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-blue-50 border border-blue-200 rounded-2xl p-6"
      >
        <h2 className="text-xl font-semibold text-blue-900 mb-4">Savings Tips</h2>
        <div className="space-y-3">
          <div className="flex items-start space-x-3">
            <div className="w-6 h-6 bg-blue-600 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5">
              <span className="text-white text-xs font-bold">1</span>
            </div>
            <p className="text-sm text-blue-800">
              Start with the 50/30/20 rule: 50% needs, 30% wants, 20% savings and debt repayment.
            </p>
          </div>
          <div className="flex items-start space-x-3">
            <div className="w-6 h-6 bg-blue-600 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5">
              <span className="text-white text-xs font-bold">2</span>
            </div>
            <p className="text-sm text-blue-800">
              Build an emergency fund that covers 3-6 months of expenses before investing.
            </p>
          </div>
          <div className="flex items-start space-x-3">
            <div className="w-6 h-6 bg-blue-600 rounded-full flex items-center justify-center flex-shrink-0 mt-0.5">
              <span className="text-white text-xs font-bold">3</span>
            </div>
            <p className="text-sm text-blue-800">
              Automate your savings to make it easier to stick to your allocation plan.
            </p>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
