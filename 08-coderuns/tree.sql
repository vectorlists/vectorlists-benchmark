-- Patterns 24 ("call numbers") and 28 ("signed stamps") of 05-cellmap/record/patterns.md, on top of the packed runs.
-- A folder tree is stored once, as runs of its leaves, keyed by the full path.  Any level of the tree is then a range of keys, and a set of
-- nested allow and deny rules resolves to a list of leaves.  No runs are kept for the inner levels.
-- Tree used: arXiv's own three levels, group / archive / category (the groups are arXiv's published taxonomy; retired archives are filed
-- under the group their successor is in).  psql variable: t (table prefix, e.g. arxiv).  Needs T_runs with col = 'cat'.
\set runs :t _runs
\set runs_n :t _runs_n
\set tree :t _tree
CREATE TABLE IF NOT EXISTS :tree (cat text PRIMARY KEY, archive text NOT NULL, grp text NOT NULL, path text NOT NULL);
TRUNCATE :tree;
INSERT INTO :tree SELECT cat, archive, g, g || '/' || archive || '/' || cat FROM (SELECT DISTINCT cat, archive,
  CASE WHEN archive IN ('math', 'alg-geom', 'dg-ga', 'funct-an', 'q-alg') THEN 'math' WHEN archive IN ('cs', 'cmp-lg') THEN 'cs'
       WHEN archive IN ('q-bio', 'q-fin', 'stat', 'eess', 'econ') THEN archive ELSE 'physics' END AS g FROM :t) s;
DELETE FROM :runs WHERE col = 'path'; DELETE FROM :runs_n WHERE col = 'path';
INSERT INTO :runs SELECT 'path', x.path, r.chunk, r.n, r.ids, r.codes, r.tss, r.cells FROM :runs r JOIN :tree x ON x.cat = r.val WHERE r.col = 'cat';
INSERT INTO :runs_n SELECT 'path', x.path, r.n FROM :runs_n r JOIN :tree x ON x.cat = r.val WHERE r.col = 'cat';
ANALYZE :runs; ANALYZE :runs_n;

-- Nested rules: each stamp is a path prefix with a sign.  A leaf is allowed when the longest stamp that covers it is an allow.
CREATE OR REPLACE FUNCTION path_leaves(prefix text, allow text[], deny text[] DEFAULT '{}') RETURNS text[] LANGUAGE plpgsql STABLE AS $$
DECLARE out text[]; BEGIN
  EXECUTE format($f$SELECT array_agg(n.val) FROM %I n WHERE n.col = 'path' AND
      (SELECT s.ok FROM (SELECT p, true AS ok FROM unnest($1) p UNION ALL SELECT p, false FROM unnest($2) p) s
        WHERE starts_with(n.val, s.p) ORDER BY length(s.p) DESC LIMIT 1)$f$, prefix||'_runs_n') INTO out USING allow, deny;
  RETURN coalesce(out, '{}'); END $$;

-- One subtree, read as one range of keys.  The database's collation must order text bytewise (here C.UTF-8).
CREATE OR REPLACE FUNCTION knn_subtree(prefix text, q vector, k int, path text, rerank int DEFAULT 300)
RETURNS TABLE (id bigint, dist float8) LANGUAGE plpgsql AS $$
DECLARE best int4[]; qc bytea := substring(bit_send(binary_quantize(q)) FROM 5); BEGIN
  EXECUTE format('SELECT hamtop(ids, codes, $1, $2, NULL, NULL, NULL, NULL, NULL) FROM %I WHERE col = ''path'' AND val >= $3 AND val < $3 || chr(1114111)', prefix||'_runs')
    INTO best USING qc, rerank, path;
  RETURN QUERY EXECUTE format('SELECT a.id::bigint, a.emb <=> $1 FROM %I a WHERE a.id = ANY ($2) ORDER BY (a.emb <=> $1) + 0 LIMIT $3', prefix) USING q, best, k;
END $$;
