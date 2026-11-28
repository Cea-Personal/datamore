'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  Send, 
  Download, 
  Search, 
  User, 
  Mail, 
  Phone, 
  DollarSign, 
  ArrowRight, 
  Clock, 
  CheckCircle, 
  XCircle,
  AlertCircle,
  Copy,
  QrCode,
  History,
  Plus
} from 'lucide-react'

export default function TransfersPage() {
  const [activeTab, setActiveTab] = useState('send')
  const [transferAmount, setTransferAmount] = useState('')
  const [recipientEmail, setRecipientEmail] = useState('')
  const [transferNote, setTransferNote] = useState('')
  const [isProcessing, setIsProcessing] = useState(false)

  const recentTransfers = [
    {
      id: 1,
      type: 'sent',
      recipient: 'john@example.com',
      amount: 250.00,
      note: 'Dinner split',
      date: '2024-01-15',
      status: 'completed',
      time: '2:30 PM'
    },
    {
      id: 2,
      type: 'received',
      recipient: 'sarah@example.com',
      amount: 150.00,
      note: 'Rent payment',
      date: '2024-01-14',
      status: 'completed',
      time: '10:15 AM'
    },
    {
      id: 3,
      type: 'sent',
      recipient: 'mike@example.com',
      amount: 75.00,
      note: 'Coffee money',
      date: '2024-01-13',
      status: 'pending',
      time: '4:45 PM'
    },
    {
      id: 4,
      type: 'received',
      recipient: 'alex@example.com',
      amount: 500.00,
      note: 'Freelance payment',
      date: '2024-01-12',
      status: 'completed',
      time: '9:20 AM'
    }
  ]

  const contacts = [
    { name: 'John Doe', email: 'john@example.com', avatar: 'JD', lastTransfer: '2 days ago' },
    { name: 'Sarah Wilson', email: 'sarah@example.com', avatar: 'SW', lastTransfer: '1 week ago' },
    { name: 'Mike Johnson', email: 'mike@example.com', avatar: 'MJ', lastTransfer: '3 days ago' },
    { name: 'Alex Brown', email: 'alex@example.com', avatar: 'AB', lastTransfer: '5 days ago' },
  ]

  const handleSendTransfer = async () => {
    if (!transferAmount || !recipientEmail) return
    
    setIsProcessing(true)
    // Simulate API call
    await new Promise(resolve => setTimeout(resolve, 2000))
    setIsProcessing(false)
    
    // Reset form
    setTransferAmount('')
    setRecipientEmail('')
    setTransferNote('')
  }

  const handleQuickTransfer = (contact: any) => {
    setRecipientEmail(contact.email)
    setActiveTab('send')
  }

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="w-4 h-4 text-success-500" />
      case 'pending':
        return <Clock className="w-4 h-4 text-warning-500" />
      case 'failed':
        return <XCircle className="w-4 h-4 text-error-500" />
      default:
        return <AlertCircle className="w-4 h-4 text-gray-500" />
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'text-success-600'
      case 'pending':
        return 'text-warning-600'
      case 'failed':
        return 'text-error-600'
      default:
        return 'text-gray-600'
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Transfers</h1>
        <p className="text-gray-600">Send and receive money instantly</p>
      </div>

      {/* Transfer Tabs */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex space-x-1 mb-6">
          <button
            onClick={() => setActiveTab('send')}
            className={`flex-1 py-2 px-4 rounded-lg text-sm font-medium transition-colors ${
              activeTab === 'send'
                ? 'bg-primary-600 text-white'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            <Send className="w-4 h-4 inline mr-2" />
            Send Money
          </button>
          <button
            onClick={() => setActiveTab('receive')}
            className={`flex-1 py-2 px-4 rounded-lg text-sm font-medium transition-colors ${
              activeTab === 'receive'
                ? 'bg-primary-600 text-white'
                : 'text-gray-600 hover:text-gray-900'
            }`}
          >
            <Download className="w-4 h-4 inline mr-2" />
            Receive Money
          </button>
        </div>

        {activeTab === 'send' && (
          <div className="space-y-6">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Recipient Email
              </label>
              <div className="relative">
                <Mail className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
                <input
                  type="email"
                  value={recipientEmail}
                  onChange={(e) => setRecipientEmail(e.target.value)}
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  placeholder="Enter recipient's email"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Amount
              </label>
              <div className="relative">
                <DollarSign className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 w-5 h-5" />
                <input
                  type="number"
                  value={transferAmount}
                  onChange={(e) => setTransferAmount(e.target.value)}
                  className="w-full pl-10 pr-4 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  placeholder="0.00"
                  step="0.01"
                  min="0"
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">
                Note (Optional)
              </label>
              <input
                type="text"
                value={transferNote}
                onChange={(e) => setTransferNote(e.target.value)}
                className="w-full px-3 py-3 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                placeholder="What's this for?"
              />
            </div>

            <button
              onClick={handleSendTransfer}
              disabled={!transferAmount || !recipientEmail || isProcessing}
              className="w-full bg-primary-600 text-white py-3 px-4 rounded-lg font-semibold hover:bg-primary-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center space-x-2"
            >
              {isProcessing ? (
                <>
                  <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-white"></div>
                  <span>Processing...</span>
                </>
              ) : (
                <>
                  <Send className="w-4 h-4" />
                  <span>Send Money</span>
                </>
              )}
            </button>
          </div>
        )}

        {activeTab === 'receive' && (
          <div className="text-center space-y-6">
            <div className="w-32 h-32 bg-gray-100 rounded-full flex items-center justify-center mx-auto">
              <QrCode className="w-16 h-16 text-gray-400" />
            </div>
            
            <div>
              <h3 className="text-lg font-semibold text-gray-900 mb-2">Your QR Code</h3>
              <p className="text-gray-600 mb-4">
                Share this QR code or your email address to receive money
              </p>
              <div className="bg-gray-50 rounded-lg p-4">
                <div className="text-sm text-gray-600 mb-1">Your email address:</div>
                <div className="flex items-center space-x-2">
                  <span className="font-mono text-gray-900">user@shrewd.com</span>
                  <button
                    onClick={() => navigator.clipboard.writeText('user@shrewd.com')}
                    className="text-gray-400 hover:text-gray-600"
                  >
                    <Copy className="w-4 h-4" />
                  </button>
                </div>
              </div>
            </div>

            <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
              <div className="flex items-center space-x-2 mb-2">
                <AlertCircle className="w-5 h-5 text-blue-600" />
                <span className="text-sm font-medium text-blue-800">Receiving Money</span>
              </div>
              <p className="text-sm text-blue-700">
                Money sent to your email will be automatically added to your USD account.
                No fees for receiving money!
              </p>
            </div>
          </div>
        )}
      </motion.div>

      {/* Quick Contacts */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Quick Transfer</h2>
          <button className="text-primary-600 hover:text-primary-700 text-sm font-medium">
            <Plus className="w-4 h-4 inline mr-1" />
            Add Contact
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {contacts.map((contact, index) => (
            <button
              key={index}
              onClick={() => handleQuickTransfer(contact)}
              className="flex items-center space-x-3 p-3 rounded-lg hover:bg-gray-50 transition-colors"
            >
              <div className="w-10 h-10 bg-primary-100 rounded-full flex items-center justify-center">
                <span className="text-sm font-medium text-primary-600">{contact.avatar}</span>
              </div>
              <div className="flex-1 text-left">
                <div className="text-sm font-medium text-gray-900">{contact.name}</div>
                <div className="text-xs text-gray-500">{contact.lastTransfer}</div>
              </div>
              <ArrowRight className="w-4 h-4 text-gray-400" />
            </button>
          ))}
        </div>
      </motion.div>

      {/* Recent Transfers */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-semibold text-gray-900">Recent Transfers</h2>
          <button className="text-primary-600 hover:text-primary-700 text-sm font-medium flex items-center space-x-1">
            <History className="w-4 h-4" />
            <span>View All</span>
          </button>
        </div>

        <div className="space-y-4">
          {recentTransfers.map((transfer) => (
            <div key={transfer.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center ${
                  transfer.type === 'sent' ? 'bg-error-100' : 'bg-success-100'
                }`}>
                  {transfer.type === 'sent' ? (
                    <Send className="w-5 h-5 text-error-600" />
                  ) : (
                    <Download className="w-5 h-5 text-success-600" />
                  )}
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">
                    {transfer.type === 'sent' ? 'Sent to' : 'Received from'} {transfer.recipient}
                  </div>
                  <div className="text-xs text-gray-500">
                    {transfer.date} at {transfer.time}
                    {transfer.note && ` • ${transfer.note}`}
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className={`text-sm font-semibold ${
                  transfer.type === 'sent' ? 'text-error-600' : 'text-success-600'
                }`}>
                  {transfer.type === 'sent' ? '-' : '+'}${transfer.amount.toFixed(2)}
                </div>
                <div className={`text-xs flex items-center space-x-1 ${getStatusColor(transfer.status)}`}>
                  {getStatusIcon(transfer.status)}
                  <span className="capitalize">{transfer.status}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Transfer Limits */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-blue-50 border border-blue-200 rounded-2xl p-6"
      >
        <h2 className="text-xl font-semibold text-blue-900 mb-4">Transfer Limits</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="text-center">
            <div className="text-2xl font-bold text-blue-900">$1,000</div>
            <div className="text-sm text-blue-700">Daily Limit</div>
          </div>
          <div className="text-center">
            <div className="text-2xl font-bold text-blue-900">$5,000</div>
            <div className="text-sm text-blue-700">Monthly Limit</div>
          </div>
          <div className="text-center">
            <div className="text-2xl font-bold text-blue-900">$0</div>
            <div className="text-sm text-blue-700">Transfer Fees</div>
          </div>
        </div>
        <p className="text-sm text-blue-700 mt-4">
          Limits may be increased after completing additional verification steps.
        </p>
      </motion.div>
    </div>
  )
}
