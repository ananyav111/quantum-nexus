-- Run as a PostgreSQL superuser:  psql -U postgres -f scripts/create_db.sql
CREATE USER nexus WITH PASSWORD 'nexus_dev_pw' CREATEDB;
CREATE DATABASE quantum_nexus OWNER nexus;
CREATE DATABASE quantum_nexus_test OWNER nexus;
