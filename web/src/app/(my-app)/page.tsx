import LandingData from '@data/landing.json'
import Hero from './components/Hero'
import { SolutionCards, ProductPreview } from './components/CommercialSections'
import HowWeDoIt from './components/HowWeDoIt'
import CTA from './components/CTA'
import { assessmentCTA } from '@data/v1'

export default function Home() {
  return (
    <>
      <Hero data={LandingData.hero} />
      <SolutionCards />
      <ProductPreview />
      <HowWeDoIt data={LandingData.howWeDoIt} />
      <CTA data={assessmentCTA} />
    </>
  )
}
