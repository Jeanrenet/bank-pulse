"""Automatic seeding of default categories and French banking categorization rules."""

from sqlalchemy.orm import Session

from app.models import Category, CategorizationRule

DEFAULT_CATEGORIES: list[dict] = [
    {
        "name": "Alimentation & Courses",
        "color": "#10B981",
        "icon": "ShoppingCart",
        "is_income": False,
    },
    {
        "name": "Logement & Énergie",
        "color": "#6366F1",
        "icon": "Home",
        "is_income": False,
    },
    {
        "name": "Transports & Auto",
        "color": "#F59E0B",
        "icon": "Car",
        "is_income": False,
    },
    {
        "name": "Restaurants & Loisirs",
        "color": "#EC4899",
        "icon": "Utensils",
        "is_income": False,
    },
    {
        "name": "Santé",
        "color": "#EF4444",
        "icon": "HeartPulse",
        "is_income": False,
    },
    {
        "name": "Shopping & Maison",
        "color": "#8B5CF6",
        "icon": "ShoppingBag",
        "is_income": False,
    },
    {
        "name": "Abonnements & Télécom",
        "color": "#0EA5E9",
        "icon": "Wifi",
        "is_income": False,
    },
    {
        "name": "Impôts & Frais bancaires",
        "color": "#64748B",
        "icon": "Landmark",
        "is_income": False,
    },
    {
        "name": "Revenus & Virements",
        "color": "#059669",
        "icon": "ArrowDownLeft",
        "is_income": True,
    },
    {
        "name": "Non catégorisé",
        "color": "#94A3B8",
        "icon": "Tag",
        "is_income": False,
    },
]

# (category_name, keyword_or_regex, priority)
DEFAULT_RULES: list[tuple[str, str, int]] = [
    # Alimentation & Courses
    ("Alimentation & Courses", r"carrefour|leclerc|e\.leclerc|auchan|intermarche|intermarché", 20),
    ("Alimentation & Courses", r"lidl|aldi|monoprix|franprix|picard|biocoop|naturalia|super u|hyper u|systeme u|casino|grand frais", 20),
    ("Alimentation & Courses", r"boulangerie|patisserie|boucherie|primeur|fromagerie|marche", 15),
    # Logement & Énergie
    ("Logement & Énergie", r"\bloyer\b|foncia|nexity|orpi|century 21|syndic|charges copropriete", 25),
    ("Logement & Énergie", r"\bedf\b|engie|totalenergies|veolia|suez|eau de paris|gaz|electricite|assurance habitation", 20),
    # Transports & Auto
    ("Transports & Auto", r"\bsncf\b|oui\.sncf|trainline|\bratp\b|navigo|ile-de-france mobilites|tcl|rtm|tisseo", 20),
    ("Transports & Auto", r"\buber\b(?!\s*eats)|bolt|blablacar|vinci autoroutes|aprr|sanef|peage|parking|indigo|effia", 20),
    ("Transports & Auto", r"station service|total access|esso|bp |shell|avia|norauto|feu vert|assurance auto", 18),
    # Restaurants & Loisirs
    ("Restaurants & Loisirs", r"uber\s*eats|deliveroo|just\s*eat|restaurant|brasserie|bistrot|pizzeria|sushi|mcdo|mcdonald|burger king|kfc|starbucks|cafe\b", 20),
    ("Restaurants & Loisirs", r"ugc|pathe|gaumont|mk2|cinema|fnac spectacles|ticketmaster|bowling|musee|theatre|basic-fit|fitness park|keepcool", 18),
    # Santé
    ("Santé", r"pharmacie|parapharmacie|doctolib|medecin|dentiste|ophtalmo|kine|laboratoire|biogroup|cerballiance|hopital|clinique", 22),
    ("Santé", r"\bcpam\b|ameli|mutuelle|alan|harmonie mutuelle|mgen|opticien|afflelou|krys", 20),
    # Shopping & Maison
    ("Shopping & Maison", r"amazon|amzn|cdiscount|fnac|darty|boulanger\b|apple\.com|apple store", 18),
    ("Shopping & Maison", r"ikea|leroy merlin|castorama|bricorama|maisons du monde|zara|h&m|uniqlo|decathlon|sephora|action\b|galeries lafayette", 18),
    # Abonnements & Télécom
    ("Abonnements & Télécom", r"\borange\b|sosh|\bfree\b|free mobile|\bsfr\b|red by sfr|bouygues|b&you", 22),
    ("Abonnements & Télécom", r"netflix|spotify|disney\+|canal\+|amazon prime|prime video|apple\.com/bill|icloud|google one|youtube|chatgpt|openai|claude", 22),
    # Impôts & Frais bancaires
    ("Impôts & Frais bancaires", r"dgfip|impots|impôt|tresor public|taxe fonciere|taxe d'habitation|urssaf", 25),
    ("Impôts & Frais bancaires", r"cotisation|frais bancaires|frais de tenue|commission d'intervention|agios|caisse d'epargne.*cotisation", 22),
    # Revenus & Virements
    ("Revenus & Virements", r"salaire|paie\b|remuneration|prime\b|caf\b|france travail|pole emploi|remboursement", 25),
    ("Revenus & Virements", r"vir(?:ement)?\s+(?:sepa\s+)?recu|virement entrant", 15),
]


def seed_database(db: Session) -> None:
    """Idempotently seed default categories and categorization rules."""
    existing_categories = {c.name: c for c in db.query(Category).all()}

    for cat_data in DEFAULT_CATEGORIES:
        if cat_data["name"] not in existing_categories:
            cat = Category(**cat_data)
            db.add(cat)
            db.flush()
            existing_categories[cat.name] = cat

    # Only seed default rules when the rules table is empty so user deletions/edits are respected
    if db.query(CategorizationRule).count() == 0:
        for cat_name, pattern, priority in DEFAULT_RULES:
            cat = existing_categories.get(cat_name)
            if cat:
                db.add(
                    CategorizationRule(
                        keyword_or_regex=pattern,
                        category_id=cat.id,
                        priority=priority,
                    )
                )

    db.commit()
