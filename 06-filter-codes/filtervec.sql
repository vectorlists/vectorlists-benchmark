-- filtervec: write a filter's ingredients into the vector, so that a filtered nearest-neighbour search becomes a plain one.
-- Plain SQL on top of pgvector.  Nothing to compile or install; works with any index that orders by L2 distance.
--
--   row      [ unit embedding ; block for column 1 ; block for column 2 ; ... ]
--   question [ unit question  ; weights for column 1 ; zeros for a column the filter does not mention ; ... ]
--
-- Rows that pass the filter differ from the question only in the embedding part (plus a constant).  Every other row is pushed away
-- by a fixed amount for each condition it fails.  Argument and limits: 05-cellmap/record/theory.md, sections 3 to 6.
--
-- Four kinds of block, one per filterable column:
--   fv_code    hashed label   m coordinates          column = value                      any number of distinct values
--   fv_onehot  one-hot        one per value          = , IN (...), NOT IN (...)          a known, modest list of values
--   fv_tags    multi-hot      one per tag, plus one  array column contains a tag (AND)   a known, modest list of tags
--   fv_range   thermometer    one per bucket edge    >= , < , BETWEEN on bucket edges    numbers and dates
-- A block costs coordinates.  theory.md section 6 shows these counts cannot be beaten for an exact filter.

-- ---------------------------------------------------------------------------------------------------------------- hashed labels
-- A code is m coordinates of +1/sqrt(m) or -1/sqrt(m), read from the first m bits of sha256(label).  There is no table of codes to
-- keep, so the functions are truly IMMUTABLE and can be used in an expression index.  They are written without sub-selects so that
-- Postgres inlines them: about 20 microseconds a row instead of 50.  m <= 256.

-- scale * code(label) as a vector of m coordinates.  A NULL label gives m zeros.
CREATE OR REPLACE FUNCTION fv_code(label text, m int, scale real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT CASE WHEN label IS NULL THEN array_fill(0::real, ARRAY[m])::vector ELSE
    ('[' || rtrim(replace(replace(
        translate(substr((('x' || encode(sha256(convert_to(label, 'UTF8')), 'hex'))::bit(256))::text, 1, m), '01', 'ab'),
        'a', '-' || (scale / sqrt(m))::real::text || ','), 'b', (scale / sqrt(m))::real::text || ','), ',') || ']')::vector END
$$;

-- The vector to index: one hashed label per column (for a tree, one per level).  A row with no value in a column gets the filler
-- label '' there (theory.md: uneven depth).
CREATE OR REPLACE FUNCTION fv_row(emb vector, m int, s real, l1 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(emb) || fv_code(coalesce(l1, ''), m, s) $$;
CREATE OR REPLACE FUNCTION fv_row(emb vector, m int, s real, l1 text, l2 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(emb) || fv_code(coalesce(l1, ''), m, s) || fv_code(coalesce(l2, ''), m, s) $$;
CREATE OR REPLACE FUNCTION fv_row(emb vector, m int, s real, l1 text, l2 text, l3 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(emb) || fv_code(coalesce(l1, ''), m, s) || fv_code(coalesce(l2, ''), m, s) || fv_code(coalesce(l3, ''), m, s) $$;

-- The vector to ask with.  NULL leaves a column open: "anything under archive X" is fv_ask(q, m, b, 'X', NULL).
CREATE OR REPLACE FUNCTION fv_ask(q vector, m int, b real, l1 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(q) || fv_code(l1, m, b) $$;
CREATE OR REPLACE FUNCTION fv_ask(q vector, m int, b real, l1 text, l2 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(q) || fv_code(l1, m, b) || fv_code(l2, m, b) $$;
CREATE OR REPLACE FUNCTION fv_ask(q vector, m int, b real, l1 text, l2 text, l3 text) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT l2_normalize(q) || fv_code(l1, m, b) || fv_code(l2, m, b) || fv_code(l3, m, b) $$;

-- How far apart the codes of a set of sibling labels are: the smallest squared distance between any two.  b * s * this number must
-- exceed the largest gap to bridge between an allowed row and a nearer forbidden one (at most 4 for unit vectors, about 1.5 in
-- practice).  Zero means two labels collide: raise m.
CREATE OR REPLACE FUNCTION fv_min_gap(labels text[], m int) RETURNS real
LANGUAGE sql IMMUTABLE AS $$
  SELECT min((fv_code(a, m, 1) <-> fv_code(b, m, 1)) ^ 2)::real FROM unnest(labels) AS a, unnest(labels) AS b WHERE a < b
$$;

-- ----------------------------------------------------------------------------------------------------------------------- one-hot
-- Row block: scale at the position of val in vals, zeros elsewhere (all zeros if val is not in vals).  Inlined.
CREATE OR REPLACE FUNCTION fv_onehot(val text, vals text[], scale real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT CASE WHEN array_position(vals, val) IS NULL THEN array_fill(0::real, ARRAY[cardinality(vals)])::vector ELSE
    ('[' || repeat('0,', array_position(vals, val) - 1) || scale::text || repeat(',0', cardinality(vals) - array_position(vals, val)) || ']')::vector END
$$;
-- Question weights for  column IN (listed):  b on each listed value.  When more than half the values are listed it asks for the
-- complement instead, -b on each value not listed, which is the same filter with a shorter weight vector.
CREATE OR REPLACE FUNCTION fv_ask_in(listed text[], vals text[], b real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT array(SELECT CASE WHEN 2 * cardinality(listed) <= cardinality(vals) THEN CASE WHEN v = ANY (listed) THEN b ELSE 0 END
                           ELSE CASE WHEN v = ANY (listed) THEN 0 ELSE -b END END
               FROM unnest(vals) WITH ORDINALITY AS u(v, o) ORDER BY o)::vector
$$;
-- Question weights for  column NOT IN (unwanted).
CREATE OR REPLACE FUNCTION fv_ask_not_in(unwanted text[], vals text[], b real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT array(SELECT CASE WHEN v = ANY (unwanted) THEN -b ELSE 0 END FROM unnest(vals) WITH ORDINALITY AS u(v, o) ORDER BY o)::vector
$$;

-- --------------------------------------------------------------------------------------------------------------------- multi-hot
-- Row block for an array column: scale at the position of every tag the row carries, plus one last coordinate that brings every
-- row's block to the same length, so that distance and inner product order the rows alike.  cardinality(vals) + 1 coordinates.
CREATE OR REPLACE FUNCTION fv_tags(tags text[], vals text[], scale real, maxtags int) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT (array(SELECT CASE WHEN v = ANY (tags) THEN scale ELSE 0 END FROM unnest(vals) WITH ORDINALITY AS u(v, o) ORDER BY o)
          || (scale * sqrt(greatest(maxtags - (SELECT count(*) FROM unnest(vals) AS v WHERE v = ANY (tags)), 0)))::real)::vector
$$;
-- Question weights for  tags @> wanted  (the row carries every wanted tag).
CREATE OR REPLACE FUNCTION fv_ask_tags(wanted text[], vals text[], b real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT (array(SELECT CASE WHEN v = ANY (wanted) THEN b ELSE 0 END FROM unnest(vals) WITH ORDINALITY AS u(v, o) ORDER BY o) || 0::real)::vector
$$;

-- ------------------------------------------------------------------------------------------------------------------- thermometer
-- Row block for a number or date: coordinate j is +scale when x >= edges[j], else -scale.  edges must be ascending.  Inlined.
CREATE OR REPLACE FUNCTION fv_range(x float8, edges float8[], scale real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT ('[' || rtrim(repeat(scale::text || ',', width_bucket(x, edges)) || repeat('-' || scale::text || ',', cardinality(edges) - width_bucket(x, edges)), ',') || ']')::vector
$$;
-- Question weights for  lo <= x < hi  (either end may be NULL).  +b on the last edge at or below lo, -b on the first edge at or above hi.
-- Exact when lo and hi are edges.  Otherwise the geometric filter is the next wider range on the edges, and the caller keeps the
-- true condition as a WHERE on the returned rows (see fv_range_is_exact).
CREATE OR REPLACE FUNCTION fv_ask_range(lo float8, hi float8, edges float8[], b real) RETURNS vector
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT array(SELECT CASE WHEN lo IS NOT NULL AND o = width_bucket(lo, edges) THEN b
                           WHEN hi IS NOT NULL AND o = (SELECT min(j) FROM generate_subscripts(edges, 1) AS j WHERE edges[j] >= hi) THEN -b ELSE 0 END
               FROM unnest(edges) WITH ORDINALITY AS u(e, o) ORDER BY o)::vector
$$;
CREATE OR REPLACE FUNCTION fv_range_is_exact(lo float8, hi float8, edges float8[]) RETURNS bool
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT (lo IS NULL OR lo = ANY (edges) OR lo <= edges[1]) AND (hi IS NULL OR hi = ANY (edges) OR hi > edges[cardinality(edges)])
$$;
