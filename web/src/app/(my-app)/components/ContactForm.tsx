'use client'
import Link from 'next/link'
import { useRef, useState } from 'react'
import { assessmentLabel } from '@data/v1'

const emptyForm = {
  name: '',
  email: '',
  organization: '',
  message: '',
  website: '',
  updates: false,
}
const emailConfig = {
  service_id: process.env.NEXT_PUBLIC_EMAILJS_SERVICE_ID,
  template_id: process.env.NEXT_PUBLIC_EMAILJS_TEMPLATE_ID,
  user_id: process.env.NEXT_PUBLIC_EMAILJS_PUBLIC_KEY,
}
export default function ContactForm({
  initialService = '',
}: {
  initialService?: string
}) {
  const [formData, setFormData] = useState(emptyForm)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitted, setSubmitted] = useState(false)
  const [error, setError] = useState('')
  const lastAttempt = useRef(0)
  const inFlight = useRef(false)
  const isConfigured = Boolean(
    emailConfig.service_id && emailConfig.template_id && emailConfig.user_id,
  )
  const topic = initialService || 'Data & AI Assessment'
  const details = `Enquiry: ${topic}\n\nRequirements: ${formData.message.trim()}\n\nOptional product updates: ${formData.updates ? 'Yes, I would like occasional product updates.' : 'Not requested'}`
  const mailBody = `Name: ${formData.name.trim()}\nCompany: ${formData.organization.trim() || 'Not specified'}\nEmail: ${formData.email.trim()}\n\n${details}`
  const emailHref = `mailto:contact@datamore.org?subject=${encodeURIComponent(topic)}&body=${encodeURIComponent(mailBody)}`
  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (inFlight.current || formData.website) return
    if (
      ![formData.name, formData.email, formData.message].every((value) =>
        value.trim(),
      )
    ) {
      setError('Please complete your name, business email and requirements.')
      return
    }
    if (!isConfigured) {
      window.location.href = emailHref
      return
    }
    if (Date.now() - lastAttempt.current < 15000) {
      setError(
        'Please wait a few seconds before trying again, or use the email alternative.',
      )
      return
    }
    inFlight.current = true
    lastAttempt.current = Date.now()
    setIsSubmitting(true)
    setError('')
    try {
      const response = await fetch(
        'https://api.emailjs.com/api/v1.0/email/send',
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          signal: AbortSignal.timeout(20000),
          body: JSON.stringify({
            ...emailConfig,
            template_params: {
              name: formData.name.trim(),
              email: formData.email.trim(),
              organization: formData.organization.trim() || 'Not specified',
              title: topic,
              message: `${details}\n\nUpdate preference recorded: ${new Date().toISOString()}`,
            },
          }),
        },
      )
      if (!response.ok) throw new Error('Email delivery request failed')
      setSubmitted(true)
      setFormData(emptyForm)
    } catch {
      setError(
        'Your request could not be sent. Your details are still here. Please try again or use the email alternative below.',
      )
    } finally {
      inFlight.current = false
      setIsSubmitting(false)
    }
  }
  if (submitted)
    return (
      <div role="status" className="content-card space-y-4">
        <h2 className="text-headline-lg text-secondary">
          Assessment request sent
        </h2>
        <p className="text-body-lg text-on-surface-variant">
          Thank you. We will review your request and get in touch to arrange a
          conversation.
        </p>
        <button
          type="button"
          onClick={() => {
            setSubmitted(false)
            setError('')
          }}
          className="text-label-md text-secondary underline underline-offset-4"
        >
          Send another request
        </button>
      </div>
    )
  return (
    <div className="content-card">
      <h2 className="sr-only">Assessment request form</h2>
      {initialService && (
        <p className="text-label-md text-secondary mb-5">
          Enquiry: {initialService}
        </p>
      )}
      <p className="text-label-md text-on-surface-variant mb-6">
        Fields marked * are required.
      </p>
      <form
        className="grid md:grid-cols-2 gap-6"
        onSubmit={handleSubmit}
        aria-busy={isSubmitting}
        aria-describedby="assessment-privacy"
      >
        <div className="space-y-2">
          <label htmlFor="assessment-name" className="block text-label-md">
            Full name *
          </label>
          <input
            id="assessment-name"
            name="name"
            autoComplete="name"
            className="assessment-field"
            value={formData.name}
            onChange={(e) => setFormData({ ...formData, name: e.target.value })}
            required
            maxLength={150}
          />
        </div>
        <div className="space-y-2">
          <label htmlFor="assessment-email" className="block text-label-md">
            Business email *
          </label>
          <input
            id="assessment-email"
            name="email"
            type="email"
            autoComplete="email"
            className="assessment-field"
            value={formData.email}
            onChange={(e) =>
              setFormData({ ...formData, email: e.target.value })
            }
            required
            maxLength={254}
          />
        </div>
        <div className="md:col-span-2 space-y-2">
          <label
            htmlFor="assessment-organization"
            className="block text-label-md"
          >
            Company name (optional)
          </label>
          <input
            id="assessment-organization"
            name="organization"
            autoComplete="organization"
            className="assessment-field"
            value={formData.organization}
            onChange={(e) =>
              setFormData({ ...formData, organization: e.target.value })
            }
            maxLength={200}
          />
        </div>
        <div className="md:col-span-2 space-y-2">
          <label htmlFor="assessment-problem" className="block text-label-md">
            Tell us about your requirements *
          </label>
          <textarea
            id="assessment-problem"
            name="message"
            className="assessment-field"
            rows={4}
            placeholder="What is taking too much time, or what would you like to improve?"
            value={formData.message}
            onChange={(e) =>
              setFormData({ ...formData, message: e.target.value })
            }
            required
            maxLength={3000}
          />
          <p className="text-label-md text-on-surface-variant">
            Leave out passwords, sensitive personal information and client
            datasets.
          </p>
        </div>
        <div className="spam-field" aria-hidden="true">
          <label htmlFor="assessment-website">Leave this field empty</label>
          <input
            id="assessment-website"
            name="website"
            autoComplete="off"
            tabIndex={-1}
            value={formData.website}
            onChange={(e) =>
              setFormData({ ...formData, website: e.target.value })
            }
          />
        </div>
        <div className="md:col-span-2">
          <label className="flex items-start gap-3 text-body-md text-on-surface-variant">
            <input
              name="updates"
              type="checkbox"
              checked={formData.updates}
              onChange={(e) =>
                setFormData({ ...formData, updates: e.target.checked })
              }
              className="mt-1 w-5 h-5 shrink-0 accent-secondary"
            />
            <span>
              Email me occasional product updates (optional). Unsubscribe any
              time.
            </span>
          </label>
        </div>
        <p
          id="assessment-privacy"
          className="md:col-span-2 text-body-md text-on-surface-variant"
        >
          We use your details to respond to your enquiry. Form delivery uses
          EmailJS in the United States. See our{' '}
          <Link href="/privacy" className="text-secondary underline">
            Privacy Policy
          </Link>{' '}
          for provider, retention and rights information.
        </p>
        {error && (
          <p role="alert" className="md:col-span-2 text-error text-body-md">
            {error}
          </p>
        )}
        <div className="md:col-span-2 space-y-4">
          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full glassy-button text-white py-4 px-4 rounded-lg text-label-md disabled:opacity-60"
          >
            {isSubmitting
              ? 'Sending…'
              : isConfigured
                ? assessmentLabel
                : 'Open assessment email'}
          </button>
          {!isConfigured && (
            <p role="status" className="text-body-md text-on-surface-variant">
              Send the prefilled email in your email app to complete your
              request.
            </p>
          )}
          <a
            href={emailHref}
            className="block text-center text-secondary text-label-md underline underline-offset-4"
          >
            {isConfigured
              ? 'Or send these details by email'
              : 'Open email directly'}
          </a>
        </div>
      </form>
    </div>
  )
}
