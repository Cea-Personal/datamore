// app/page.tsx
import {
  BusinessPillars,
  PackagesSection,
  ProductPreview,
  TechnologySection,
} from './components/CommercialSections'
import LandingData from '@data/landing.json'
import Hero from '@/(my-app)/components/Hero'
import WhatWeDo from '@/(my-app)/components/WhatWeDo'
import HowWeDoIt from '@/(my-app)/components/HowWeDoIt'
import ReadyToScaleCTA from '@/(my-app)/components/CTA'
import {
  ProblemsSection,
  UseCasesSection,
  WhoWeHelp,
} from './components/V1Sections'

export default function Home() {
  return (
    <div>
      <Hero data={LandingData.hero} />
      <BusinessPillars />
      <ProblemsSection />
      <WhatWeDo data={LandingData.whatWeDo} />
      <ProductPreview />
      <PackagesSection featured />
      <UseCasesSection />
      <HowWeDoIt data={LandingData.howWeDoIt} />
      <WhoWeHelp />
      <TechnologySection />
      <ReadyToScaleCTA data={LandingData.cta} />
    </div>
  )
}
