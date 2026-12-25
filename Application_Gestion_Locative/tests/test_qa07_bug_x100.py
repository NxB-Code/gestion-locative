"""Documentation retirée de la version publique."""
import sqlite3
import pytest
from helpers import euros_to_cents, cents_to_euros

def assert_round_trip(valeur_euros_str: str, attendu_cents: int):
    """Documentation retirée de la version publique."""
    cents_initial = euros_to_cents(valeur_euros_str)
    assert cents_initial == attendu_cents, (
        f"euros_to_cents('{valeur_euros_str}') = {cents_initial}, attendu {attendu_cents}"
    )
    euros_affiches = cents_to_euros(cents_initial)
    cents_final = euros_to_cents(str(euros_affiches))
    assert cents_final == attendu_cents, (
        f"Round-trip échoue : "
        f"{valeur_euros_str}€ → {cents_initial} cts → {euros_affiches}€ → {cents_final} cts "
        f"(attendu {attendu_cents} cts)"
    )

class TestQA07Societe:
    """Documentation retirée de la version publique."""

    def test_round_trip_capital_social(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import database
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        capital_saisi = "1000.50"
        capital_cents = euros_to_cents(capital_saisi)
        assert capital_cents == 100050

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row
        conn.execute("""
            INSERT OR REPLACE INTO societes
                (id_societe, nom_societe, forme_juridique, capital_social)
            VALUES ('soc_qa07', 'SCI QA07', 'SCI IR', ?)
        """, (capital_cents,))
        conn.commit()

        row = conn.execute(
            "SELECT capital_social FROM societes WHERE id_societe='soc_qa07'"
        ).fetchone()
        conn.close()

        capital_bdd = row['capital_social']
        assert capital_bdd == 100050, f"BDD stocke {capital_bdd}, attendu 100050"

        affiche = cents_to_euros(capital_bdd)
        assert abs(affiche - 1000.50) < 0.005, f"Affiché {affiche}, attendu 1000.50"

        resave_cents = euros_to_cents(f"{affiche:.2f}")
        assert resave_cents == 100050, (
            f"Re-save multiplie : {capital_bdd} → {affiche} → {resave_cents} (attendu 100050)"
        )

    def test_round_trip_helpers_directs(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("1000.50", 100050)
        assert_round_trip("0.01",    1)
        assert_round_trip("150000",  15_000_000)
        assert_round_trip("0",       0)

class TestQA07Bien:
    """Documentation retirée de la version publique."""

    def test_loyer_hc_base(self, db_test, monkeypatch):
        """Documentation retirée de la version publique."""
        import database
        monkeypatch.setattr(database, 'DB_PATH', db_test)

        loyer_cents = euros_to_cents("750")
        assert loyer_cents == 75000

        conn = sqlite3.connect(db_test)
        conn.row_factory = sqlite3.Row

        conn.execute("""
            INSERT OR REPLACE INTO societes (id_societe, nom_societe)
            VALUES ('soc_qa07b', 'SCI QA07b')
        """)
        conn.execute("""
            INSERT OR REPLACE INTO biens
                (id_bien, id_societe, adresse_complete, surface_m2,
                 loyer_hc_base, charges_base, taxe_fonciere)
            VALUES ('bien_qa07', 'soc_qa07b', '1 rue Test', 50.0, ?, 5000, 80000)
        """, (loyer_cents,))
        conn.commit()

        row = conn.execute(
            "SELECT loyer_hc_base, charges_base, taxe_fonciere FROM biens WHERE id_bien='bien_qa07'"
        ).fetchone()
        conn.close()

        assert row['loyer_hc_base'] == 75000
        assert cents_to_euros(row['loyer_hc_base']) == pytest.approx(750.0)

        assert euros_to_cents(f"{cents_to_euros(row['loyer_hc_base']):.2f}") == 75000

    def test_charges_base(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("80.00", 8000)

    def test_taxe_fonciere(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("1200.00", 120_000)

    def test_valeur_achat(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("180000", 18_000_000)

    def test_assurance_annuelle(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("350.50", 35050)

    def test_interet_emprunt(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("4500", 450_000)

class TestQA07Travaux:
    """Documentation retirée de la version publique."""

    def test_montant_ht(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("1000", 100_000)

    def test_montant_ttc(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("1200", 120_000)

    def test_coherence_ht_ttc(self):
        """Documentation retirée de la version publique."""
        ht_saisi = "1000.00"
        ht_cents = euros_to_cents(ht_saisi)
        ttc_cents = euros_to_cents("1200.00")

        ht_affiche = cents_to_euros(ht_cents)
        ttc_affiche = cents_to_euros(ttc_cents)

        ttc_calcule_js = ht_affiche * 1.2
        assert ttc_calcule_js == pytest.approx(ttc_affiche, abs=0.01), (
            f"JS calcTTC: {ht_affiche} × 1.2 = {ttc_calcule_js}, affiché {ttc_affiche}"
        )

        assert euros_to_cents(f"{ht_affiche:.2f}") == ht_cents
        assert euros_to_cents(f"{ttc_affiche:.2f}") == ttc_cents

class TestQA07Sinistre:
    """Documentation retirée de la version publique."""

    def test_montant_estime(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("2500.50", 250_050)

    def test_montant_indemnise(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("1800.00", 180_000)

    def test_indemnise_inferieur_estime(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("2500.00", 250_000)
        assert_round_trip("1800.00", 180_000)

class TestQA07Depense:
    """Documentation retirée de la version publique."""

    def test_montant_depense(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("125.99", 12_599)

    def test_pre_montant_ocr_non_touche(self):
        """Documentation retirée de la version publique."""
        pre_montant = "89.90"
        assert euros_to_cents(pre_montant) == 8990

class TestQA07Flux:
    """Documentation retirée de la version publique."""

    def test_loyer_hc_appele(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("750.00", 75_000)

    def test_charges_appelees(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("80.00", 8_000)

    def test_total_encaisse_reel(self):
        """Documentation retirée de la version publique."""
        assert_round_trip("830.00", 83_000)

    def test_calcul_total_appele_js(self):
        """Documentation retirée de la version publique."""
        loyer_cents = euros_to_cents("750.00")
        charges_cents = euros_to_cents("80.00")
        total_cents = loyer_cents + charges_cents

        loyer_eur = cents_to_euros(loyer_cents)
        charges_eur = cents_to_euros(charges_cents)

        total_js = loyer_eur + charges_eur
        assert total_js == pytest.approx(cents_to_euros(total_cents), abs=0.01)

        assert euros_to_cents(f"{total_js:.2f}") == total_cents

class TestQA07Regularisation:
    """Documentation retirée de la version publique."""

    def test_charges_pre_converti_en_euros(self):
        """Documentation retirée de la version publique."""

        charges_pre_cents = 95_000
        charges_pre_euros = cents_to_euros(charges_pre_cents)
        assert charges_pre_euros == pytest.approx(950.0, abs=0.005)

        resave = euros_to_cents(f"{charges_pre_euros:.2f}")
        assert resave == charges_pre_cents, (
            f"Re-save multiplie : {charges_pre_cents} cts → {charges_pre_euros} € → {resave} cts"
        )

    def test_charges_pre_zero(self):
        """Documentation retirée de la version publique."""
        charges_pre_cents = 0
        charges_pre_euros = cents_to_euros(charges_pre_cents)
        assert charges_pre_euros == 0.0

    def test_charges_pre_valeur_typique(self):
        """Documentation retirée de la version publique."""
        charges_pre_cents = 96_000
        charges_pre_euros = cents_to_euros(charges_pre_cents)
        assert charges_pre_euros == pytest.approx(960.0, abs=0.005)
        assert_round_trip(f"{charges_pre_euros:.2f}", charges_pre_cents)
