-- Removes what time_changes.py leaves behind (its new reviews), so that the search tests see the original 1,496,493 rows.   psql -v n=1496493
\set ON_ERROR_STOP 1
DELETE FROM acl_uid WHERE doc_id IN (SELECT uid FROM reviews WHERE id >= :n); DELETE FROM acl_code WHERE doc_id >= :n; DELETE FROM acl_bit WHERE doc_id >= :n; TRUNCATE acl_runs_side;
CREATE TEMP TABLE touched AS SELECT DISTINCT movie FROM child_bit WHERE id >= :n; DELETE FROM child_bit WHERE id >= :n; DELETE FROM reviews WHERE id >= :n;
UPDATE movie_runs m SET n = x.n, ids = x.ids, codes = x.codes FROM (SELECT movie, count(*)::int AS n, string_agg(int4send(id), ''::bytea ORDER BY id) AS ids, string_agg(substring(bit_send(code) FROM 5), ''::bytea ORDER BY id) AS codes FROM child_bit JOIN touched USING (movie) GROUP BY movie) x WHERE x.movie = m.movie;
SELECT (SELECT count(*) FROM reviews) AS reviews, (SELECT sum(n) FROM movie_runs) AS packed, (SELECT count(*) FROM child_bit) AS child_codes, (SELECT count(*) FROM acl_bit) AS bits, (SELECT count(*) FROM acl_uid) AS ids, (SELECT count(*) FROM lists) AS lists;
