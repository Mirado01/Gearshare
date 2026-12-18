# GearShare

Plateforme de prêt de matériel entre étudiants : publier un objet, le rechercher, le réserver sur un créneau, suivre ses prêts et laisser un avis.

Projet pédagogique. Architecture à trois services (frontend Python, backend FastAPI, PostgreSQL 17), orchestrés par Docker Compose.

> **État (2026-12-18) :** MVP complet sur la branche `feature/laisser-un-avis`, en attente de la validation et de la fusion par l'équipe : les six fonctionnalités officielles (FEATURE-001 à FEATURE-006) sont implémentées et testées. Démarrage : `cp .env.example .env`, puis `docker compose up --build -d` (détails dans [`doc/runbook.md`](doc/runbook.md)). Vérification finale : [`doc/agent/verification-FEATURE-006-et-MVP.md`](doc/agent/verification-FEATURE-006-et-MVP.md).

La documentation complète, avec son chemin de lecture, est dans [`doc/README.md`](doc/README.md).
