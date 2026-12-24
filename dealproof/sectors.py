"""The sector map: sectors, subsectors and the words that signal each one.
Edit this file to match how your fund thinks. Everything else reads from it."""
import re

MAP = {
    "Fintech": {
        "Lending": "lending, loan, nbfc, credit line, bnpl, embedded credit, supply chain finance, invoice discounting, financing platform, financing solution",
        "Payments": "payments, upi, payment gateway, cross-border payment, merchant payments, pos",
        "Wealth and broking": "wealth, broking, mutual fund, investment app, robo-advisor, bonds platform",
        "Insurance": "insurtech, insurance, claims platform",
        "Banking and compliance tools": "banking infrastructure, kyc, aml, regtech, core banking, fraud detection, account aggregator",
    },
    "Business software": {
        "Finance and accounting": "accounting, invoicing, billing, erp, expense management, payroll, tax software",
        "Sales and support": "crm, sales automation, customer support, contact centre, marketing automation",
        "HR and hiring": "hrtech, hr software, recruitment, hiring platform, applicant tracking",
        "Developer tools": "developer tools, devops, api platform, observability, testing platform, cloud cost",
        "Security": "cybersecurity, security platform, identity management, threat detection",
    },
    "AI": {
        "AI agents and apps": "ai agent, ai agents, agentic, voice ai, generative ai, genai, copilot",
        "AI infrastructure": "gpu cloud, llm, foundation model, mlops, vector database, inference",
        "Vision and robotics": "computer vision, robotics, drone, autonomous, warehouse automation",
    },
    "Health": {
        "Care delivery": "telemedicine, clinic, hospital chain, home healthcare, mental health, fertility",
        "Diagnostics and devices": "diagnostics, medical device, medtech, medical imaging, wearables",
        "Biotech and pharma": "biotech, drug discovery, pharma, biologics, genomics",
        "Health software": "healthtech, healthcare, hospital software, ehr, clinical software, health records",
    },
    "Climate and mobility": {
        "Electric vehicles": "electric vehicle, ev, ev charging, battery swapping, e-scooter, e-bus",
        "Energy": "solar, energy storage, battery, green hydrogen, renewable, smart grid",
        "Carbon and waste": "carbon, recycling, waste management, circular economy, sustainability",
    },
    "Consumer": {
        "Brands": "d2c, consumer brand, beauty brand, fashion brand, snack brand, personal care, pet care, fmcg",
        "Quick commerce and marketplaces": "quick commerce, marketplace, e-commerce, ecommerce, grocery delivery, social commerce",
        "Media and gaming": "gaming, creator economy, ott, short video, content platform",
        "Travel and food": "travel, hospitality, restaurant, cloud kitchen, foodtech",
    },
    "Industry and supply chain": {
        "Logistics": "logistics, supply chain, freight, trucking, fleet, last-mile, warehousing",
        "Manufacturing": "manufacturing, contract manufacturing, industrial, precision engineering, b2b materials",
        "Agriculture": "agritech, agriculture, farm, dairy, farmers, crop",
        "Construction and property": "proptech, real estate, construction, interior, building materials",
    },
    "Deeptech": {
        "Space": "space tech, spacetech, satellite, launch vehicle, rocket, earth observation",
        "Semiconductors": "semiconductor, chip design, fabless, chip",
        "Defence": "defence, defense, surveillance, counter-drone",
        "Materials and quantum": "quantum, advanced materials, nanotech, photonics",
    },
    "Education and law": {
        "Education": "edtech, education, upskilling, test prep, tutoring, learning platform",
        "Law": "legaltech, legal tech, legal ai, law firm software, legal research, case management for lawyers, contract review, contract management, e-discovery, ediscovery, litigation, compliance software",
    },
}
WORDS = [(sector, sub, [w.strip() for w in words.split(",")]) for sector, subs in MAP.items() for sub, words in subs.items()]
_PATTERNS = [(s, b, [(w, re.compile(rf"(?<![\w-]){re.escape(w)}s?(?![\w-])", re.I)) for w in ws]) for s, b, ws in WORDS]


def classify(text, title=""):
    """Best (sector, subsector) for a piece of text, or ("", "")."""
    text, title = (f"{t or ''} {(t or '').replace('-', ' ')}" for t in (text, title))  # "solar-financing" also counts as two words
    best, points = ("", ""), 0
    for sector, sub, patterns in _PATTERNS:
        score = sum((3 if p.search(title) else 0) + (1 if p.search(text) else 0) + (len(w) > 9) * 0.1 * bool(p.search(text)) for w, p in patterns)
        name = re.compile(rf"(?<!\w){re.escape(sub)}(?!\w)", re.I)
        score += 3 * bool(name.search(title)) + bool(name.search(text))
        if score > points:
            best, points = (sector, sub), score
    return best


def find(text):
    """Sectors and subsectors a request mentions by name or by keyword."""
    sectors, subs = [], []
    for sector, sub, patterns in _PATTERNS:
        if re.search(rf"(?<!\w){re.escape(sub)}(?!\w)", text, re.I) or any(p.search(text) for _, p in patterns):
            subs.append((sector, sub))
    for sector in MAP:
        head = sector.split(" and ")[0]
        if re.search(rf"(?<!\w)(?:{re.escape(sector)}|{re.escape(head)})(?!\w)", text, re.I):
            sectors.append(sector)
    if re.search(r"\bsaas\b", text, re.I) and "Business software" not in sectors:
        sectors.append("Business software")
    return sectors, subs


def exists(sector, sub=""):
    return sector in MAP and (not sub or sub in MAP[sector])
