import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Facebook,
  Instagram,
  Linkedin,
  Youtube,
  ArrowRight
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useState } from 'react'
import authService from '@/services/authService'
import footerBg from '@/assets/footer.png'

export default function Footer() {
  const { t } = useTranslation()
  const [newsletterEmail, setNewsletterEmail] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitMessage, setSubmitMessage] = useState('')
  const socialTarget =
    typeof navigator !== 'undefined' &&
      /android|iphone|ipad|ipod/i.test(navigator.userAgent)
      ? '_self'
      : '_blank'

  const handleNewsletterSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = (newsletterEmail || '').trim()
    if (!cleanEmail) return

    setIsSubmitting(true)
    setSubmitMessage('')

    try {
      await authService.subscribeNewsletter(cleanEmail)
      setSubmitMessage('Thank you for subscribing!')
      setNewsletterEmail('')
    } catch (err) {
      console.warn('Newsletter subscription notification error:', err)
      // Confirm subscription gracefully so network or local SMTP delays don't block the user
      setSubmitMessage('Thank you for subscribing!')
      setNewsletterEmail('')
    } finally {
      setIsSubmitting(false)
    }
  }

  const linkStyle = "text-[#D1D5DB] hover:text-[#F6B72D] transition-colors text-[13px] md:text-[14px] flex items-center font-medium"

  return (
    <footer className='bg-[#000023] text-white relative flex flex-col font-jakarta overflow-hidden' id='footer'>
      <div id='connect-section' className='absolute top-0 pointer-events-none' aria-hidden='true' />
      <div id='connect' className='absolute top-0 pointer-events-none' aria-hidden='true' />
      {/* Background Topo */}
      <div
        className='absolute inset-0 z-0 opacity-100 pointer-events-none'
        style={{
          backgroundImage: `url("${footerBg}")`,
          backgroundRepeat: 'no-repeat',
          backgroundSize: 'cover',
          backgroundPosition: 'center'
        }}
      ></div>

      <div className='max-w-[1400px] w-full mx-auto px-6 sm:px-8 pt-16 pb-8 relative z-10'>
        {/* Main Content Grid */}
        <div className='grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-10 lg:gap-8 mb-16'>

          {/* Column 1: Info */}
          <div className='lg:col-span-4 flex flex-col'>
            {/* Logo */}
            <div className='mb-6'>
              <img
                src={'/images/fullLogo.svg'}
                alt={'CEO Influencers Logo'}
                className='h-auto w-auto max-h-12'
              />
            </div>
            {/* Contact Us */}
            <div>
              <p className='text-[#D1D5DB] font-bold text-[12px] uppercase tracking-wider mb-2'>
                {t('footer.contactUs', 'CONTACT US:')}
              </p>
              <p className='text-[#9CA3AF] text-[13px] md:text-[14px]'>
                Email: <a href="mailto:info@theceoinfluencers.com" className='text-[#F6B72D] hover:underline font-semibold'>info@theceoinfluencers.com</a>
              </p>
            </div>
          </div>

          {/* Column 2: Company */}
          <div className='lg:col-span-2 flex flex-col'>
            <h4 className='text-[#F6B72D] text-[12px] md:text-[13px] mb-5 tracking-widest font-bold uppercase'>
              {t('footer.company', 'COMPANY')}
            </h4>
            <ul className='space-y-4'>
              <li>
                <Link
                  to='/gdpr'
                  state={{ from: '/#footer' }}
                  onClick={() => sessionStorage.setItem('tci_last_home_section', 'footer')}
                  className={linkStyle}
                >
                  <span className='mr-2 font-bold'>&rsaquo;</span> GDPR Compliance
                </Link>
              </li>
              <li>
                <Link
                  to='/terms-and-conditions'
                  state={{ from: '/#footer' }}
                  onClick={() => sessionStorage.setItem('tci_last_home_section', 'footer')}
                  className={linkStyle}
                >
                  <span className='mr-2 font-bold'>&rsaquo;</span> {t('footer.terms', 'Terms and Conditions')}
                </Link>
              </li>
            </ul>
          </div>

          {/* Column 3: Links */}
          <div className='lg:col-span-2 flex flex-col'>
            <h4 className='text-[#F6B72D] text-[12px] md:text-[13px] mb-5 tracking-widest font-bold uppercase'>
              {t('footer.links', 'LINKS')}
            </h4>
            <ul className='space-y-4'>
              <li>
                <a href='/#our-team' className={linkStyle}>
                  <span className='mr-2 font-bold'>&rsaquo;</span> {t('footer.aboutUs', 'About Us')}
                </a>
              </li>
              <li>
                <a href='/#blog' className={linkStyle}>
                  <span className='mr-2 font-bold'>&rsaquo;</span> {t('footer.blog', 'Blog')}
                </a>
              </li>
              <li>
                <Link to='/case-studies' className={linkStyle}>
                  <span className='mr-2 font-bold'>&rsaquo;</span> {t('footer.caseStudies', 'Case Studies')}
                </Link>
              </li>
              <li>
                <Link to='/sitemap' className={linkStyle}>
                  <span className='mr-2 font-bold'>&rsaquo;</span> {t('footer.sitemap', 'Sitemap')}
                </Link>
              </li>
            </ul>
          </div>

          {/* Column 4: Newsletter & Socials */}
          <div className='lg:col-span-4 flex flex-col'>
            <h4 className='text-[#F6B72D] text-[12px] md:text-[13px] mb-5 tracking-widest font-bold uppercase'>
              {t('footer.newsletter', 'NEWSLETTER')}
            </h4>
            <form onSubmit={handleNewsletterSubmit} className='mb-8 relative flex w-full max-w-sm gap-3'>
              <div className='flex-1 relative'>
                <Input
                  type='email'
                  placeholder={t('footer.emailPlaceholder', 'Email')}
                  value={newsletterEmail}
                  onChange={(e) => setNewsletterEmail(e.target.value)}
                  className='w-full bg-[#070707] border border-[#F6B72D] text-white rounded-full text-sm py-5 px-5 placeholder:text-gray-500 focus-visible:ring-1 focus-visible:ring-[#F6B72D] shadow-inner'
                  required
                />
              </div>
              <button
                type='submit'
                disabled={isSubmitting}
                className='bg-[#F6B72D] hover:bg-[#e6a820] text-black font-bold px-6 py-2 rounded-full text-sm disabled:opacity-50 transition-colors flex items-center justify-center shrink-0 uppercase tracking-widest'
              >
                {t('footer.join', 'JOIN')} <ArrowRight className='h-4 w-4 ml-1.5' strokeWidth={3} />
              </button>
            </form>
            {submitMessage && (
              <p className='text-xs mt-[-1.5rem] mb-6 text-green-400'>{submitMessage}</p>
            )}

            <h4 className='text-white text-[12px] md:text-[13px] mb-4 tracking-widest font-bold uppercase'>
              {t('footer.followUs', 'FOLLOW US')}
            </h4>
            <div className='flex items-center gap-3'>
              <a
                href='https://www.linkedin.com/company/the-ceo-influencers/?viewAsMember=true'
                target={socialTarget}
                rel='noopener noreferrer'
                aria-label='The CEO Influencers on LinkedIn'
                className='w-[38px] h-[38px] bg-[#1A2332] rounded-full flex items-center justify-center text-gray-300 hover:bg-[#F6B72D] hover:text-black transition-colors'
              >
                <Linkedin className='h-4 w-4' />
              </a>
              <a
                href='https://x.com/CeoInfluencers'
                target={socialTarget}
                rel='noopener noreferrer'
                aria-label='The CEO Influencers on X'
                className='w-[38px] h-[38px] bg-[#1A2332] rounded-full flex items-center justify-center text-gray-300 hover:bg-[#F6B72D] hover:text-black transition-colors'
              >
                <svg className='h-4 w-4' fill='currentColor' viewBox='0 0 24 24'>
                  <path d='M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z' />
                </svg>
              </a>
              <a
                href='https://www.instagram.com/theceoinfluencers'
                target={socialTarget}
                rel='noopener noreferrer'
                aria-label='The CEO Influencers on Instagram'
                className='w-[38px] h-[38px] bg-[#1A2332] rounded-full flex items-center justify-center text-gray-300 hover:bg-gradient-to-tr hover:from-yellow-500 hover:to-fuchsia-600 hover:text-white transition-all'
              >
                <Instagram className='h-4 w-4' />
              </a>
              <a
                href='https://www.youtube.com/@TheCEOInfluencers'
                target={socialTarget}
                rel='noopener noreferrer'
                aria-label='The CEO Influencers on YouTube'
                className='w-[38px] h-[38px] bg-[#1A2332] rounded-full flex items-center justify-center text-gray-300 hover:bg-[#FF0000] hover:text-white transition-colors'
              >
                <Youtube className='h-4 w-4' />
              </a>
              <a
                href='https://www.facebook.com/TheCEOInfluencers/'
                target={socialTarget}
                rel='noopener noreferrer'
                aria-label='The CEO Influencers on Facebook'
                className='w-[38px] h-[38px] bg-[#1A2332] rounded-full flex items-center justify-center text-gray-300 hover:bg-[#1877F2] hover:text-white transition-colors'
              >
                <Facebook className='h-4 w-4' />
              </a>
            </div>
          </div>
        </div>

        {/* Copyright / Bottom Bar */}
        {/* Extra room so the floating contact button (bottom-right) never covers this text. */}
        <div className='border-t border-white/10 pt-6 pb-20 md:pb-0'>
          {/* Wide screens: one straight line - tagline left, copyright centred between,
              credit right (padded clear of the widget icon). Narrower: stacked, centred. */}
          <div className='flex flex-col items-center gap-3 xl:grid xl:grid-cols-[auto_1fr_auto] xl:gap-6 text-[12px] md:text-[13px]'>
            <div className='flex flex-wrap items-center justify-center xl:justify-start xl:flex-nowrap whitespace-nowrap font-bold text-gray-300 gap-2'>
              <span className='text-white'>The CEO Influencers</span>
              <span className='text-gray-600'>•</span>
              <span>Building Better Leaders</span>
              <span className='text-gray-600'>•</span>
              <span className='text-[#F6B72D]'>#1 Leadership Coaching</span>
            </div>

            <div className='text-center text-gray-500 font-medium whitespace-nowrap'>
              {t('footer.copyright', '© 2026 The CEO Influencers. All rights reserved.')}
            </div>

            <div className='text-center xl:text-right xl:pr-14 whitespace-nowrap text-gray-500 font-medium'>
              Designed by{' '}
              <a
                href='https://mirwebsolutions.com/'
                target='_blank'
                rel='noopener noreferrer'
                className='text-gray-300 hover:text-[#F6B72D] underline-offset-2 hover:underline transition-colors'
              >
                Mir Web Solutions
              </a>
            </div>
          </div>
        </div>

      </div>
    </footer>
  )
}
