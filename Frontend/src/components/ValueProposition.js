const STEPS = [
  {
    n: '01',
    title: 'List your clothes',
    body: 'Upload photos of pieces you no longer wear and earn a credit for each one.',
  },
  {
    n: '02',
    title: 'Browse and discover',
    body: 'Explore pieces from other students on your campus, filtered to your taste.',
  },
  {
    n: '03',
    title: 'Swap with credits',
    body: 'Spend your credits to claim an item, then arrange pickup or delivery.',
  },
];

export default function ValueProposition() {
  return (
    <section id="how-it-works" className="bg-paper py-16 md:py-24 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto">
        {/* Section title */}
        <div className="max-w-2xl mb-12 md:mb-16">
          <span className="microlabel text-ink-faint block mb-4">How it works</span>
          <h2 className="text-3xl md:text-4xl tracking-tight text-ink">
            Three steps to a circular closet.
          </h2>
        </div>

        {/* Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5 md:gap-6">
          {STEPS.map((step) => (
            <div
              key={step.n}
              className="group bg-surface border border-line rounded-[20px] p-7 md:p-8 hover:border-ink transition-colors duration-200"
            >
              <span className="inline-flex items-center justify-center w-11 h-11 rounded-full border border-line font-display text-lg text-accent mb-6 group-hover:border-accent transition-colors duration-200">
                {step.n}
              </span>
              <h3 className="text-xl text-ink mb-2">{step.title}</h3>
              <p className="text-ink-soft leading-relaxed">{step.body}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
