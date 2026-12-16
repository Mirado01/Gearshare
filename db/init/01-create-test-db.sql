-- Crée la base de test isolée (AC-10, ADR-004 D6) : <POSTGRES_DB>_test, par exemple gearshare_test.
--
-- L'image postgres exécute les fichiers de /docker-entrypoint-initdb.d UNE SEULE FOIS,
-- au premier démarrage d'un volume neuf (voir doc/runbook.md).
-- Un fichier .sql est toujours passé à psql (avec ON_ERROR_STOP), quelles que soient ses
-- permissions : contrairement à un .sh, son comportement ne dépend pas du bit exécutable
-- sur la machine hôte (vérifié le 2026-12-16, journal).

-- \getenv (psql >= 15) lit une variable d'environnement du conteneur.
\getenv base_app POSTGRES_DB
\set base_test :base_app '_test'
CREATE DATABASE :"base_test";
