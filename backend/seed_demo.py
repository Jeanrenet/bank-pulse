"""Optional local helper script to populate realistic French Caisse d'Epargne demo data for UI preview."""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone

from app.database import SessionLocal, init_db
from app.models import Account, BankSession, SyncLog, Transaction, utcnow
from app.seed import seed_database
from app.services.categorizer import match_category_id


def run_demo_seed() -> None:
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)

        if db.query(BankSession).count() > 0:
            print("La base contient déjà une session. Aucune donnée de démonstration ajoutée.")
            return

        now = datetime.now(timezone.utc)
        session = BankSession(
            session_id="demo-session-ce-001",
            bank_name="Caisse d'Epargne",
            valid_until=now + timedelta(days=8),  # Intentionally < 10 days to showcase renewal alert
            created_at=now - timedelta(days=81),
        )
        db.add(session)
        db.flush()

        acc_courant = Account(
            uid="demo-acc-courant",
            session_id=session.session_id,
            name="Compte Courant",
            iban_masked="FR76 •••• •••• •••• 4821",
            currency="EUR",
            balance=3482.65,
            updated_at=now - timedelta(minutes=18),
        )
        acc_livret = Account(
            uid="demo-acc-livret-a",
            session_id=session.session_id,
            name="Livret A",
            iban_masked="FR76 •••• •••• •••• 9104",
            currency="EUR",
            balance=14250.00,
            updated_at=now - timedelta(minutes=18),
        )
        db.add_all([acc_courant, acc_livret])
        db.flush()

        rng = random.Random(42)
        today = date.today()
        ref_counter = 1

        recurring_expenses = [
            ("FONCIA GESTION", "PRLV SEPA LOYER APPARTEMENT", -980.00, 3),
            ("EDF PARTICULIERS", "PRLV SEPA EDF ELECTRICITE", -78.40, 6),
            ("FREE MOBILE", "PRLV SEPA FREE MOBILE FORFAIT 5G", -19.99, 8),
            ("ORANGE FIBRE", "PRLV SEPA ORANGE INTERNET FIBRE", -36.99, 10),
            ("NAVIGO IMAGINE R", "PRLV SEPA ILE-DE-FRANCE MOBILITES NAVIGO", -86.40, 5),
            ("SPOTIFY AB", "CARTE SPOTIFY PREMIUM", -11.99, 12),
            ("NETFLIX.COM", "CARTE NETFLIX STANDARD", -13.49, 14),
            ("CAISSE D'EPARGNE", "COTISATION BOUQUET LIBERTE", -8.50, 28),
        ]

        variable_expenses = [
            ("CARREFOUR MARKET", "CARTE CARREFOUR MARKET LYON", -45, -115),
            ("GRAND FRAIS", "CARTE GRAND FRAIS PRIMEUR", -28, -68),
            ("BOULANGERIE PAUL", "CARTE BOULANGERIE ARTISANALE", -6, -16),
            ("SNCF VOYAGEURS", "CARTE SNCF CONNECT BILLET TGV", -35, -95),
            ("TOTAL ACCESS", "CARTE STATION SERVICE TOTAL ACCESS", -48, -72),
            ("DELIVEROO", "CARTE DELIVEROO COMMANDE", -22, -44),
            ("BRASSERIE DU PARC", "CARTE BRASSERIE DU PARC", -32, -65),
            ("UGC CINE CITE", "CARTE UGC CINEMA", -14, -28),
            ("PHARMACIE CENTRALE", "CARTE PHARMACIE CENTRALE", -12, -38),
            ("AMAZON EU SARL", "CARTE AMAZON.FR MARKETPLACE", -19, -89),
            ("DECATHLON", "CARTE DECATHLON SPORT", -25, -75),
            ("LEROY MERLIN", "CARTE LEROY MERLIN BRICOLAGE", -22, -64),
        ]

        for month_offset in range(6):
            year = today.year
            month = today.month - month_offset
            while month <= 0:
                month += 12
                year -= 1

            # Monthly salary
            salary_day = min(27 if month_offset > 0 else max(1, min(today.day, 27)), 28)
            sal_date = f"{year:04d}-{month:02d}-{salary_day:02d}"
            sal_amount = round(3150.00 + rng.uniform(-40, 120), 2)
            db.add(
                Transaction(
                    account_uid=acc_courant.uid,
                    entry_reference=f"DEMO-REF-{ref_counter:05d}",
                    booking_date=sal_date,
                    amount=sal_amount,
                    currency="EUR",
                    creditor_name="TECH SOLUTIONS SAS",
                    remittance_information=f"VIR SEPA RECU SALAIRE {month:02d}/{year}",
                    category_id=match_category_id(db, "TECH SOLUTIONS SAS", "VIR SEPA RECU SALAIRE"),
                    is_manual_category=False,
                )
            )
            ref_counter += 1

            # Livret A interest/transfer
            if month_offset % 2 == 0:
                t_day = min(15, today.day if month_offset == 0 else 15)
                db.add(
                    Transaction(
                        account_uid=acc_livret.uid,
                        entry_reference=f"DEMO-REF-{ref_counter:05d}",
                        booking_date=f"{year:04d}-{month:02d}-{t_day:02d}",
                        amount=250.00,
                        currency="EUR",
                        creditor_name="VIREMENT INTERNE",
                        remittance_information="VIR SEPA EPARGNE MENSUELLE",
                        category_id=match_category_id(db, "VIREMENT INTERNE", "VIR SEPA RECU EPARGNE"),
                        is_manual_category=False,
                    )
                )
                ref_counter += 1

            # Recurring expenses
            for creditor, rem, amt, day_num in recurring_expenses:
                if month_offset == 0 and day_num > today.day:
                    continue
                db.add(
                    Transaction(
                        account_uid=acc_courant.uid,
                        entry_reference=f"DEMO-REF-{ref_counter:05d}",
                        booking_date=f"{year:04d}-{month:02d}-{day_num:02d}",
                        amount=amt,
                        currency="EUR",
                        creditor_name=creditor,
                        remittance_information=rem,
                        category_id=match_category_id(db, creditor, rem),
                        is_manual_category=False,
                    )
                )
                ref_counter += 1

            # Variable expenses (8 to 11 per month)
            max_day = today.day if month_offset == 0 else 28
            count_var = rng.randint(8, 11) if max_day >= 10 else max(3, max_day)
            for _ in range(count_var):
                creditor, rem, low, high = rng.choice(variable_expenses)
                day_num = rng.randint(1, max(1, max_day))
                amt = round(rng.uniform(high, low), 2)
                db.add(
                    Transaction(
                        account_uid=acc_courant.uid,
                        entry_reference=f"DEMO-REF-{ref_counter:05d}",
                        booking_date=f"{year:04d}-{month:02d}-{day_num:02d}",
                        amount=amt,
                        currency="EUR",
                        creditor_name=creditor,
                        remittance_information=f"{rem} {day_num:02d}/{month:02d}",
                        category_id=match_category_id(db, creditor, rem),
                        is_manual_category=False,
                    )
                )
                ref_counter += 1

        db.add(
            SyncLog(
                started_at=now - timedelta(minutes=19),
                finished_at=now - timedelta(minutes=18),
                status="success",
                trigger="manual",
                accounts_synced=2,
                transactions_added=ref_counter - 1,
            )
        )
        db.commit()
        print(f"Données de démonstration insérées ({ref_counter - 1} opérations sur 6 mois).")
    finally:
        db.close()


if __name__ == "__main__":
    run_demo_seed()
