'use client'

import { useState } from 'react'
import { motion } from 'framer-motion'
import { 
  Users, 
  Gift, 
  Copy, 
  Share2, 
  Download, 
  Mail, 
  MessageCircle, 
  Twitter, 
  Facebook, 
  Linkedin,
  CheckCircle,
  Clock,
  DollarSign,
  TrendingUp,
  Star,
  Award,
  Target
} from 'lucide-react'

export default function ReferralsPage() {
  const [referralCode, setReferralCode] = useState('SHREWD2024')
  const [referralLink, setReferralLink] = useState('https://shrewd.com/invite/SHREWD2024')
  const [isCopied, setIsCopied] = useState(false)

  const referralStats = {
    totalReferrals: 12,
    successfulSignups: 8,
    pendingReferrals: 4,
    totalEarnings: 240.00,
    thisMonthEarnings: 80.00
  }

  const referralRewards = [
    {
      tier: 'Bronze',
      referrals: 0,
      required: 5,
      reward: '$10',
      color: 'bg-yellow-500',
      description: 'Earn $10 for each successful referral'
    },
    {
      tier: 'Silver',
      referrals: 8,
      required: 10,
      reward: '$15',
      color: 'bg-gray-400',
      description: 'Earn $15 for each successful referral'
    },
    {
      tier: 'Gold',
      referrals: 8,
      required: 25,
      reward: '$25',
      color: 'bg-yellow-600',
      description: 'Earn $25 for each successful referral'
    },
    {
      tier: 'Platinum',
      referrals: 8,
      required: 50,
      reward: '$50',
      color: 'bg-purple-600',
      description: 'Earn $50 for each successful referral'
    }
  ]

  const recentReferrals = [
    {
      id: 1,
      name: 'Sarah Johnson',
      email: 'sarah@example.com',
      signupDate: '2024-01-15',
      status: 'completed',
      reward: 15.00,
      avatar: 'SJ'
    },
    {
      id: 2,
      name: 'Mike Chen',
      email: 'mike@example.com',
      signupDate: '2024-01-14',
      status: 'completed',
      reward: 15.00,
      avatar: 'MC'
    },
    {
      id: 3,
      name: 'Alex Brown',
      email: 'alex@example.com',
      signupDate: '2024-01-13',
      status: 'pending',
      reward: 0.00,
      avatar: 'AB'
    },
    {
      id: 4,
      name: 'Emma Wilson',
      email: 'emma@example.com',
      signupDate: '2024-01-12',
      status: 'completed',
      reward: 15.00,
      avatar: 'EW'
    }
  ]

  const handleCopyCode = () => {
    navigator.clipboard.writeText(referralCode)
    setIsCopied(true)
    setTimeout(() => setIsCopied(false), 2000)
  }

  const handleCopyLink = () => {
    navigator.clipboard.writeText(referralLink)
    setIsCopied(true)
    setTimeout(() => setIsCopied(false), 2000)
  }

  const handleShare = (platform: string) => {
    const message = `Join me on Shrewd - the smart investment platform! Use my referral code: ${referralCode}`
    const url = referralLink
    
    let shareUrl = ''
    switch (platform) {
      case 'twitter':
        shareUrl = `https://twitter.com/intent/tweet?text=${encodeURIComponent(message)}&url=${encodeURIComponent(url)}`
        break
      case 'facebook':
        shareUrl = `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`
        break
      case 'linkedin':
        shareUrl = `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}`
        break
      case 'email':
        shareUrl = `mailto:?subject=${encodeURIComponent('Join me on Shrewd')}&body=${encodeURIComponent(message + '\n\n' + url)}`
        break
    }
    
    if (shareUrl) {
      window.open(shareUrl, '_blank')
    }
  }

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'completed':
        return <CheckCircle className="w-4 h-4 text-success-500" />
      case 'pending':
        return <Clock className="w-4 h-4 text-warning-500" />
      default:
        return <Clock className="w-4 h-4 text-gray-500" />
    }
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'completed':
        return 'text-success-600'
      case 'pending':
        return 'text-warning-600'
      default:
        return 'text-gray-600'
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Referral Program</h1>
        <p className="text-gray-600">Earn rewards by inviting friends to Shrewd</p>
      </div>

      {/* Referral Stats */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="grid grid-cols-1 md:grid-cols-4 gap-6"
      >
        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="w-10 h-10 bg-primary-100 rounded-full flex items-center justify-center">
              <Users className="w-5 h-5 text-primary-600" />
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">{referralStats.totalReferrals}</div>
          <div className="text-sm text-gray-600">Total Referrals</div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="w-10 h-10 bg-success-100 rounded-full flex items-center justify-center">
              <CheckCircle className="w-5 h-5 text-success-600" />
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">{referralStats.successfulSignups}</div>
          <div className="text-sm text-gray-600">Successful Signups</div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="w-10 h-10 bg-warning-100 rounded-full flex items-center justify-center">
              <Clock className="w-5 h-5 text-warning-600" />
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">{referralStats.pendingReferrals}</div>
          <div className="text-sm text-gray-600">Pending</div>
        </div>

        <div className="bg-white rounded-2xl shadow-lg p-6">
          <div className="flex items-center justify-between mb-4">
            <div className="w-10 h-10 bg-green-100 rounded-full flex items-center justify-center">
              <DollarSign className="w-5 h-5 text-green-600" />
            </div>
          </div>
          <div className="text-2xl font-bold text-gray-900">${referralStats.totalEarnings.toFixed(2)}</div>
          <div className="text-sm text-gray-600">Total Earnings</div>
        </div>
      </motion.div>

      {/* Referral Code & Link */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Your Referral Code</h2>
        
        <div className="space-y-6">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Referral Code
            </label>
            <div className="flex items-center space-x-2">
              <input
                type="text"
                value={referralCode}
                readOnly
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono text-lg font-bold"
              />
              <button
                onClick={handleCopyCode}
                className="flex items-center space-x-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
              >
                <Copy className="w-4 h-4" />
                <span>{isCopied ? 'Copied!' : 'Copy'}</span>
              </button>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Referral Link
            </label>
            <div className="flex items-center space-x-2">
              <input
                type="text"
                value={referralLink}
                readOnly
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg bg-gray-50 font-mono text-sm"
              />
              <button
                onClick={handleCopyLink}
                className="flex items-center space-x-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
              >
                <Copy className="w-4 h-4" />
                <span>{isCopied ? 'Copied!' : 'Copy'}</span>
              </button>
            </div>
          </div>

          {/* Share Buttons */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">
              Share Your Referral
            </label>
            <div className="flex space-x-2">
              <button
                onClick={() => handleShare('twitter')}
                className="flex items-center space-x-2 px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors"
              >
                <Twitter className="w-4 h-4" />
                <span>Twitter</span>
              </button>
              <button
                onClick={() => handleShare('facebook')}
                className="flex items-center space-x-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
              >
                <Facebook className="w-4 h-4" />
                <span>Facebook</span>
              </button>
              <button
                onClick={() => handleShare('linkedin')}
                className="flex items-center space-x-2 px-4 py-2 bg-blue-700 text-white rounded-lg hover:bg-blue-800 transition-colors"
              >
                <Linkedin className="w-4 h-4" />
                <span>LinkedIn</span>
              </button>
              <button
                onClick={() => handleShare('email')}
                className="flex items-center space-x-2 px-4 py-2 bg-gray-600 text-white rounded-lg hover:bg-gray-700 transition-colors"
              >
                <Mail className="w-4 h-4" />
                <span>Email</span>
              </button>
            </div>
          </div>
        </div>
      </motion.div>

      {/* Referral Tiers */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Referral Tiers</h2>
        
        <div className="space-y-4">
          {referralRewards.map((tier, index) => (
            <div key={index} className="flex items-center justify-between p-4 border border-gray-200 rounded-lg">
              <div className="flex items-center space-x-4">
                <div className={`w-12 h-12 ${tier.color} rounded-full flex items-center justify-center`}>
                  <Award className="w-6 h-6 text-white" />
                </div>
                <div>
                  <h3 className="font-semibold text-gray-900">{tier.tier} Tier</h3>
                  <p className="text-sm text-gray-600">{tier.description}</p>
                </div>
              </div>
              <div className="text-right">
                <div className="text-lg font-bold text-gray-900">{tier.reward}</div>
                <div className="text-sm text-gray-500">
                  {tier.referrals}/{tier.required} referrals
                </div>
                <div className="w-24 bg-gray-200 rounded-full h-2 mt-2">
                  <div
                    className={`h-2 rounded-full ${tier.color}`}
                    style={{ width: `${Math.min((tier.referrals / tier.required) * 100, 100)}%` }}
                  ></div>
                </div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* Recent Referrals */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.3 }}
        className="bg-white rounded-2xl shadow-lg p-6"
      >
        <h2 className="text-xl font-semibold text-gray-900 mb-6">Recent Referrals</h2>
        
        <div className="space-y-4">
          {recentReferrals.map((referral) => (
            <div key={referral.id} className="flex items-center justify-between py-3 border-b border-gray-100 last:border-b-0">
              <div className="flex items-center space-x-3">
                <div className="w-10 h-10 bg-primary-100 rounded-full flex items-center justify-center">
                  <span className="text-sm font-medium text-primary-600">{referral.avatar}</span>
                </div>
                <div>
                  <div className="text-sm font-medium text-gray-900">{referral.name}</div>
                  <div className="text-xs text-gray-500">{referral.email}</div>
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm font-semibold text-gray-900">
                  ${referral.reward.toFixed(2)}
                </div>
                <div className={`text-xs flex items-center space-x-1 ${getStatusColor(referral.status)}`}>
                  {getStatusIcon(referral.status)}
                  <span className="capitalize">{referral.status}</span>
                </div>
                <div className="text-xs text-gray-500">{referral.signupDate}</div>
              </div>
            </div>
          ))}
        </div>
      </motion.div>

      {/* How It Works */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.4 }}
        className="bg-blue-50 border border-blue-200 rounded-2xl p-6"
      >
        <h2 className="text-xl font-semibold text-blue-900 mb-6">How It Works</h2>
        
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="text-center">
            <div className="w-12 h-12 bg-blue-600 rounded-full flex items-center justify-center mx-auto mb-4">
              <span className="text-white font-bold">1</span>
            </div>
            <h3 className="font-semibold text-blue-900 mb-2">Share Your Code</h3>
            <p className="text-sm text-blue-700">
              Share your referral code or link with friends and family
            </p>
          </div>
          
          <div className="text-center">
            <div className="w-12 h-12 bg-blue-600 rounded-full flex items-center justify-center mx-auto mb-4">
              <span className="text-white font-bold">2</span>
            </div>
            <h3 className="font-semibold text-blue-900 mb-2">They Sign Up</h3>
            <p className="text-sm text-blue-700">
              Your friends sign up using your referral code
            </p>
          </div>
          
          <div className="text-center">
            <div className="w-12 h-12 bg-blue-600 rounded-full flex items-center justify-center mx-auto mb-4">
              <span className="text-white font-bold">3</span>
            </div>
            <h3 className="font-semibold text-blue-900 mb-2">You Earn</h3>
            <p className="text-sm text-blue-700">
              Earn rewards when they complete their first transaction
            </p>
          </div>
        </div>
      </motion.div>
    </div>
  )
}
