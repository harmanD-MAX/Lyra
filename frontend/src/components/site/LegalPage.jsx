import React, { useEffect } from 'react';

/**
 * Terms & Conditions and Privacy Policy. Plain-language legal text with a sticky contents list.
 * CONTACT_EMAIL is left empty until the owner sets a support address.
 */
const CONTACT_EMAIL = '';
const UPDATED = '6 December 2026';

const TERMS = [
  ['accept', 'Accepting these terms', [
    'These Terms & Conditions ("Terms") govern your use of Lyra, the AI vocal studio available through this website and the Lyra studio app (together, the "Service"). By creating an account, signing in, or using the Service, you agree to these Terms. If you do not agree, do not use the Service.',
    'You must be at least 13 years old to use Lyra. If you are under 18, you may use Lyra only with the permission of a parent or guardian who agrees to these Terms on your behalf.',
  ]],
  ['service', 'What Lyra does', [
    'Lyra lets you upload, record or link to a song, separate the voice from the music, correct pitch, and re-sing the vocal in another voice using AI voice-conversion engines (RVC v2 and Seed-VC). Depending on your plan, you can also train a model of your own voice and place your songs on short videos in Reel Studio.',
    'AI output is generated automatically and can contain mistakes, such as unclear words, wrong notes or artefacts. You are responsible for checking any output before you share it.',
    'We may add, change or remove features at any time. We will try to tell you in advance about changes that materially reduce what your paid plan includes.',
  ]],
  ['account', 'Your account', [
    'You sign in with a Google account. You are responsible for keeping access to that account secure and for everything that happens under your Lyra account.',
    'Give us accurate information and tell us promptly if you believe your account has been used without your permission.',
  ]],
  ['plans', 'Plans, payments and cancellation', [
    'Lyra offers a Free plan and paid plans (Plus and Pro). The features and limits of each plan are shown on the Pricing page and form part of these Terms.',
    'Paid plans are billed in advance, monthly or yearly, and renew automatically at the end of each period until you cancel. Prices are shown in Indian rupees and include applicable taxes unless stated otherwise.',
    'You can cancel at any time. Cancellation stops the next renewal; you keep paid features until the end of the period you have already paid for. Except where the law requires otherwise, payments are non-refundable and partly used periods are not refunded.',
    'If a payment fails, we may move your account to the Free plan. Songs you made remain in My Songs within the Free plan\'s storage limit; anything above that limit may be removed after 30 days.',
    'We may change prices with at least 30 days\' notice. The new price applies from your next renewal after the notice period.',
  ]],
  ['content', 'Your content', [
    '"Your Content" means the audio, links, videos, text and voice recordings you upload or submit, and the songs, stems, MIDI and reels Lyra creates from them.',
    'You keep whatever rights you have in Your Content. You give Lyra a limited licence to store, process, convert and display Your Content only to provide the Service to you, for example to separate stems, convert a voice, train your personal voice model or render a reel.',
    'You confirm that you have the rights or permissions needed for everything you upload or link to, including the music, the lyrics and any video.',
    'We do not use Your Content to train models for other users. A personal voice model you train is available only in your account.',
  ]],
  ['voices', 'Artist voices and your own voice', [
    'Lyra includes voice models inspired by well-known singers (such as Arijit Singh, Sonu Nigam and KK). These models are provided for personal, non-commercial creative use only. Lyra is not affiliated with, endorsed by, or sponsored by these artists or their labels.',
    'You must not sell, release on streaming services, monetise, or use in advertising any output made with an artist voice, and you must not present such output as a real recording by that artist.',
    'When you share a cover made with an artist voice, label it clearly as an AI cover.',
    'You may train a voice model only from recordings of your own voice, or of someone who has given you clear permission. You must not train a model of another person\'s voice without their consent.',
  ]],
  ['use', 'Acceptable use', [
    'You must not use Lyra to: impersonate or deceive people, including making someone appear to say or sing something they did not; create content that is defamatory, harassing, hateful, sexually explicit involving real people, or that promotes violence or illegal activity; infringe anyone\'s copyright, trademark, privacy or personality rights; or commit fraud or scams using a cloned voice.',
    'You must not try to break, overload, reverse engineer or get around the limits or security of the Service, scrape it, or resell access to it.',
    'We may remove content and suspend or close accounts that break these rules, and we may report illegal activity to the relevant authorities.',
  ]],
  ['third', 'Links and third-party services', [
    'Lyra can import audio or video from links such as YouTube, Spotify or Instagram. Those services have their own terms, and you are responsible for following them and for having the right to use what you import.',
    'Sign-in is provided by Google. Lyra may run on third-party cloud or GPU providers. We are not responsible for services we do not control.',
  ]],
  ['ip', 'Lyra\'s rights', [
    'Lyra\'s software, design, logos, the name "Lyra" and the trained models we provide belong to us or our licensors. These Terms do not give you any rights in them other than the right to use the Service as described here.',
    'If you send us feedback or ideas, we may use them without any obligation to you.',
  ]],
  ['availability', 'Availability and changes', [
    'We aim to keep Lyra running smoothly but do not promise that the Service will always be available, error-free or that renders will finish within a particular time. We may pause the Service for maintenance or if a provider we depend on is unavailable.',
    'Keep your own copies of songs you care about. We are not responsible for loss of content stored in the Service.',
  ]],
  ['disclaimer', 'Disclaimers', [
    'The Service is provided "as is" and "as available". To the fullest extent the law allows, we disclaim all warranties, whether express or implied, including warranties of merchantability, fitness for a particular purpose and non-infringement.',
  ]],
  ['liability', 'Limitation of liability', [
    'To the fullest extent the law allows, Lyra will not be liable for any indirect, incidental, special or consequential losses, or for lost profits, revenue, data or goodwill.',
    'Our total liability for any claim relating to the Service is limited to the amount you paid us in the 12 months before the event giving rise to the claim, or ₹1,000 if you have not paid us anything.',
    'Nothing in these Terms limits liability that cannot be limited by law.',
  ]],
  ['indemnity', 'Your responsibility to us', [
    'If someone brings a claim against Lyra because of Your Content or because you broke these Terms, you agree to cover the reasonable costs and losses that result, to the extent the law allows.',
  ]],
  ['termination', 'Ending your use', [
    'You can stop using Lyra and delete your account at any time. We may suspend or end your access if you break these Terms, if we are required to by law, or if we stop offering the Service. Where reasonable, we will tell you first.',
    'When an account is closed, we delete Your Content within 30 days, except where we must keep it to meet legal obligations.',
  ]],
  ['changes', 'Changes to these terms', [
    'We may update these Terms from time to time. If a change is significant, we will tell you on the website or in the app before it takes effect. Continuing to use Lyra after the change means you accept the updated Terms.',
  ]],
  ['law', 'Governing law', [
    'These Terms are governed by the laws of India. Any dispute will be handled by the courts of India, unless the law of the country where you live gives you the right to bring a claim there.',
  ]],
];

const PRIVACY = [
  ['collect', 'What we collect', [
    'Account details from Google sign-in: your name, email address and profile picture.',
    'Content you provide: audio you upload or record, links you paste, videos you add to Reel Studio, and recordings you use to train your voice.',
    'What Lyra creates for you: converted songs, stems, MIDI, reels and personal voice models.',
    'Basic technical data needed to run the Service, such as error logs and the browser\'s local storage for settings like your last tab.',
  ]],
  ['use', 'How we use it', [
    'To provide the Service: process and convert your audio, train your personal voice, save your songs in My Songs, and render reels.',
    'To keep Lyra working and secure: fix errors, prevent abuse and enforce our Terms.',
    'We do not sell your personal data and we do not use your audio or voice to train models for other users.',
  ]],
  ['share', 'Who we share it with', [
    'Service providers that help run Lyra, such as Google (sign-in) and the cloud or GPU providers that process audio, only as needed to provide the Service.',
    'Authorities, if the law requires it, or to protect the rights and safety of users and others.',
  ]],
  ['keep', 'How long we keep it', [
    'Songs, uploads and voice models stay until you delete them or close your account. Temporary processing files are cleaned up automatically after a render.',
    'When you close your account, we delete your data within 30 days unless the law requires us to keep it longer.',
  ]],
  ['rights', 'Your choices and rights', [
    'You can delete individual songs and personal voices in the studio, and you can ask us to give you a copy of, correct, or delete your personal data.',
    'You can stop using Lyra at any time. Signing out does not delete your data; closing your account does.',
  ]],
  ['security', 'Security', [
    'We use reasonable measures to protect your data, but no online service can be completely secure. Keep your Google account secure, since it is how you sign in to Lyra.',
  ]],
  ['children', 'Children', [
    'Lyra is not meant for children under 13. If you believe a child under 13 has given us personal data, let us know and we will delete it.',
  ]],
  ['changes', 'Changes to this policy', [
    'We may update this policy. If the change is significant, we will tell you on the website or in the app before it takes effect.',
  ]],
];

export default function LegalPage({ kind = 'terms', anchor, onPage }) {
  const isTerms = kind === 'terms';
  const sections = isTerms ? TERMS : PRIVACY;
  useEffect(() => {
    if (!anchor) return;
    const t = setTimeout(() => document.getElementById(`legal-${anchor}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80);
    return () => clearTimeout(t);
  }, [anchor, kind]);

  return (
    <main className="relative text-white">
      <section className="relative pt-36 pb-12 px-4 sm:px-6 overflow-hidden">
        <div className="absolute inset-x-0 top-0 h-80 bg-gradient-to-b from-[#635bff]/15 via-[#e5468f]/8 to-transparent pointer-events-none" />
        <div className="relative max-w-5xl mx-auto">
          <div className="inline-flex p-1 rounded-full bg-[#ffffff]/85 shadow-[0_10px_30px_-18px_rgba(50,50,93,0.5)]">
            {[['terms', 'Terms & Conditions'], ['privacy', 'Privacy Policy']].map(([k, l]) => (
              <button key={k} type="button" onClick={() => onPage?.(k)}
                className={`h-9 px-4 rounded-full text-sm font-semibold transition cursor-pointer ${kind === k ? 'bg-[#0a2540]' : 'text-white/65 hover:text-white'}`}
                style={kind === k ? { color: '#ffffff' } : undefined}>{l}</button>
            ))}
          </div>
          <h1 className="mt-6 text-4xl sm:text-5xl font-bold tracking-[-0.03em]" style={{ fontFamily: 'var(--font-display)' }}>
            {isTerms ? 'Terms & Conditions' : 'Privacy Policy'}
          </h1>
          <p className="mt-3 text-white/55">Last updated {UPDATED}</p>
          <p className="mt-5 max-w-2xl text-white/70 leading-relaxed">
            {isTerms
              ? 'Please read these terms carefully. They explain what you can expect from Lyra and what we expect from you, especially when you use AI voices.'
              : 'This policy explains what information Lyra collects, why, and the choices you have.'}
          </p>
        </div>
      </section>

      <section className="px-4 sm:px-6 pb-24">
        <div className="max-w-5xl mx-auto grid lg:grid-cols-[220px_1fr] gap-10">
          <nav className="hidden lg:block">
            <div className="sticky top-28 space-y-1">
              <div className="text-xs font-semibold uppercase tracking-[0.16em] text-white/45 mb-3">Contents</div>
              {sections.map(([id, title], i) => (
                <button key={id} type="button" onClick={() => document.getElementById(`legal-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                  className="block w-full text-left text-sm text-white/65 hover:text-[#635bff] py-1 cursor-pointer">
                  <span className="font-mono text-[11px] text-white/35 mr-2">{String(i + 1).padStart(2, '0')}</span>{title}
                </button>
              ))}
            </div>
          </nav>

          <article className="rounded-[1.75rem] bg-[#ffffff]/85 backdrop-blur p-6 sm:p-10 shadow-[0_30px_60px_-34px_rgba(50,50,93,0.4)]">
            {sections.map(([id, title, paras], i) => (
              <section key={id} id={`legal-${id}`} className="scroll-mt-28 [&+&]:mt-10">
                <h2 className="text-xl font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>
                  <span className="text-[#635bff] mr-2">{i + 1}.</span>{title}
                </h2>
                {paras.length > 2 && !isTerms ? (
                  <ul className="mt-3 space-y-2 list-disc pl-5 text-[15px] text-white/75 leading-relaxed">{paras.map((p) => <li key={p}>{p}</li>)}</ul>
                ) : (
                  paras.map((p) => <p key={p} className="mt-3 text-[15px] text-white/75 leading-relaxed">{p}</p>)
                )}
              </section>
            ))}
            <section className="mt-10 pt-6 border-t border-[#0a2540]/[0.08]">
              <h2 className="text-xl font-bold text-white" style={{ fontFamily: 'var(--font-display)' }}>Contact</h2>
              <p className="mt-3 text-[15px] text-white/75 leading-relaxed">
                {CONTACT_EMAIL
                  ? <>Questions about these {isTerms ? 'terms' : 'policies'}? Email <a className="text-[#635bff] underline" href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.</>
                  : 'A contact email for questions about these terms and your data will be published here before paid plans open.'}
              </p>
            </section>
          </article>
        </div>
      </section>
    </main>
  );
}
