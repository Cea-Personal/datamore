# Shrewd - Smart Investment Platform

A comprehensive investment platform with virtual USD accounts, stablecoin conversion, and global investment opportunities.

## Features

### 🏦 Virtual Banking
- Virtual USD account and card management
- Banking as a service API integration
- Real-time balance tracking
- Transaction history

### 💰 Savings Management
- Set USD allocation proportions
- Emergency fund tracking
- Investment fund management
- Goal-based savings

### 🪙 Stablecoin Integration
- USD to USDT conversion
- Multi-token wallet support
- Real-time exchange rates
- Secure wallet addresses

### 📈 Investment Platform
- US/EU stocks, bonds, ETFs
- Commodities trading
- DriveWealth API integration
- Portfolio management

### 🔒 Security & Compliance
- KYC verification system
- Anti-fraud detection
- AML compliance
- Real-time monitoring

### 💸 P2P Transfers
- Instant USD transfers
- Contact management
- Transfer limits
- Transaction history

### 👥 Referral System
- Multi-tier rewards
- Social sharing
- Referral tracking
- Earnings dashboard

### 📱 Progressive Web App
- Offline capabilities
- Mobile-first design
- Push notifications
- App-like experience

## Tech Stack

- **Frontend**: Next.js 14, React 18, TypeScript
- **Styling**: Tailwind CSS
- **Animations**: Framer Motion
- **PWA**: next-pwa
- **Icons**: Lucide React
- **Forms**: React Hook Form + Zod

## Getting Started

1. Install dependencies:
```bash
npm install
```

2. Run the development server:
```bash
npm run dev
```

3. Open [http://localhost:3000](http://localhost:3000) in your browser.

## Project Structure

```
shrewd/
├── app/
│   ├── auth/           # Authentication pages
│   ├── dashboard/      # Main dashboard pages
│   ├── offline/        # Offline page
│   ├── globals.css     # Global styles
│   ├── layout.tsx      # Root layout
│   ├── manifest.json   # PWA manifest
│   └── page.tsx        # Landing page
├── public/             # Static assets
├── next.config.js      # Next.js configuration
├── tailwind.config.js  # Tailwind configuration
└── package.json        # Dependencies
```

## Key Pages

- **Landing Page**: Marketing and feature showcase
- **Authentication**: Login and registration with KYC
- **Dashboard**: Main investment overview
- **Virtual Account**: USD account management
- **Savings**: Allocation and goal setting
- **Stablecoins**: Conversion and wallet management
- **Investments**: Trading and portfolio management
- **Transfers**: P2P money transfers
- **Referrals**: Referral program management
- **Security**: Compliance and fraud monitoring
- **Wallet**: Crypto wallet management

## Features Implemented

✅ Modern landing page with animations
✅ Authentication system with KYC integration
✅ Virtual USD account and card management
✅ Savings allocation system
✅ Stablecoin conversion functionality
✅ Investment platform for stocks, bonds, ETFs
✅ P2P transfer system
✅ Referral system with multi-tier rewards
✅ Anti-fraud detection and AML compliance
✅ Crypto wallet with multiple token support
✅ Progressive Web App capabilities
✅ Offline functionality
✅ Responsive design
✅ Security monitoring dashboard

## API Integrations

- **Banking as a Service**: Virtual account management
- **DriveWealth**: Investment platform integration
- **Stablecoin APIs**: Real-time conversion rates
- **KYC/AML**: Identity verification and compliance
- **Fraud Detection**: Real-time monitoring

## Security Features

- 256-bit SSL encryption
- Multi-factor authentication
- Real-time fraud monitoring
- FDIC insurance coverage
- SOC 2 Type II compliance
- Anti-money laundering checks
- KYC verification
- Device verification

## PWA Features

- Offline functionality
- App-like experience
- Push notifications
- Install prompts
- Background sync
- Cached resources

## Development

```bash
# Install dependencies
npm install

# Run development server
npm run dev

# Build for production
npm run build

# Start production server
npm start

# Lint code
npm run lint
```

## Deployment

The app is configured for deployment on Vercel, Netlify, or any Node.js hosting platform.

## License

MIT License - see LICENSE file for details.
