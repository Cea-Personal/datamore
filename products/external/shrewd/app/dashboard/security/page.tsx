'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  Shield, 
  AlertTriangle, 
  CheckCircle, 
  XCircle, 
  Eye, 
  EyeOff, 
  Lock, 
  Smartphone, 
  Mail, 
  CreditCard, 
  Activity, 
  Clock, 
  DollarSign, 
  TrendingUp, 
  TrendingDown,
  AlertCircle,
  Info,
  ExternalLink
} from 'lucide-react'

export default function SecurityPage() {
  const [showSensitiveData, setShowSensitiveData] = useState(false)

  const securityScore = 95
  const riskLevel = 'Low'

  const securityChecks = [
    {
      id: 'kyc',
      name: 'KYC Verification',
      status: 'completed',
      description: 'Identity verification completed',
      icon: CheckCircle,
      color: 'text-success-500',
      bgColor: 'bg-success-100'
    },
    {
      id: 'aml',
      name: 'AML Screening',
      status: 'completed',
      description: 'Anti-money laundering checks passed',
      icon: CheckCircle,
      color: 'text-success-500',
      bgColor: 'bg-success-100'
    },
    {
      id: 'fraud',
      name: 'Fraud Detection',
      status: 'active',
      description: 'Real-time fraud monitoring enabled',
      icon: Activity,
      color: 'text-blue-500',
      bgColor: 'bg-blue-100'
    },
    {
      id: 'device',
      name: 'Device Verification',
      status: 'completed',
      description: 'Trusted device registered',
      icon: Smartphone,
      color: 'text-success-500',
      bgColor: 'bg-success-100'
    },
    {
      id: 'email',
      name: 'Email Verification',
      status: 'completed',
      description: 'Email address verified',
      icon: Mail,
      color: 'text-success-500',
      bgColor: 'bg-success-100'
    },
    {
      id: 'phone',
      name: 'Phone Verification',
      status: 'pending',
      description: 'Phone number verification pending',
      icon: Clock,
      color: 'text-warning-500',
      bgColor: 'bg-warning-100'
    }
  ]

  const recentActivities = [
    {
      id: 1,
      type: 'login',
      description: 'Successful login from trusted device',
      time: '2 hours ago',
      status: 'success',
      location: 'New York, NY',
      ip: '192.168.1.1'
    },
    {
      id: 2,
      type: 'transfer',
      description: 'Transfer to john@example.com',
      time: '5 hours ago',
      status: 'success',
      amount: 250.00,
      location: 'New York, NY'
    },
    {
      id: 3,
      type: 'conversion',
      description: 'USD to USDT conversion',
      time: '1 day ago',
      status: 'success',
      amount: 1000.00,
      location: 'New York, NY'
    },
    {
      id: 4,
      type: 'investment',
      description: 'Stock purchase: AAPL',
      time: '2 days ago',
      status: 'success',
      amount: 1500.00,
      location: 'New York, NY'
    },
    {
      id: 5,
      type: 'suspicious',
      description: 'Unusual login attempt blocked',
      time: '3 days ago',
      status: 'blocked',
      location: 'Unknown',
      ip: '203.0.113.1'
    }
  ]

  const fraudAlerts = [
    {
      id: 1,
      type: 'high_risk_transaction',
      severity: 'medium',
      description: 'Large transfer to new recipient',
      amount: 5000.00,
      time: '1 hour ago',
      status: 'reviewing'
    },
    {
      id: 2,
      type: 'unusual_pattern',
      severity: 'low',
      description: 'Multiple small transfers in short time',
      amount: 150.00,
      time: '3 hours ago',
      status: 'resolved'
    }
  ]

  const complianceStatus = {
    kyc: 'verified',
    aml: 'passed',
    sanctions: 'clear',
    pep: 'clear',
    lastUpdate: '2024-01-15'
  }

  const getActivityIcon = (type: string) => {
    switch (type) {
      case 'login':
        return <Lock className="w-4 h-4" />
      case 'transfer':
        return <DollarSign className="w-4 h-4" />
      case 'conversion':
        return <TrendingUp className="w-4 h-4" />
      case 'investment':
        return <TrendingUp className="w-4 h-4" />
      case 'suspicious':
        return <AlertTriangle className="w-4 h-4" />
      default:
        return <Activity className="w-4 h-4" />
    }
  }

  const getActivityColor = (status: string) => {
    switch (status) {
      case 'success':
        return 'text-success-600'
      case 'blocked':
        return 'text-error-600'
      case 'reviewing':
        return 'text-warning-600'
      default:
        return 'text-gray-600'
    }
  }

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'high':
        return 'text-error-600 bg-error-100'
      case 'medium':
        return 'text-warning-600 bg-warning-100'
      case 'low':
        return 'text-blue-600 bg-blue-100'
      default:
        return 'text-gray-600 bg-gray-100'
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Security & Compliance</h1>
        <p className="text-gray-600">Monitor your account security and compliance status</p>
      </div>

      {/* Security Overview */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Security Overview</h2>
          <div className="flex items-center space-x-2">
            <div className={`w-3 h-3 rounded-full ${
              riskLevel === 'Low' ? 'bg-success-500' : 
              riskLevel === 'Medium' ? 'bg-warning-500' : 'bg-error-500'
            }`}></div>
            <span className="text-sm font-medium text-gray-600">Risk Level: {riskLevel}</span>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="text-center">
            <div className="text-4xl font-bold text-gray-900 mb-2">{securityScore}%</div>
            <div className="text-sm text-gray-600">Security Score</div>
            <div className="w-full bg-gray-200 rounded-full h-2 mt-2">
              <div
                className="bg-success-500 h-2 rounded-full"
                style={{ width: `${securityScore}%` }}
              ></div>
            </div>
          </div>

          <div className="text-center">
            <div className="text-4xl font-bold text-gray-900 mb-2">5</div>
            <div className="text-sm text-gray-600">Active Alerts</div>
            <div className="text-xs text-warning-600 mt-1">2 require attention</div>
          </div>

          <div className="text-center">
            <div className="text-4xl font-bold text-gray-900 mb-2">24/7</div>
            <div className="text-sm text-gray-600">Monitoring</div>
            <div className="text-xs text-success-600 mt-1">Always protected</div>
          </div>
        </div>
      </motion.div>

      {/* Security Checks */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Security Checks</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {securityChecks.map((check) => {
            const Icon = check.icon
            return (
              <div key={check.id} className="flex items-center space-x-3 p-4 border border-gray-200 rounded-lg">
                <div className={`w-10 h-10 ${check.bgColor} rounded-full flex items-center justify-center`}>
                  <Icon className={`w-5 h-5 ${check.color}`} />
                </div>
                <div className="flex-1">
                  <h3 className="font-semibold text-gray-900">{check.name}</h3>
                  <p className="text-sm text-gray-600">{check.description}</p>
                </div>
                <div className={`text-xs font-medium px-2 py-1 rounded-full ${
                  check.status === 'completed' ? 'bg-success-100 text-success-800' :
                  check.status === 'active' ? 'bg-blue-100 text-blue-800' :
                  'bg-warning-100 text-warning-800'
                }`}>
                  {check.status}
                </div>
              </div>
            )
          })}
        </div>
      </motion.div>

      {/* Compliance Status */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Compliance Status</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">KYC Status</span>
              <div className="flex items-center space-x-2">
                <CheckCircle className="w-4 h-4 text-success-500" />
                <span className="text-sm text-success-600 capitalize">{complianceStatus.kyc}</span>
              </div>
            </div>
            
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">AML Screening</span>
              <div className="flex items-center space-x-2">
                <CheckCircle className="w-4 h-4 text-success-500" />
                <span className="text-sm text-success-600 capitalize">{complianceStatus.aml}</span>
              </div>
            </div>
            
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">Sanctions Check</span>
              <div className="flex items-center space-x-2">
                <CheckCircle className="w-4 h-4 text-success-500" />
                <span className="text-sm text-success-600 capitalize">{complianceStatus.sanctions}</span>
              </div>
            </div>
            
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-700">PEP Screening</span>
              <div className="flex items-center space-x-2">
                <CheckCircle className="w-4 h-4 text-success-500" />
                <span className="text-sm text-success-600 capitalize">{complianceStatus.pep}</span>
              </div>
            </div>
          </div>

          <div className="bg-gray-50 rounded-lg p-4">
            <h3 className="font-semibold text-gray-900 mb-2">Last Compliance Update</h3>
            <p className="text-sm text-gray-600 mb-4">
              Your compliance status was last updated on {complianceStatus.lastUpdate}
            </p>
            <button className="text-primary-600 hover:text-primary-700 text-sm font-medium flex items-center space-x-1">
              <span>View Full Report</span>
              <ExternalLink className="w-3 h-3" />
            </button>
          </div>
        </div>
      </motion.div>

      {/* Fraud Alerts */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Fraud Alerts</h2>
          <button className="text-primary-600 hover:text-primary-700 text-sm font-medium">
            View All
          </button>
        </div>

        <div className="space-y-4">
          {fraudAlerts.map((alert) => (
            <div key={alert.id} className="flex items-center justify-between p-4 border border-gray-200 rounded-lg">
              <div className="flex items-center space-x-3">
                <div className={`w-8 h-8 ${getSeverityColor(alert.severity).split(' ')[1]} rounded-full flex items-center justify-center`}>
                  <AlertTriangle className={`w-4 h-4 ${getSeverityColor(alert.severity).split(' ')[0]}`} />
                </div>
                <div>
                  <h3 className="font-semibold text-gray-900">{alert.description}</h3>
                  <p className="text-sm text-gray-600">
                    ${alert.amount.toFixed(2)} • {alert.time}
                  </p>
                </div>
              </div>
              <div className="text-right">
                <div className={`text-xs font-medium px-2 py-1 rounded-full ${
                  alert.status === 'resolved' ? 'bg-success-100 text-success-800' : 'bg-warning-100 text-warning-800'
                }`}>
                  {alert.status}
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Recent Activity */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.4 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Recent Activity</h2>
          <button className="text-primary-600 hover:text-primary-700 text-sm font-medium">
            View All
          </button>
        </div>

        <div className="space-y-4">
          {recentActivities.map((activity) => (
            <div key={activity.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
                  activity.status === 'success' ? 'bg-success-100' :
                  activity.status === 'blocked' ? 'bg-error-100' : 'bg-warning-100'
                }`}>
                  {getActivityIcon(activity.type)}
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">{activity.description}</div>
                  <div className="text-xs text-gray-500">
                    {activity.time} • {activity.location}
                    {activity.amount && ` • $${activity.amount.toFixed(2)}`}
                  </div>
                </div>
              </div>
              <div className={`text-xs font-medium ${
                activity.status === 'success' ? 'text-success-600' :
                activity.status === 'blocked' ? 'text-error-600' : 'text-warning-600'
              }`}>
                {activity.status}
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Security Tips */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.5 }}
        className="bg-blue-50 border border-blue-200 rounded-2xl p-6"
      >
        <h2 className="text-xl font-semibold text-blue-900 mb-6">Security Tips</h2>
        
        <div className="space-y-4">
          <div className="flex items-start space-x-3">
            <Info className="w-5 h-5 text-blue-600 mt-0.5" />
            <div>
              <h3 className="font-semibold text-blue-900">Enable Two-Factor Authentication</h3>
              <p className="text-sm text-blue-700">
                Add an extra layer of security to your account with 2FA
              </p>
            </div>
          </div>
          
          <div className="flex items-start space-x-3">
            <Info className="w-5 h-5 text-blue-600 mt-0.5" />
            <div>
              <h3 className="font-semibold text-blue-900">Monitor Your Account Regularly</h3>
              <p className="text-sm text-blue-700">
                Check your account activity and report any suspicious transactions
              </p>
            </div>
          </div>
          
          <div className="flex items-start space-x-3">
            <Info className="w-5 h-5 text-blue-600 mt-0.5" />
            <div>
              <h3 className="font-semibold text-blue-900">Keep Your Information Updated</h3>
              <p className="text-sm text-blue-700">
                Ensure your contact information is current for security notifications
              </p>
            </div>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
