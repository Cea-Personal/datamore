# Website review implementation — 28 November 2026

## Current simplified structure

This update supersedes the earlier section and package layouts recorded below.

- Homepage: five blocks — hero, four solution cards, one product teaser, three delivery steps and an assessment invitation. Removed standalone business pillars, problems, package listings, homepage use cases, industry blocks and the technology wall.
- Solutions: one overview and four detail pages. Each detail has deliverables, relevant use cases, optional technical details (up to five tools) and an assessment action. No repeated package catalogue, general delivery process or full-stack list.
- Sales reporting and shared-metric examples are merged. Earlier case slugs still resolve to the combined example; the old solution fragment remains as an alias. AI implementation steps are interactive inside their use cases, replacing the separate workflow explorer.
- Technical service pages redirect directly to the corresponding technical section within Solutions. `/services` redirects to the Solutions overview.
- Products: one page, three development categories. Data Engineering Kits and Solution Accelerators are combined as Engineering Kits. Old category URLs redirect to their matching product anchors. Published releases can get detailed pages when actual demos, setup, pricing and licence terms exist.
- About: mission, audience and founder-led working model. Contact: one introduction and four enquiry fields, plus the separate optional update preference and necessary delivery/privacy notice. Solution/product context is preserved from links without another selection field.
- One primary assessment label is used across the navigation and solution journey. Resources remains in the footer.
- Legacy package enquiry parameters remain supported. CMS, authentication, database/storage configuration and mail provider configuration are unchanged.


The November review supersedes the earlier V1 visibility/freeze recommendations. About and reviewed resources are public again. The public work pages describe business problems, approaches and evaluation criteria without hypothetical labels, client-result claims or invented delivery evidence.

## Current navigation update

Work is now incorporated into the corresponding Solutions pages as use cases. The primary offerings are Solutions and Products. Desktop/mobile navigation and the footer no longer link to Work, and the homepage approach preview has been removed. All five existing approaches retain their problem, implementation steps and evaluation criteria inside solution-specific use case cards; document automation, system integration and managed support also have relevant use cases. Homepage summaries link directly to the matching solution case.

The `/work` and `/success-stories` indexes permanently redirect to `/solutions`. Valid legacy detail URLs redirect directly to their corresponding solution case anchors; invalid URLs remain 404. Retired Work pages are omitted from the sitemap. The initial implementation and verification below describe the preceding review update.

## Implemented

- Homepage positioning for services, products and reusable engineering accelerators.
- Six primary navigation sections, with solution and company links accessible on desktop and mobile.
- Four business solutions: Data & Analytics, AI Automation, System Integration and Managed Data & Automation.
- Eight service packages with concrete deliverables. Discovery is free; paid engagements use scoped quotations because the review's suggested prices were not confirmed offers.
- Four product categories with detail pages, planned technologies and package contents, setup guidance and licensing expectations. All are explicitly in development. No unverified marketplace URLs, prices, downloads or working-demo claims.
- About, Security & Trust, licensing and three reviewed resource guides. Legacy Insights links redirect to their corresponding resource pages; unreviewed CMS records remain outside the public buying journey.
- Work pages retain approach-based language and include architecture flows and evaluation criteria. No invented screenshots, GitHub repositories, metrics or client testimonials.
- Service-specific technology lists, architecture flows and integration patterns, using existing service source material. AI Automation includes an interactive process walkthrough with sample steps; it is not represented as a deployed AI system.
- Assessment form: optional company, service selection, requirements, separate optional update preference, provider disclosure, email alternative, length limits, honeypot, repeated-attempt delay, request timeout and preserved input on delivery failure.
- Product/package links preselect the assessment service. Call scheduling is by enquiry/email with availability and time zone; no unverified booking link is published.
- Expanded privacy/terms covering the actual form path, recipients, international processing, rights, consent, retention limits, software licensing, quotations, support, AI and jurisdiction. These changes do not establish completion of regulatory registration or verification of production infrastructure.
- Per-page titles/descriptions/canonical URLs and social metadata; Organization and Service structured data; canonical-only sitemap and robots file; permanent redirects for retired story URLs.
- Baseline response headers for MIME sniffing, referrers, permissions, object embedding, base URI and framing. A full script/connect CSP, HTTPS/HSTS policy and production provider abuse protection require the hosting context.

## Data inventory — repository evidence only

| Activity | Data | Observed path / provider | Location / retention status |
| --- | --- | --- | --- |
| Assessment form | Name, email, optional company/service/systems, requirements, optional updates preference and timestamp | Browser → EmailJS HTTPS API → configured business email service. Form does not insert into Payload/Postgres. | EmailJS states US processing. Account delivery-history settings, connected email provider and mailbox retention require owner verification. |
| Email alternative | Details explicitly opened in the visitor's email app | Visitor's email provider → Datamore business mailbox | Providers, routing regions, deletion and backup settings unverified. |
| Public resources and work | Static published content | Repository content rendered by Next.js | No public form submission store or new analytics added. |
| CMS administration | Administrator account and content/media records | Payload with PostgreSQL; Vercel Blob storage plugin configured | Actual production host, database provider/region and backups unverified. Environment variable names and configuration do not establish active storage location. |
| Website requests | Connection metadata potentially logged by serving infrastructure | Next.js / hosting provider | Production provider, log content, region and retention unverified. |
| Icon font | Browser connection metadata | Google Fonts stylesheet/font requests | Third-party request disclosed; no tracking pixel added. |
| Client projects, automation and AI providers | Depends on contracted project | No universal client execution infrastructure established by this public website | Define approved providers, instructions, regions, access, retention, deletion and transfer arrangements per engagement. |

Do not treat the technology catalogue or installed dependencies as evidence that every named provider processes personal data.

## Owner follow-up (details deferred at owner's request)

- Exact registered entity, current registered address, registration details and designated DPO contact.
- Confirm approved enquiry/mailbox retention periods and implement them with the actual email provider. Current public wording explicitly distinguishes purpose-based retention from unverified deletion settings.
- Confirm production hosting, database, media, mail, logging and backup providers/regions; document subprocessors, contracts and required Rwanda storage/transfer authorizations.
- Configure EmailJS account origin restrictions, rate limits and spam/CAPTCHA settings as appropriate. Client-side friction is not a substitute for provider enforcement.
- Validate a real assessment delivery to the intended inbox. Automated checks must mock the provider and must not send email.
- Add marketplace listings, prices, licence files, product-specific demos and repository links only after publication.
- Add verified founder biography and professional evidence when supplied. Company work and prior professional experience must remain distinct.
- Verify Search Console ownership and request recrawling after deployment. Add production uptime/error monitoring only with the actual provider and appropriate privacy settings.

## Sources checked

- Rwanda Data Protection & Privacy Office: [collection obligations](https://dpo.gov.rw/dpp-law/obligations-of-the-data-controller-and-the-data-processor), [data subject rights](https://dpo.gov.rw/dpp-law/rights-of-the-data-subject), [contact and complaints](https://dpo.gov.rw/faqs).
- EmailJS: [privacy policy](https://www.emailjs.com/legal/privacy-policy/).

## Publication

This workspace has no Git metadata, Sites identity or verified deployment target. Source changes and local verification are prepared here; production publication must use Datamore's existing deployment workflow. No replacement hosting project is created.

## Verification

- Production build and TypeScript pass on Next.js 16.2.6.
- All 31 canonical sitemap pages return HTTP 200 with the expected canonical URL and without hypothetical wording.
- Robots and sitemap endpoints return HTTP 200. Six representative legacy routes return permanent HTTP 308 redirects; five invalid/unreviewed URLs return HTTP 404.
- Forty responsive checks across 375px, 768px and 1024px pass, including expanded AI implementation capabilities. No horizontal overflow, broken loaded images or browser runtime errors were observed. The tablet process grid and capability cards were corrected during QA.
- Assessment checks pass for service preselection, optional company, unchecked marketing default, provider error, retained input, explicit update preference, accepted delivery, reset and prefilled email alternative. Provider responses were mocked; no real email was sent.
- Workflow selection, company dropdown, Escape dismissal, mobile navigation and product-to-enquiry preselection pass.
- Desktop homepage, product catalogue and mobile homepage/contact screenshots were inspected.

Production inbox delivery, Search Console, registration, infrastructure regions/retention and a measured Lighthouse/security audit remain outside these local verification results.

## Use-case consolidation verification

- Production build, including TypeScript, passes.
- All eight use cases appear only under their owning solution, and their approach/evaluation disclosures work.
- Desktop and mobile navigation expose Solutions and Products without a Work tab; no homepage or footer Work links remain.
- Five homepage use-case links resolve to existing solution section anchors.
- Nine representative retired Work/story URLs redirect permanently and directly to Solutions or a specific use case; two malformed/unknown URLs return 404. The sitemap contains 25 canonical pages and no Work URLs.
- Twenty-one responsive page checks at 375px, 768px and 1440px pass with no overflow or runtime errors, including expanded use cases. Keyboard disclosure operation and mobile navigation pass.

## Simplification verification

- TypeScript and production build pass. The first build hit a Turbopack Google Fonts processing error; a clean generated build resolved it without a font or infrastructure change.
- The homepage renders five main blocks and four solution cards. Retired problem, pillar, package, industry and technology sections are absent.
- All 17 canonical sitemap pages return HTTP 200 with correct canonical URLs and no hypothetical labels. Service and product-detail redirects are absent from the sitemap.
- Thirteen representative retired service, product and merged-case URLs return direct HTTP 308 redirects. Three unknown/malformed URLs return HTTP 404. A legacy technical link opens its destination disclosure.
- Thirty-six responsive checks across 375px, 768px, 1024px and 1440px pass, including expanded use cases and technical details; no horizontal overflow, broken loaded images or runtime errors were observed.
- The four-field enquiry form preserves legacy and current enquiry topics, optional company, separate unchecked marketing preference, validation, retained data on provider error, accepted-delivery success, reset and the email alternative. EmailJS responses were intercepted; no real email was sent.
- Product and solution actions carry their enquiry context through to Contact. AI steps switch inside the associated use case. The merged reporting case keeps its old fragment alias.
- Desktop homepage, Products and Contact, plus mobile homepage screenshots were inspected. Resources remains accessible in the footer.
