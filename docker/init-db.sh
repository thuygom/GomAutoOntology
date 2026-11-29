#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv source_password SOURCE_DB_PASSWORD
CREATE EXTENSION IF NOT EXISTS vector;
CREATE ROLE gom_reader LOGIN PASSWORD :'source_password';
CREATE DATABASE gom_demo;
REVOKE CONNECT ON DATABASE auto_ontology FROM PUBLIC;
ALTER ROLE gom_reader SET default_transaction_read_only = on;
ALTER ROLE gom_reader SET statement_timeout = '10s';
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname gom_demo -f /fixtures/schema.sql
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname gom_demo -f /fixtures/data.sql
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname gom_demo <<'SQL'
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE gom_demo TO gom_reader;
GRANT USAGE ON SCHEMA public TO gom_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO gom_reader;
SQL
