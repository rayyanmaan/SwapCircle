'use client';

import Footer from '@/components/Footer';

export default function CookiePolicyPage() {
  return (
    <main className="min-h-screen bg-paper">
      {/* Document Header */}
      <div className="max-w-3xl mx-auto px-4 sm:px-6 pt-16 md:pt-24 pb-4">
        <p className="microlabel text-accent mb-5">POLICIES</p>
        <h1 className="text-4xl md:text-5xl tracking-tight mb-5">Cookie Policy</h1>
        <p className="microlabel text-ink-faint">Last Updated: December 12, 2025</p>
      </div>

      {/* Content Section */}
      <div className="max-w-3xl mx-auto px-4 sm:px-6 pb-16 md:pb-24">
        <div>
          {/* Section 1 */}
          <section className="mt-12">
            <h2 className="text-2xl tracking-tight mb-6">What Are Cookies?</h2>
            <p className="text-ink-soft leading-relaxed">
              Cookies are small text files stored on your device when you visit our website or app. They help us remember your preferences, keep you logged in, and improve your experience on SwapCircle.
            </p>
          </section>

          {/* Section 2 */}
          <section className="mt-16 pt-8 border-t border-line">
            <h2 className="text-2xl tracking-tight mb-6">How SwapCircle Uses Cookies</h2>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Essential Cookies</h3>
            <p className="text-ink-soft leading-relaxed mb-3">These cookies are necessary for SwapCircle to function properly:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2 mb-6">
              <li><strong className="text-ink font-medium">Session Management:</strong> Keep you logged in across pages</li>
              <li><strong className="text-ink font-medium">Security:</strong> Detect and prevent fraudulent activity</li>
              <li><strong className="text-ink font-medium">Load Balancing:</strong> Ensure the platform runs smoothly</li>
            </ul>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Functional Cookies</h3>
            <p className="text-ink-soft leading-relaxed mb-3">These improve your experience by remembering your preferences:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2 mb-6">
              <li><strong className="text-ink font-medium">Language & Preferences:</strong> Remember your selected language and display settings</li>
              <li><strong className="text-ink font-medium">User Settings:</strong> Save your notification preferences and filter choices</li>
              <li><strong className="text-ink font-medium">Device Recognition:</strong> Remember which device you're using</li>
            </ul>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Analytics Cookies</h3>
            <p className="text-ink-soft leading-relaxed mb-3">We use these to understand how users interact with SwapCircle:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2 mb-6">
              <li><strong className="text-ink font-medium">Google Analytics:</strong> Track pages visited, time spent, and user flow</li>
              <li><strong className="text-ink font-medium">Firebase Analytics:</strong> Understand feature usage and user behavior</li>
              <li><strong className="text-ink font-medium">Heatmaps:</strong> See which areas of the page receive the most attention</li>
            </ul>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Marketing & Advertising Cookies</h3>
            <p className="text-ink-soft leading-relaxed mb-3">We use these to show you relevant ads and measure campaign effectiveness:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2">
              <li><strong className="text-ink font-medium">Facebook Pixel:</strong> Track conversions and show personalized ads</li>
              <li><strong className="text-ink font-medium">Google Ads:</strong> Remarketing to users who visited SwapCircle</li>
              <li><strong className="text-ink font-medium">Analytics Partners:</strong> Track campaign performance across platforms</li>
            </ul>
          </section>

          {/* Section 3 */}
          <section className="mt-16 pt-8 border-t border-line">
            <h2 className="text-2xl tracking-tight mb-6">How to Control Cookies</h2>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Browser Controls</h3>
            <p className="text-ink-soft leading-relaxed mb-3">Most browsers allow you to manage cookies through settings:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2 mb-4">
              <li><strong className="text-ink font-medium">Chrome:</strong> Settings → Privacy and security → Cookies and other site data</li>
              <li><strong className="text-ink font-medium">Firefox:</strong> Preferences → Privacy & Security → Cookies and Site Data</li>
              <li><strong className="text-ink font-medium">Safari:</strong> Preferences → Privacy → Manage website data</li>
              <li><strong className="text-ink font-medium">Edge:</strong> Settings → Privacy → Cookies and other site data</li>
            </ul>
            <p className="text-ink-soft leading-relaxed">You can accept all cookies, reject all, or accept only essential cookies.</p>

            <h3 className="text-xl tracking-tight mb-4 mt-8">Third-Party Opt-Outs</h3>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2">
              <li><strong className="text-ink font-medium">Digital Advertising Alliance:</strong> Visit www.aboutads.info/choices to opt out of interest-based ads</li>
              <li><strong className="text-ink font-medium">Google Ads Settings:</strong> Manage personalized ads at myadcenter.google.com</li>
              <li><strong className="text-ink font-medium">Facebook Ad Preferences:</strong> Adjust targeting at facebook.com/ads/preferences</li>
              <li><strong className="text-ink font-medium">Your Device:</strong> Most devices have app-tracking opt-out settings</li>
            </ul>
          </section>

          {/* Section 4 */}
          <section className="mt-16 pt-8 border-t border-line">
            <h2 className="text-2xl tracking-tight mb-6">Impact of Disabling Cookies</h2>
            <p className="text-ink-soft leading-relaxed mb-4">If you disable cookies, you may experience:</p>
            <ul className="list-disc pl-5 marker:text-ink-faint text-ink-soft leading-relaxed space-y-2 mb-4">
              <li>Inability to stay logged in</li>
              <li>Loss of saved preferences</li>
              <li>Reduced personalization</li>
              <li>Some features may not work properly</li>
            </ul>
            <p className="text-ink-soft leading-relaxed"><strong className="text-ink font-medium">Note:</strong> Essential cookies cannot be disabled without breaking core functionality.</p>
          </section>

          {/* Section 5 */}
          <section className="mt-16 pt-8 border-t border-line">
            <h2 className="text-2xl tracking-tight mb-6">Contact Us</h2>
            <p className="text-ink-soft leading-relaxed mb-4">If you have questions about our use of cookies, please contact us:</p>
            <div className="bg-surface border border-line rounded-[20px] p-6">
              <p className="microlabel text-ink-faint mb-1">Email</p>
              <p className="text-ink">support@swapcircle.com</p>
            </div>
          </section>

          <div className="mt-16 pt-8 border-t border-line">
            <p className="microlabel text-ink-faint">© 2025 SwapCircle. All rights reserved.</p>
          </div>
        </div>
      </div>

      {/* Footer */}
      <Footer />
    </main>
  );
}
