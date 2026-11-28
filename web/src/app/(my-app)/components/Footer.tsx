import Link from 'next/link'
import { FooterSection } from './FooterSection'
import { FooterLinkList } from './FooterLinkList'
import { SocialIcon } from './SocialIcons'
import FooterData from '@data/footer.json'
export default function Footer() {
  return (
    <footer className="bg-primary-container text-white border-t border-outline-variant">
      <div className="page-container pt-16 pb-8">
        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-10 mb-12">
          <div>
            <Link
              href="/"
              aria-label="Datamore home"
              className="flex items-center mb-5"
            >
              <img
                alt=""
                src="/logo.svg"
                className="h-6 w-auto brightness-0 invert opacity-90"
              />
              <span className="-ml-0.5 text-headline-md font-bold text-white">
                atamore
              </span>
            </Link>
            <p className="text-body-md text-white/80 mb-6">
              Reliable data. Intelligent automation. Better business operations.
            </p>
            <p className="text-body-md text-white/80">Kigali, Rwanda</p>
            <a
              href="mailto:contact@datamore.org"
              className="text-body-md text-white hover:underline break-all"
            >
              contact@datamore.org
            </a>
          </div>
          <FooterSection title="Solutions">
            <FooterLinkList links={FooterData.servicelinks} />
          </FooterSection>
          <FooterSection title="Products">
            <FooterLinkList links={FooterData.productLinks} />
          </FooterSection>
          <FooterSection title="Company">
            <FooterLinkList links={FooterData.companyLinks} />
          </FooterSection>
          <FooterSection title="Legal">
            <FooterLinkList links={FooterData.legalLinks} />
          </FooterSection>
        </div>
        <div className="pt-8 border-t border-white/20 flex flex-col md:flex-row justify-between items-center gap-6">
          <span className="text-body-md text-white/70">
            © {new Date().getFullYear()} Datamore. All rights reserved.
          </span>
          <SocialIcon />
        </div>
      </div>
    </footer>
  )
}
