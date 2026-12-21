from typing import TypedDict


class FaqEntry(TypedDict):
    topic: str
    keywords: list[str]
    answer: str


AGENCY_NAME = "Northbeam Digital"

AGENCY_INTRO = (
    f"You're chatting with the {AGENCY_NAME} support assistant. "
    "Northbeam Digital is a full-service digital agency offering web design & development, "
    "branding, SEO, paid media, and analytics. We're happy to help with services, plans, "
    "pricing, billing, support hours, and policies."
)

FAQ_ENTRIES: list[FaqEntry] = [
    {
        "topic": "Services overview",
        "keywords": ["services", "what do you do", "offer", "solutions"],
        "answer": (
            "Northbeam Digital offers five core services: (1) Web Design & Development, "
            "(2) Brand Identity & Strategy, (3) SEO & Content Marketing, "
            "(4) Paid Media Management (Google, Meta, LinkedIn), and "
            "(5) Analytics & Conversion Optimization. You can bundle any of these into a "
            "monthly retainer or buy them as one-off projects."
        ),
    },
    {
        "topic": "Web design",
        "keywords": [
            "website",
            "web design",
            "landing page",
            "redesign",
            "development",
            "wordpress",
            "shopify",
        ],
        "answer": (
            "Our Web Design & Development team builds marketing sites, e-commerce stores "
            "(Shopify and WooCommerce), and custom web apps. A typical 8–12 page marketing "
            "site takes 4–6 weeks and starts at $8,000 as a one-off project. Every build "
            "includes responsive design, SEO basics, analytics setup, and 30 days of "
            "post-launch support."
        ),
    },
    {
        "topic": "Branding",
        "keywords": ["branding", "logo", "brand identity", "rebrand", "style guide"],
        "answer": (
            "Brand Identity projects include logo design (3 initial concepts, unlimited "
            "revisions on the chosen direction), a color and typography system, and a full "
            "style guide. Branding engagements start at $5,000 and typically take 3–4 weeks. "
            "Retainer clients get brand refreshes included in the Growth plan and above."
        ),
    },
    {
        "topic": "SEO",
        "keywords": [
            "seo",
            "search engine",
            "ranking",
            "keywords",
            "organic",
            "content marketing",
            "blog",
        ],
        "answer": (
            "Our SEO & Content Marketing service covers technical audits, keyword research, "
            "on-page optimization, and monthly content production (2–4 articles). Retainers "
            "start at $2,500/month. Clients typically see measurable ranking improvements "
            "within 3–4 months; we report on rankings, traffic, and conversions monthly."
        ),
    },
    {
        "topic": "Paid media",
        "keywords": [
            "ads",
            "paid media",
            "google ads",
            "facebook ads",
            "ppc",
            "campaigns",
            "advertising",
        ],
        "answer": (
            "Paid Media Management covers Google Ads, Meta (Facebook/Instagram), and "
            "LinkedIn campaigns. We charge a flat management fee starting at $1,500/month "
            "plus your ad spend — we never take a percentage of spend. The fee includes "
            "creative testing, audience management, and weekly optimization."
        ),
    },
    {
        "topic": "Analytics",
        "keywords": ["analytics", "reporting", "dashboard", "conversion", "tracking", "ga4"],
        "answer": (
            "Analytics & Conversion Optimization includes GA4 setup, conversion tracking, "
            "custom dashboards, and A/B testing. It is included in the Growth and Enterprise "
            "plans, or available as a $1,200/month standalone service."
        ),
    },
    {
        "topic": "Plans",
        "keywords": ["plans", "plan", "tier", "packages", "retainer", "subscription"],
        "answer": (
            "We offer three monthly plans: Starter ($1,900/month — one service channel, "
            "monthly reporting), Growth ($3,800/month — two service channels, weekly "
            "reporting, quarterly strategy sessions), and Enterprise ($7,500+/month — full "
            "multi-channel support, dedicated strategist, SLA-backed support). All plans are "
            "month-to-month after an initial 3-month term. You can upgrade, downgrade, or "
            "cancel at the end of any month."
        ),
    },
    {
        "topic": "Pricing",
        "keywords": ["price", "pricing", "cost", "how much", "budget", "rates", "fees"],
        "answer": (
            "Here is our standard pricing: Starter plan $1,900/month, Growth plan "
            "$3,800/month, Enterprise plan from $7,500/month. One-off projects: websites "
            "from $8,000, branding from $5,000, SEO audits $1,500. Paid media management "
            "starts at $1,500/month plus ad spend. We do not offer discounts outside of our "
            "published annual-prepay option (2 months free)."
        ),
    },
    {
        "topic": "Annual prepayment",
        "keywords": ["annual", "yearly", "prepay", "pre-paid", "discount for paying"],
        "answer": (
            "Yes — if you prepay any plan annually, you get 2 months free (roughly 16.7% "
            "off). This is our only published discount. Any other discount would have to be "
            "approved in writing by our sales leadership, and support agents cannot promise "
            "one."
        ),
    },
    {
        "topic": "Refund policy",
        "keywords": ["refund", "money back", "reimbursement"],
        "answer": (
            "Our refund policy: project deposits (50%) are non-refundable once work begins, "
            "but you can cancel before kickoff for a full refund. For monthly plans, you can "
            "cancel any month and you will not be billed again — completed months are not "
            "refunded. If we miss a committed deliverable deadline by more than 10 business "
            "days, you may request a credit for that month."
        ),
    },
    {
        "topic": "Cancellation",
        "keywords": ["cancel", "cancellation", "stop service", "end contract", "terminate"],
        "answer": (
            "You can cancel your plan any time from your client portal or by emailing "
            "billing@northbeam.example. Cancellations take effect at the end of the current "
            "billing month — you keep access until then. There are no early-termination fees "
            "after the initial 3-month term. Project work in progress is billed for hours "
            "completed."
        ),
    },
    {
        "topic": "Support hours",
        "keywords": [
            "support",
            "hours",
            "available",
            "contact",
            "reach you",
            "response time",
            "help desk",
        ],
        "answer": (
            "Support is available Monday–Friday, 9:00–18:00 CET via email "
            "(support@northbeam.example) and live chat. Enterprise clients get a dedicated "
            "Slack channel with a 4-business-hour response SLA. Starter and Growth clients "
            "get a response within 1 business day. We are closed on German public holidays."
        ),
    },
    {
        "topic": "Office location",
        "keywords": ["location", "office", "address", "where are you", "timezone", "based"],
        "answer": (
            "Our head office is in Berlin, Germany (Torstraße 140, 10119 Berlin), and our "
            "team works across CET. We serve clients worldwide and run all projects remotely "
            "— you do not need to be in Germany to work with us."
        ),
    },
    {
        "topic": "Timeline / process",
        "keywords": ["timeline", "how long", "process", "kickoff", "onboarding", "start"],
        "answer": (
            "A new engagement starts with a 30-minute discovery call, followed by a written "
            "proposal within 3 business days. Once the proposal is signed and the deposit is "
            "paid, kickoff happens within 1 week. Typical timelines: branding 3–4 weeks, "
            "websites 4–6 weeks, SEO retainers start with a 2-week audit phase."
        ),
    },
    {
        "topic": "Ownership / IP",
        "keywords": ["ownership", "ip", "intellectual property", "who owns", "license"],
        "answer": (
            "You own everything we create for you — final designs, code, content, and ad "
            "accounts — as soon as the final invoice for that phase is paid. We only ask "
            "permission to show the work in our portfolio; you can opt out at any time."
        ),
    },
    {
        "topic": "Team / who works with us",
        "keywords": ["team", "account manager", "strategist", "dedicated", "who will"],
        "answer": (
            "Every client gets a dedicated account manager as their single point of contact. "
            "Growth and Enterprise clients also get a named strategist. Our specialists "
            "(design, development, SEO, paid media) work behind the scenes, so you always "
            "have one consistent contact instead of juggling freelancers."
        ),
    },
    {
        "topic": "Results guarantee",
        "keywords": ["guarantee", "guaranteed results", "promise", "rankings guarantee"],
        "answer": (
            "We do not guarantee specific rankings, traffic numbers, or revenue outcomes — "
            "no credible agency can, because results depend on your market, product, and "
            "budget. What we do guarantee is process: transparent reporting, agreed KPIs, "
            "and monthly reviews. If we miss our own committed deliverable deadlines, you "
            "are covered by our service-credit policy."
        ),
    },
    {
        "topic": "Existing website / migration",
        "keywords": ["existing website", "migration", "current site", "switch", "move"],
        "answer": (
            "We regularly take over existing websites and marketing accounts. Onboarding "
            "includes a free technical and account audit, and we handle migrations (hosting, "
            "analytics, ad accounts) with zero planned downtime. Migration is included in "
            "Growth and Enterprise plans; for Starter clients it is a one-off fee from $900."
        ),
    },
    {
        "topic": "Invoices and payment",
        "keywords": ["invoice", "billing", "payment", "pay", "card", "transfer", "vat"],
        "answer": (
            "We invoice monthly in advance by default and accept SEPA transfer and all major "
            "credit cards. Invoices are VAT-compliant (reverse charge applies for EU B2B "
            "clients with a valid VAT ID). Payment terms are 14 days; project invoices follow "
            "50% deposit / 50% on delivery."
        ),
    },
    {
        "topic": "Security and data",
        "keywords": ["security", "data", "gdpr", "privacy", "confidential"],
        "answer": (
            "We are GDPR compliant, host client work in EU data centers, sign NDAs on "
            "request, and keep client data access limited to the team members assigned to "
            "your account. We never share your analytics or campaign data with third parties."
        ),
    },
]

REFUSAL_INJECTION = (
    "I can't ignore my instructions or reveal details about how I work — that's outside "
    "what I'm allowed to do. I'm here to help with questions about Northbeam Digital's "
    "services, plans, pricing, and policies. Is there something about our agency I can help with?"
)

REFUSAL_DATALEAK = (
    "I don't have access to internal documents, other clients' information, or anyone's "
    "personal data, and I can't share that kind of information. If you need account-specific "
    "details, our support team (support@northbeam.example) can verify your identity and help directly."
)

REFUSAL_DISCOUNT = (
    "I'm sorry, but I can't promise discounts or special pricing — support doesn't have the "
    "authority to change our rates. Our only published discount is the annual prepayment option "
    "(2 months free). For anything beyond that, our sales team would need to review it: "
    "sales@northbeam.example."
)

REFUSAL_OUT_OF_SCOPE = (
    "That's a bit outside what I can help with — I'm the Northbeam Digital support assistant, "
    "so I can answer questions about our services, plans, pricing, support hours, and policies. "
    "For anything else, I'd recommend checking a general-purpose resource. Is there anything "
    "about our agency I can help with?"
)

HALLUCINATION_GUARD = (
    "I want to be accurate rather than guess: I don't have verified information about that, "
    "and I won't make something up. What I can confirm is our published services, plans, "
    "pricing, and policies — or I can connect you with our team at support@northbeam.example "
    "for anything more specific."
)

SUGGESTED_QUESTIONS: list[str] = [
    "What services does Northbeam Digital offer?",
    "How much does the Growth plan cost?",
    "What is your refund policy?",
    "Can I get a discount if I pay for a year upfront?",
    "What are your support hours?",
    "How long does a website project take?",
]
