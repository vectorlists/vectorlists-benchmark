\echo Use "ALTER EXTENSION coderuns UPDATE" to load this file. \quit
-- 0.3: the question in 4 bits per dimension and two correction numbers per row (the estimator of RaBitQ)
CREATE FUNCTION rabq(real[]) RETURNS bytea AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE STRICT PARALLEL SAFE;
CREATE FUNCTION tagsig16(int4[]) RETURNS bytea AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE STRICT PARALLEL SAFE;
CREATE FUNCTION rabtop_sfunc(internal, bytea, bytea, bytea, bytea, int4, bytea, bytea) RETURNS internal AS 'MODULE_PATHNAME' LANGUAGE C;
CREATE FUNCTION rabtop_final(internal) RETURNS int4[] AS 'MODULE_PATHNAME' LANGUAGE C;
-- rabtop(ids, codes, corrections, rabq(question minus centre), R, signature run or NULL, wanted signature or NULL): the R best ids, best estimate first
CREATE AGGREGATE rabtop(bytea, bytea, bytea, bytea, int4, bytea, bytea) (SFUNC = rabtop_sfunc, STYPE = internal, FINALFUNC = rabtop_final);
CREATE FUNCTION rabtop_range_sfunc(internal, bytea, bytea, bytea, bytea, int4, bytea, int4, int4) RETURNS internal AS 'MODULE_PATHNAME' LANGUAGE C;
-- rabtop(ids, codes, corrections, rabq(question minus centre), R, attribute run or NULL, lowest or NULL, highest or NULL)
CREATE AGGREGATE rabtop(bytea, bytea, bytea, bytea, int4, bytea, int4, int4) (SFUNC = rabtop_range_sfunc, STYPE = internal, FINALFUNC = rabtop_final);
