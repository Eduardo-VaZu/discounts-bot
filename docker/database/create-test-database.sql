-- Runs once, when the database volume is empty: creates <DB_NAME>_test beside the app database,
-- so the integration tests never touch the data you work with. The init scripts run connected to
-- DB_NAME, so current_database() is its name. SQL, not a shell script: no execute bit to get wrong.
SELECT format('CREATE DATABASE %I', current_database() || '_test') \gexec
