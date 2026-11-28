import { withSocialMetadata } from '@data/site'
import type { Metadata } from 'next'
import Link from 'next/link'
import PolicyPage from '../components/PolicyPage'
export const metadata: Metadata = withSocialMetadata({
  title: 'Privacy Policy | Datamore',
  description:
    'How Datamore handles website enquiries, service providers, privacy choices and personal data requests.',
  alternates: { canonical: '/privacy' },
})
export default function PrivacyPage() {
  return (
    <PolicyPage
      title="Privacy Policy"
      intro="This notice explains personal data handling for Datamore’s public website and business enquiries. Client projects have their own agreed processing instructions and contract terms."
    >
      <section>
        <h2>Who handles your information</h2>
        <p>
          Datamore, operating in Kigali, Rwanda, determines how website
          enquiries are handled. For privacy questions or requests, email{' '}
          <a href="mailto:contact@datamore.org?subject=Privacy%20request">
            contact@datamore.org
          </a>{' '}
          with “Privacy request” in the subject. This is our published privacy
          contact point.
        </p>
        <p>
          When processing client data on a client’s behalf, our
          responsibilities, approved providers, locations and deletion
          arrangements must be agreed in the project’s data processing terms.
        </p>
      </section>
      <section>
        <h2>What you provide</h2>
        <p>
          The assessment form asks for your name, business email and
          requirements. Company name and the product-update preference are
          optional. If you arrive through a solution or product enquiry link,
          its topic is included with your message. You choose whether to contact
          us; without contact details and a description of your request, we
          cannot respond meaningfully.
        </p>
        <p>
          Please do not include passwords, API keys, payment details, sensitive
          personal information or client datasets. We arrange an appropriate
          transfer method separately if a project needs access to data.
        </p>
      </section>
      <section>
        <h2>Why we use it</h2>
        <p>
          We use enquiry details to respond, assess requirements, arrange a call
          and prepare a scope or proposal. The basis for these steps is your
          request to explore a potential service agreement. Correspondence
          needed to deliver a contracted service is handled for that agreement;
          records required by law are handled for the relevant legal obligation.
        </p>
        <p>
          Product updates are optional and based on your separate choice.
          Leaving that box unchecked does not affect your enquiry. You can
          withdraw that permission at any time by email; withdrawal does not
          undo processing already lawfully carried out.
        </p>
      </section>
      <section>
        <h2>How an enquiry is delivered</h2>
        <p>
          When online sending is enabled, your browser sends the form details to
          EmailJS, which passes the message to our connected email service. The
          form does not write a submission to this website’s CMS database. If
          you use the email alternative, your email app and email provider
          handle sending the message.
        </p>
        <p>
          Datamore receives the resulting correspondence in its business
          mailbox. EmailJS and the email providers involved process the
          information needed for delivery and service operation. We do not sell
          enquiry details.
        </p>
        <p>
          See{' '}
          <a
            href="https://www.emailjs.com/legal/privacy-policy/"
            target="_blank"
            rel="noopener noreferrer"
          >
            EmailJS’s privacy policy
          </a>{' '}
          for its own processing and retention information.
        </p>
      </section>
      <section>
        <h2>Hosting, providers & international processing</h2>
        <p>
          Serving the website and email requires providers to process technical
          connection information such as IP addresses, request times and browser
          information. This site also requests its icon font from Google Fonts.
          External marketplace and social links take you to services with their
          own privacy notices.
        </p>
        <p>
          EmailJS states that its service servers are in the United States.
          Sending a form through that service therefore involves processing
          outside Rwanda. Email routing, website hosting, CMS storage and
          backups may involve other locations; request the current provider and
          location details from our privacy contact before sharing data with
          location restrictions.
        </p>
        <p>
          A client project’s storage location, subprocessors and any required
          transfer arrangements must be agreed before client data is
          transferred. This notice does not represent an authorization to store
          or transfer regulated data.
        </p>
      </section>
      <section>
        <h2>Retention & deletion</h2>
        <p>
          Enquiry correspondence is retained while the request, related
          discussions or a resulting engagement remains active. Any longer
          retention must have a continuing purpose, such as a contractual
          obligation, legal recordkeeping or resolving a dispute. You may
          request deletion of an inactive enquiry.
        </p>
        <p>
          A fixed mailbox deletion schedule and the production hosting, logging
          and backup retention periods are not published here because their
          current settings have not been verified. Ask our privacy contact for
          the period applicable to your information. Provider-held delivery
          records may have a different retention period, described in the
          provider’s notice.
        </p>
      </section>
      <section>
        <h2>Cookies & automated decisions</h2>
        <p>
          The public marketing pages do not include advertising pixels,
          behavioural analytics or a newsletter tracking script. The assessment
          form does not save its contents to browser storage. Administrative
          sign-in uses session handling separately from the public enquiry flow.
        </p>
        <p>
          Submitting an enquiry does not trigger an AI assessment, profiling or
          an automated decision about you. A person reviews your request. We
          will update this notice and provide relevant choices before
          introducing non-essential tracking.
        </p>
      </section>
      <section>
        <h2>Security & appropriate sharing</h2>
        <p>
          The online form uses an HTTPS delivery endpoint. Its fields have
          length limits, required-field validation and a basic spam trap. These
          checks do not replace provider-side abuse controls. Avoid confidential
          datasets in an initial enquiry; access, secure transfer and
          project-specific controls are agreed separately.
        </p>
        <p>
          See <Link href="/trust">Security & Trust</Link> for the scope of our
          public statements and how to report a concern.
        </p>
      </section>
      <section>
        <h2>Your rights & complaints</h2>
        <p>
          Depending on the applicable law and circumstances, you may request
          information about processing, access, correction, erasure,
          restriction, objection or a portable copy of your data. You may also
          withdraw consent and object to direct marketing.
        </p>
        <p>
          Email our privacy contact with the request and enough information to
          identify the correspondence. We may need proportionate verification to
          protect your data. We will explain any applicable retention obligation
          or reason a request cannot be fulfilled.
        </p>
        <p>
          You may complain to Rwanda’s{' '}
          <a
            href="https://dpo.gov.rw/faqs"
            target="_blank"
            rel="noopener noreferrer"
          >
            Data Protection & Privacy Office
          </a>
          , including at <a href="mailto:dpp@dpo.gov.rw">dpp@dpo.gov.rw</a>.
          Read the authority’s{' '}
          <a
            href="https://dpo.gov.rw/dpp-law/rights-of-the-data-subject"
            target="_blank"
            rel="noopener noreferrer"
          >
            guidance on data subject rights
          </a>
          .
        </p>
      </section>
      <section>
        <h2>Changes to this notice</h2>
        <p>
          We will revise this notice when collection methods or processing
          arrangements change. The date above identifies the current version.
          Material changes affecting an existing enquiry will be communicated
          where appropriate.
        </p>
      </section>
    </PolicyPage>
  )
}
