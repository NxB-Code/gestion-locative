-- Migration : P2_01 — Fiabilisation de la chaîne Flux → Paiement → Quittance
-- Date : 2026-04-07
-- Description : Ajout du champ report_mois_precedent pour tracer les trop-perçus/impayés reportés

ALTER TABLE flux_financiers ADD COLUMN report_mois_precedent INTEGER DEFAULT 0;
