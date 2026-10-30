import React, { useEffect, useMemo, useState } from 'react';
import WeatherForecast from '../components/WeatherForecast';

/* =========================================================
   FARMING SUPPORT DATA
   ========================================================= */

const experts = [
  {
    id: 'crop-planning',
    icon: '🌾',
    title: 'Crop Planning Advisor',
    description:
      'Get guidance on crop selection, crop rotation, seasonal planning and crop growth stages.',
    topics: ['Crop selection', 'Crop rotation', 'Seasonal planning'],
    color: 'emerald',
  },
  {
    id: 'soil-health',
    icon: '🧪',
    title: 'Soil Health Advisor',
    description:
      'Understand soil-test reports, nutrient measurements, soil structure and soil improvement.',
    topics: ['Soil testing', 'Nutrient management', 'Soil health'],
    color: 'amber',
  },
  {
    id: 'plant-health',
    icon: '🌿',
    title: 'Plant Health Advisor',
    description:
      'Discuss crop symptoms, pest monitoring, disease prevention and responsible treatment options.',
    topics: ['Pest monitoring', 'Disease prevention', 'Plant health'],
    color: 'lime',
  },
  {
    id: 'water-management',
    icon: '💧',
    title: 'Water & Irrigation Advisor',
    description:
      'Explore irrigation methods, water conservation, drainage and field moisture management.',
    topics: ['Irrigation', 'Water conservation', 'Drainage'],
    color: 'sky',
  },
];

const learningResources = [
  {
    id: 'soil-testing',
    icon: '🧪',
    category: 'Soil health',
    duration: '5 min read',
    title: 'How to understand a soil-test report',
    summary:
      'Learn how to read the measurements in a soil report before making nutrient-management decisions.',
    steps: [
      'Check the sample location and collection date.',
      'Read the units alongside nitrogen, phosphorus, potassium and pH values.',
      'Compare results with the laboratory interpretation and locally recommended ranges.',
      'Keep the report for comparison with future soil tests.',
    ],
  },
  {
    id: 'crop-planning',
    icon: '🌾',
    category: 'Crop planning',
    duration: '6 min read',
    title: 'Prepare for your next growing season',
    summary:
      'Use field history, available water and reliable local crop information when planning your next crop.',
    steps: [
      'Review the previous crop and any issues observed in the field.',
      'Check the available soil-test results and drainage conditions.',
      'Compare candidate crops against verified regional requirements.',
      'Confirm local crop calendars, variety recommendations and market considerations.',
    ],
  },
  {
    id: 'irrigation',
    icon: '💧',
    category: 'Water management',
    duration: '6 min read',
    title: 'Plan irrigation around crop needs',
    summary:
      'Understand why crop stage, soil moisture and recent rainfall matter when planning irrigation.',
    steps: [
      'Check moisture in the active root zone where practical.',
      'Consider crop growth stage and recent rainfall observations.',
      'Inspect irrigation equipment for leaks or uneven water delivery.',
      'Follow crop-specific local advice rather than applying the same schedule to every field.',
    ],
  },
  {
    id: 'pest-monitoring',
    icon: '🔎',
    category: 'Crop health',
    duration: '4 min read',
    title: 'A simple field inspection routine',
    summary:
      'Regular field observations help you record changes and provide useful information to an advisor.',
    steps: [
      'Inspect several parts of the field rather than a single plant.',
      'Record the crop stage and the location of affected plants.',
      'Take clear photographs of symptoms in good light.',
      'Confirm the diagnosis before choosing a treatment.',
    ],
  },
  {
    id: 'responsible-inputs',
    icon: '🛡️',
    category: 'Responsible farming',
    duration: '5 min read',
    title: 'Use farm inputs safely',
    summary:
      'Good identification and careful label-led use help protect farmers, crops and the environment.',
    steps: [
      'Identify the problem before selecting a product.',
      'Consider locally recommended integrated pest-management practices.',
      'Follow the product label and protective-equipment requirements.',
      'Store farm inputs in their original labelled containers, away from children and animals.',
    ],
  },
  {
    id: 'farm-records',
    icon: '📒',
    category: 'Farm management',
    duration: '3 min read',
    title: 'Keep a simple farm diary',
    summary:
      'Consistent records make it easier to review the season and understand past decisions.',
    steps: [
      'Record the field, crop and variety where known.',
      'Note rainfall observations, irrigation and field inspections.',
      'Record the actual quantities and costs of farm inputs.',
      'Review records across seasons without assuming every season will be the same.',
    ],
  },
];

const farmingTips = [
  {
    icon: '🌱',
    category: 'Before planting',
    title: 'Start with your field information',
    description:
      'Review field history, drainage and available soil-test reports before choosing a crop or nutrient treatment.',
  },
  {
    icon: '🔍',
    category: 'Crop monitoring',
    title: 'Observe changes early',
    description:
      'Inspect different areas of your field regularly and record unusual symptoms before deciding on treatment.',
  },
  {
    icon: '💧',
    category: 'Water management',
    title: 'Check before irrigating',
    description:
      'Consider crop stage, available moisture, recent rainfall and local irrigation guidance rather than relying on a fixed timer alone.',
  },
  {
    icon: '🧤',
    category: 'Responsible farming',
    title: 'Confirm the problem first',
    description:
      'Seek a reliable diagnosis and follow locally applicable recommendations before applying crop treatments.',
  },
];

const faqs = [
  {
    question: 'How can I connect with a farming expert?',
    answer:
      'Choose the type of advisor you need, complete the call-request form and submit your details. A real booking requires a connected expert-booking backend. Until that service is configured, KRISHI will clearly tell you that the request has only been saved locally.',
  },
  {
    question: 'What should I prepare before an expert call?',
    answer:
      'Keep the crop name, growth stage, district and a short explanation of your problem ready. For soil questions, have the soil-test report and its measurement units available. Clear photographs can also help when discussing crop symptoms.',
  },
  {
    question: 'Can KRISHI determine soil fertility from a photograph?',
    answer:
      'No. An image classifier can provide an experimental visual soil-class label, but a photograph does not measure soil pH, nitrogen, phosphorus, potassium, moisture or fertility. Use appropriate testing for those measurements.',
  },
  {
    question: 'Are all farming tips specific to my location?',
    answer:
      'The learning guides provide general educational information. Crop varieties, planting windows, nutrient requirements and pest treatments depend on local conditions. Confirm field-specific decisions using reliable local agricultural guidance.',
  },
  {
    question: 'Does the weather section show live weather?',
    answer:
      'The weather section uses KRISHI’s configured weather component. Its actual availability depends on the weather service and location lookup. The general farming tips on this page are not live, location-specific alerts.',
  },
  {
    question: 'Do I need technical knowledge to use the support system?',
    answer:
      'No. Start by choosing the subject you need help with. You can explore the learning guides or prepare a question for an advisor without using the advanced Smart Farming tools.',
  },
  {
    question: 'Can I use this page on my phone?',
    answer:
      'Yes. The cards, learning guides and forms are designed to adapt to smaller screens.',
  },
];

/* =========================================================
   REUSABLE UI COMPONENTS
   ========================================================= */

function Eyebrow({ children }) {
  return (
    <span className="mb-4 inline-flex items-center gap-2 rounded-full border border-emerald-300/20 bg-emerald-300/[0.08] px-4 py-2 text-xs font-bold uppercase tracking-[0.18em] text-emerald-200">
      <span className="h-2 w-2 rounded-full bg-emerald-300" />
      {children}
    </span>
  );
}

function SectionHeader({ eyebrow, title, description }) {
  return (
    <div className="max-w-3xl">
      {eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}

      <h2 className="text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
        {title}
      </h2>

      {description && (
        <p className="mt-4 text-base leading-7 text-slate-300 sm:text-lg">
          {description}
        </p>
      )}
    </div>
  );
}

function ExpertCard({ expert, onRequestCall }) {
  return (
    <article className="group flex h-full flex-col rounded-3xl border border-white/10 bg-[#0d2118] p-6 transition duration-300 hover:-translate-y-1 hover:border-emerald-300/30 hover:bg-[#10281d] hover:shadow-xl hover:shadow-emerald-950/20">
      <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-white/10 bg-gradient-to-br from-emerald-300/20 to-green-500/5 text-3xl">
        {expert.icon}
      </div>

      <p className="mt-5 text-xs font-bold uppercase tracking-[0.16em] text-emerald-300">
        Farming support
      </p>

      <h3 className="mt-2 text-xl font-bold text-white">
        {expert.title}
      </h3>

      <p className="mt-3 min-h-[4.5rem] text-sm leading-6 text-slate-400">
        {expert.description}
      </p>

      <div className="mt-5 flex flex-wrap gap-2">
        {expert.topics.map((topic) => (
          <span
            key={topic}
            className="rounded-full border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs text-slate-300"
          >
            {topic}
          </span>
        ))}
      </div>

      <button
        type="button"
        onClick={() => onRequestCall(expert)}
        className="mt-7 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-400 px-4 py-3 font-extrabold text-[#052014] transition hover:bg-emerald-300 focus:outline-none focus:ring-2 focus:ring-emerald-200 focus:ring-offset-2 focus:ring-offset-[#0d2118]"
      >
        Request a call
        <span aria-hidden="true">↗</span>
      </button>
    </article>
  );
}

function LearningCard({ resource, expanded, onToggle }) {
  return (
    <article className="rounded-2xl border border-white/10 bg-white/[0.035] p-5 transition hover:border-emerald-300/25 hover:bg-white/[0.055]">
      <div className="flex items-start justify-between gap-4">
        <span className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-300/10 text-2xl">
          {resource.icon}
        </span>

        <span className="rounded-full border border-white/10 px-3 py-1 text-[11px] font-semibold text-slate-400">
          {resource.duration}
        </span>
      </div>

      <p className="mt-5 text-xs font-bold uppercase tracking-[0.15em] text-emerald-300">
        {resource.category}
      </p>

      <h3 className="mt-2 text-lg font-bold leading-snug text-white">
        {resource.title}
      </h3>

      <p className="mt-3 text-sm leading-6 text-slate-400">
        {resource.summary}
      </p>

      {expanded && (
        <div className="mt-5 border-t border-white/10 pt-5">
          <ol className="space-y-3">
            {resource.steps.map((step, index) => (
              <li key={step} className="flex gap-3 text-sm leading-6 text-slate-300">
                <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-300/10 text-xs font-bold text-emerald-200">
                  {index + 1}
                </span>
                <span>{step}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        className="mt-5 inline-flex items-center gap-2 text-sm font-bold text-emerald-300 hover:text-emerald-200"
      >
        {expanded ? 'Close guide' : 'Read guide'}
        <span aria-hidden="true">{expanded ? '−' : '→'}</span>
      </button>
    </article>
  );
}

/* =========================================================
   EXPERT CALL REQUEST MODAL
   ========================================================= */

function ExpertBookingModal({ expert, onClose }) {
  const [form, setForm] = useState({
    name: '',
    phone: '',
    location: '',
    topic: '',
    callbackWindow: 'Flexible',
    notes: '',
  });

  const [status, setStatus] = useState({
    type: 'idle',
    message: '',
  });

  const bookingEndpoint = import.meta.env.VITE_EXPERT_BOOKING_API_URL;

  useEffect(() => {
    function handleEscape(event) {
      if (event.key === 'Escape') onClose();
    }

    window.addEventListener('keydown', handleEscape);

    return () => {
      window.removeEventListener('keydown', handleEscape);
    };
  }, [onClose]);

  function updateField(event) {
    const { name, value } = event.target;

    setForm((current) => ({
      ...current,
      [name]: value,
    }));
  }

  async function submitRequest(event) {
    event.preventDefault();

    setStatus({
      type: 'loading',
      message: 'Submitting your request…',
    });

    const request = {
      expertId: expert.id,
      expertType: expert.title,
      name: form.name.trim(),
      phone: form.phone.trim(),
      location: form.location.trim(),
      topic: form.topic.trim(),
      preferredCallbackWindow: form.callbackWindow,
      notes: form.notes.trim(),
      createdAt: new Date().toISOString(),
    };

    try {
      if (bookingEndpoint) {
        const response = await fetch(bookingEndpoint, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify(request),
        });

        if (!response.ok) {
          throw new Error(`Booking service returned HTTP ${response.status}.`);
        }

        const responseBody =
          response.status === 204
            ? {}
            : await response.json().catch(() => ({}));

        setStatus({
          type: 'success',
          message:
            responseBody.message ||
            'Your call request has been submitted successfully.',
        });

        return;
      }

      // Explicit demo mode: no expert is notified without a backend.
      const storageKey = 'krishiExpertCallRequests';
      const previousRequests = JSON.parse(
        window.localStorage.getItem(storageKey) || '[]'
      );

      window.localStorage.setItem(
        storageKey,
        JSON.stringify([...previousRequests, request])
      );

      setStatus({
        type: 'demo',
        message:
          'Your request has been saved in this browser for demonstration. No expert has been notified because the expert-booking API is not configured.',
      });
    } catch (error) {
      setStatus({
        type: 'error',
        message:
          error instanceof Error
            ? error.message
            : 'Unable to submit the request. Please try again.',
      });
    }
  }

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center overflow-y-auto bg-black/75 p-4 backdrop-blur-sm"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="expert-booking-title"
        className="my-auto w-full max-w-xl rounded-3xl border border-emerald-200/20 bg-[#0b1c14] p-6 shadow-2xl sm:p-8"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <Eyebrow>Expert consultation</Eyebrow>

            <h2
              id="expert-booking-title"
              className="text-2xl font-extrabold text-white"
            >
              Request a call
            </h2>

            <p className="mt-2 text-sm leading-6 text-slate-400">
              Support topic:{' '}
              <span className="font-semibold text-emerald-200">
                {expert.title}
              </span>
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close call request"
            className="flex h-10 w-10 items-center justify-center rounded-full border border-white/10 bg-white/5 text-2xl text-white hover:bg-white/10"
          >
            &times;
          </button>
        </div>

        {status.type === 'success' || status.type === 'demo' ? (
          <div
            className="mt-6 rounded-2xl border border-emerald-300/20 bg-emerald-300/[0.08] p-5"
            role="status"
          >
            <span className="text-3xl" aria-hidden="true">
              {status.type === 'success' ? '✅' : '📝'}
            </span>

            <h3 className="mt-3 text-lg font-bold text-white">
              {status.type === 'success'
                ? 'Request received'
                : 'Demo request saved'}
            </h3>

            <p className="mt-2 text-sm leading-6 text-slate-300">
              {status.message}
            </p>

            <button
              type="button"
              onClick={onClose}
              className="mt-5 rounded-xl bg-emerald-400 px-5 py-3 font-bold text-[#052014] hover:bg-emerald-300"
            >
              Done
            </button>
          </div>
        ) : (
          <form onSubmit={submitRequest} className="mt-6 space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm font-semibold text-slate-200">
                Full name *
                <input
                  required
                  name="name"
                  value={form.name}
                  onChange={updateField}
                  autoComplete="name"
                  className="mt-2 w-full rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300"
                  placeholder="Your name"
                />
              </label>

              <label className="block text-sm font-semibold text-slate-200">
                Phone number *
                <input
                  required
                  name="phone"
                  value={form.phone}
                  onChange={updateField}
                  autoComplete="tel"
                  inputMode="tel"
                  className="mt-2 w-full rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300"
                  placeholder="Your contact number"
                />
              </label>
            </div>

            <label className="block text-sm font-semibold text-slate-200">
              Village, district or state
              <input
                name="location"
                value={form.location}
                onChange={updateField}
                autoComplete="address-level2"
                className="mt-2 w-full rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300"
                placeholder="e.g. Gurugram, Haryana"
              />
            </label>

            <label className="block text-sm font-semibold text-slate-200">
              What do you need help with? *
              <input
                required
                name="topic"
                value={form.topic}
                onChange={updateField}
                className="mt-2 w-full rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300"
                placeholder="Describe your farming question"
              />
            </label>

            <label className="block text-sm font-semibold text-slate-200">
              Preferred callback time
              <select
                name="callbackWindow"
                value={form.callbackWindow}
                onChange={updateField}
                className="mt-2 w-full rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none focus:border-emerald-300"
              >
                <option>Flexible</option>
                <option>Morning</option>
                <option>Afternoon</option>
                <option>Evening</option>
              </select>
            </label>

            <label className="block text-sm font-semibold text-slate-200">
              Additional details (optional)
              <textarea
                name="notes"
                value={form.notes}
                onChange={updateField}
                rows={3}
                className="mt-2 w-full resize-y rounded-xl border border-white/10 bg-[#10271b] px-4 py-3 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300"
                placeholder="Crop, growth stage, symptoms or other details"
              />
            </label>

            {status.type === 'error' && (
              <p
                role="alert"
                className="rounded-xl border border-red-400/20 bg-red-400/10 p-3 text-sm text-red-200"
              >
                {status.message}
              </p>
            )}

            <p className="text-xs leading-5 text-slate-500">
              Do not include passwords, financial information or other
              sensitive details.
            </p>

            <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
              <button
                type="button"
                onClick={onClose}
                className="rounded-xl border border-white/15 px-5 py-3 font-semibold text-slate-200 hover:bg-white/5"
              >
                Cancel
              </button>

              <button
                disabled={status.type === 'loading'}
                type="submit"
                className="rounded-xl bg-emerald-400 px-5 py-3 font-extrabold text-[#052014] transition hover:bg-emerald-300 disabled:cursor-wait disabled:opacity-60"
              >
                {status.type === 'loading'
                  ? 'Submitting…'
                  : 'Submit call request'}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}

/* =========================================================
   MAIN FARMING SUPPORT PAGE
   ========================================================= */

export default function FarmingSupport() {
  const [bookingExpert, setBookingExpert] = useState(null);
  const [expandedGuide, setExpandedGuide] = useState('');
  const [activeFaq, setActiveFaq] = useState(0);
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('All guides');

  const categories = useMemo(
    () => ['All guides', ...new Set(learningResources.map((item) => item.category))],
    []
  );

  const filteredGuides = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();

    return learningResources.filter((resource) => {
      const searchableText = [
        resource.title,
        resource.category,
        resource.summary,
        ...resource.steps,
      ]
        .join(' ')
        .toLowerCase();

      const matchesSearch = !query || searchableText.includes(query);
      const matchesCategory =
        selectedCategory === 'All guides' ||
        resource.category === selectedCategory;

      return matchesSearch && matchesCategory;
    });
  }, [searchTerm, selectedCategory]);

  function scrollToSection(id) {
    document.getElementById(id)?.scrollIntoView({
      behavior: 'smooth',
      block: 'start',
    });
  }

  return (
    <main className="min-h-screen overflow-hidden bg-[#06140d] text-white selection:bg-emerald-300 selection:text-[#052014]">
      {/* ================= HERO ================= */}

      <section className="relative isolate border-b border-emerald-200/10 bg-[radial-gradient(ellipse_at_80%_15%,rgba(16,185,129,0.17),transparent_35%),radial-gradient(ellipse_at_10%_95%,rgba(132,204,22,0.10),transparent_35%),linear-gradient(135deg,#071a11_0%,#07140e_58%,#0a2116_100%)]">
        <div
          className="pointer-events-none absolute inset-0 -z-10 opacity-[0.10]"
          style={{
            backgroundImage:
              'linear-gradient(rgba(255,255,255,.15) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.15) 1px, transparent 1px)',
            backgroundSize: '54px 54px',
          }}
        />

        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-20 lg:grid-cols-[1.2fr_.8fr] lg:px-8 lg:py-24">
          <div>
            <Eyebrow>KRISHI · Farmer-first support</Eyebrow>

            <h1 className="max-w-3xl text-4xl font-black leading-[1.05] tracking-tight text-white sm:text-5xl lg:text-6xl">
              Better farming
              <br />
              starts with the
              <br />
              <span className="text-emerald-300">right guidance.</span>
            </h1>

            <p className="mt-6 max-w-2xl text-base leading-8 text-slate-300 sm:text-lg">
              Learn practical farming skills, explore helpful guides and prepare
              questions for agricultural experts—all in one farmer-focused
              support space.
            </p>

            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <button
                type="button"
                onClick={() => scrollToSection('expert-connect')}
                className="rounded-xl bg-emerald-400 px-6 py-3.5 font-extrabold text-[#052014] shadow-lg shadow-emerald-950/30 transition hover:-translate-y-0.5 hover:bg-emerald-300"
              >
                Connect with an expert ↗
              </button>

              <button
                type="button"
                onClick={() => scrollToSection('learning-hub')}
                className="rounded-xl border border-white/15 bg-white/[0.04] px-6 py-3.5 font-bold text-white transition hover:border-emerald-200/40 hover:bg-white/[0.08]"
              >
                Explore learning guides
              </button>
            </div>

            <div className="mt-8 flex flex-wrap gap-x-5 gap-y-3 text-sm text-slate-400">
              <span>✓ Practical learning</span>
              <span>✓ Crop and soil education</span>
              <span>✓ Expert-call requests</span>
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-lg">
            <div className="absolute -inset-5 rounded-[2.5rem] bg-emerald-400/10 blur-3xl" />

            <div className="relative rounded-[2rem] border border-emerald-200/20 bg-gradient-to-br from-[#143526] via-[#0d2419] to-[#08170f] p-6 shadow-2xl shadow-black/30 sm:p-8">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-300">
                    Your support desk
                  </p>

                  <h2 className="mt-2 text-2xl font-extrabold text-white">
                    What do you need help with?
                  </h2>
                </div>

                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-emerald-200/15 bg-emerald-300/10 text-3xl">
                  🌱
                </span>
              </div>

              <div className="mt-6 space-y-3">
                {[
                  {
                    icon: '📞',
                    title: 'Talk to an expert',
                    text: 'Prepare a request around your farming question.',
                    action: () => scrollToSection('expert-connect'),
                  },
                  {
                    icon: '📚',
                    title: 'Learn a farming skill',
                    text: 'Open step-by-step educational guides.',
                    action: () => scrollToSection('learning-hub'),
                  },
                  {
                    icon: '🌦️',
                    title: 'Check weather information',
                    text: 'Review the configured weather widget.',
                    action: () => scrollToSection('weather-support'),
                  },
                ].map((item) => (
                  <button
                    key={item.title}
                    type="button"
                    onClick={item.action}
                    className="flex w-full items-center gap-4 rounded-2xl border border-white/10 bg-black/15 p-4 text-left transition hover:border-emerald-200/30 hover:bg-emerald-300/[0.06]"
                  >
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/[0.06] text-xl">
                      {item.icon}
                    </span>

                    <span className="min-w-0 flex-1">
                      <span className="block font-bold text-white">
                        {item.title}
                      </span>

                      <span className="mt-1 block text-sm leading-5 text-slate-400">
                        {item.text}
                      </span>
                    </span>

                    <span className="text-lg text-emerald-300">→</span>
                  </button>
                ))}
              </div>

              <p className="mt-5 text-xs leading-5 text-slate-500">
                Expert-call submission requires a configured booking service.
                The page indicates when it is running in demonstration mode.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* ================= EXPERT CONNECTION ================= */}

      <section
        id="expert-connect"
        className="scroll-mt-24 mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8"
      >
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <SectionHeader
            eyebrow="Farmer-to-expert"
            title="Get help with the questions that matter on your farm"
            description="Choose the type of guidance you need. Share your question and basic farm context in a call-request form."
          />

          <div className="max-w-sm rounded-2xl border border-amber-200/15 bg-amber-200/[0.05] p-4 text-sm leading-6 text-amber-100/80">
            ℹ️ Advisor availability and individual credentials must be
            configured and verified by the connected service.
          </div>
        </div>

        <div className="mt-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-4">
          {experts.map((expert) => (
            <ExpertCard
              key={expert.id}
              expert={expert}
              onRequestCall={setBookingExpert}
            />
          ))}
        </div>
      </section>

      {/* ================= LEARNING HUB ================= */}

      <section
        id="learning-hub"
        className="scroll-mt-24 border-y border-white/[0.07] bg-[#0a1c13]"
      >
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8">
          <SectionHeader
            eyebrow="KRISHI learning hub"
            title="Small lessons. More confident decisions."
            description="Explore straightforward guides about soil testing, crop health, irrigation and everyday farm management."
          />

          <div className="mt-8 flex flex-col gap-3 lg:flex-row">
            <label className="relative block flex-1">
              <span className="sr-only">Search learning guides</span>

              <span className="pointer-events-none absolute inset-y-0 left-4 flex items-center text-lg text-slate-400">
                ⌕
              </span>

              <input
                value={searchTerm}
                onChange={(event) => setSearchTerm(event.target.value)}
                placeholder="Search guides, e.g. soil, water, pests…"
                className="w-full rounded-xl border border-white/10 bg-[#07150e] py-3.5 pl-11 pr-4 text-white outline-none placeholder:text-slate-500 focus:border-emerald-300/50"
              />
            </label>

            <label>
              <span className="sr-only">Filter learning category</span>

              <select
                value={selectedCategory}
                onChange={(event) => setSelectedCategory(event.target.value)}
                className="w-full rounded-xl border border-white/10 bg-[#07150e] px-4 py-3.5 text-white outline-none focus:border-emerald-300/50 lg:min-w-56"
              >
                {categories.map((category) => (
                  <option key={category}>{category}</option>
                ))}
              </select>
            </label>
          </div>

          <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {filteredGuides.map((resource) => (
              <LearningCard
                key={resource.id}
                resource={resource}
                expanded={expandedGuide === resource.id}
                onToggle={() =>
                  setExpandedGuide((current) =>
                    current === resource.id ? '' : resource.id
                  )
                }
              />
            ))}
          </div>

          {filteredGuides.length === 0 && (
            <div className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-8 text-center">
              <p className="font-bold text-white">
                No guides match your search
              </p>

              <p className="mt-2 text-sm text-slate-400">
                Try a different keyword or select All guides.
              </p>
            </div>
          )}

          <p className="mt-6 text-sm text-slate-500">
            Showing {filteredGuides.length} of {learningResources.length} guides.
          </p>
        </div>
      </section>

      {/* ================= FARMING TIPS ================= */}

      <section
        id="farming-tips"
        className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8"
      >
        <SectionHeader
          eyebrow="Field notes"
          title="Practical farming tips to keep close"
          description="General reminders for planning, observation and responsible farm management. Confirm crop-specific decisions using trusted local agricultural guidance."
        />

        <div className="mt-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {farmingTips.map((tip, index) => (
            <article
              key={tip.title}
              className="relative overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-b from-[#10291d] to-[#0a1911] p-5"
            >
              <span className="absolute right-4 top-3 text-5xl font-black text-white/[0.04]">
                0{index + 1}
              </span>

              <span className="flex h-12 w-12 items-center justify-center rounded-xl border border-emerald-200/10 bg-emerald-300/[0.08] text-2xl">
                {tip.icon}
              </span>

              <p className="mt-5 text-xs font-bold uppercase tracking-[0.15em] text-emerald-300">
                {tip.category}
              </p>

              <h3 className="mt-2 text-lg font-bold leading-snug text-white">
                {tip.title}
              </h3>

              <p className="mt-3 text-sm leading-6 text-slate-400">
                {tip.description}
              </p>
            </article>
          ))}
        </div>
      </section>

      {/* ================= WEATHER SUPPORT ================= */}

      <section
        id="weather-support"
        className="scroll-mt-24 border-y border-white/[0.07] bg-[#0a1c13]"
      >
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8">
          <div className="grid gap-8 lg:grid-cols-[0.75fr_1.25fr] lg:items-start">
            <div>
              <SectionHeader
                eyebrow="Weather awareness"
                title="Plan with weather information"
                description="Review available weather conditions for your selected location before planning weather-sensitive field activities."
              />

              <div className="mt-6 space-y-4 text-sm leading-6 text-slate-300">
                <p className="flex gap-3">
                  <span className="text-emerald-300">✓</span>
                  Check weather conditions before operations that may be
                  affected by rain or strong winds.
                </p>

                <p className="flex gap-3">
                  <span className="text-emerald-300">✓</span>
                  Compare rainfall forecasts with field conditions and crop
                  stage.
                </p>

                <p className="flex gap-3">
                  <span className="text-emerald-300">✓</span>
                  Refer to official local alerts for severe-weather guidance.
                </p>
              </div>
            </div>

            <div className="min-w-0 overflow-hidden rounded-3xl border border-white/10 bg-[#07150e] p-3 sm:p-5">
              <WeatherForecast />
            </div>
          </div>
        </div>
      </section>

      {/* ================= CTA ================= */}

      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-[2rem] border border-emerald-200/15 bg-[radial-gradient(ellipse_at_85%_0%,rgba(52,211,153,.20),transparent_35%),linear-gradient(120deg,#123322,#0b2016)] p-7 sm:p-10 lg:flex lg:items-center lg:justify-between lg:gap-8">
          <div className="max-w-2xl">
            <Eyebrow>Take the next step</Eyebrow>

            <h2 className="text-2xl font-extrabold text-white sm:text-3xl">
              Have a question about your farm?
            </h2>

            <p className="mt-3 text-base leading-7 text-slate-300">
              Find the right support topic or explore a practical guide before
              speaking with an advisor.
            </p>
          </div>

          <div className="mt-6 flex flex-col gap-3 sm:flex-row lg:mt-0 lg:shrink-0">
            <button
              type="button"
              onClick={() => scrollToSection('expert-connect')}
              className="rounded-xl bg-emerald-400 px-5 py-3 font-extrabold text-[#052014] hover:bg-emerald-300"
            >
              Find support
            </button>

            <button
              type="button"
              onClick={() => scrollToSection('learning-hub')}
              className="rounded-xl border border-white/15 bg-white/[0.04] px-5 py-3 font-bold text-white hover:bg-white/[0.08]"
            >
              Browse guides
            </button>
          </div>
        </div>
      </section>

      {/* ================= FAQ — LAST SECTION ================= */}

      <section
        id="faq"
        className="scroll-mt-24 border-t border-white/[0.07] bg-[#081810]"
      >
        <div className="mx-auto max-w-4xl px-4 py-16 sm:px-6 sm:py-20 lg:px-8">
          <div className="mx-auto max-w-3xl text-center">
            <Eyebrow>Frequently asked questions</Eyebrow>

            <h2 className="text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
              Answers before you get started
            </h2>

            <p className="mt-4 text-base leading-7 text-slate-300">
              Learn how expert requests, educational guides and digital
              farming tools work.
            </p>
          </div>

          <div className="mt-9 space-y-3">
            {faqs.map((faq, index) => {
              const isOpen = activeFaq === index;

              return (
                <article
                  key={faq.question}
                  className={`overflow-hidden rounded-2xl border ${
                    isOpen
                      ? 'border-emerald-300/25 bg-emerald-300/[0.04]'
                      : 'border-white/10 bg-white/[0.025]'
                  }`}
                >
                  <h3>
                    <button
                      type="button"
                      className="flex w-full items-center justify-between gap-5 px-5 py-5 text-left sm:px-6"
                      aria-expanded={isOpen}
                      onClick={() => setActiveFaq(isOpen ? -1 : index)}
                    >
                      <span className="font-bold leading-6 text-white">
                        {faq.question}
                      </span>

                      <span
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${
                          isOpen
                            ? 'border-emerald-300/30 bg-emerald-300/10 text-emerald-200'
                            : 'border-white/10 text-slate-400'
                        }`}
                        aria-hidden="true"
                      >
                        {isOpen ? '−' : '+'}
                      </span>
                    </button>
                  </h3>

                  {isOpen && (
                    <div className="px-5 pb-5 text-sm leading-7 text-slate-300 sm:px-6 sm:pb-6">
                      <p>{faq.answer}</p>
                    </div>
                  )}
                </article>
              );
            })}
          </div>

          <p className="mt-8 text-center text-xs leading-5 text-slate-500">
            KRISHI provides educational support. Confirm field-specific
            decisions, regulated input use and urgent plant-health issues with
            qualified local agricultural professionals.
          </p>
        </div>
      </section>

      {bookingExpert && (
        <ExpertBookingModal
          expert={bookingExpert}
          onClose={() => setBookingExpert(null)}
        />
      )}
    </main>
  );
}