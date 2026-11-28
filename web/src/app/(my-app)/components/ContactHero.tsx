import ContactForm from './ContactForm'

export default function ContactHero({
  initialService = '',
}: {
  initialService?: string
}) {
  return (
    <section className="page-container py-16 md:py-20">
      <div className="grid lg:grid-cols-12 gap-10 lg:gap-16">
        <div className="lg:col-span-5">
          <h1 className="text-display-lg-mobile mb-6">
            Request a free assessment
          </h1>
          <p className="text-body-lg text-on-surface-variant mb-8">
            Share your data or automation challenge. We will reply to arrange a
            30-minute conversation. Any paid work is quoted separately.
          </p>
          <a
            href="mailto:contact@datamore.org"
            className="text-body-lg text-secondary underline underline-offset-4 break-all"
          >
            contact@datamore.org
          </a>
          <p className="text-body-md text-on-surface-variant mt-4">
            Kigali, Rwanda · Remote collaboration worldwide
          </p>
        </div>
        <div className="lg:col-span-7">
          <ContactForm initialService={initialService} />
        </div>
      </div>
    </section>
  )
}
