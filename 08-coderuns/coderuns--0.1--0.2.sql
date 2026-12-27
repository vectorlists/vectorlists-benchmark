\echo Use "ALTER EXTENSION coderuns UPDATE" to load this file. \quit
-- 0.2: filters that need several tags at once (E82)
CREATE FUNCTION tagsig(int4[]) RETURNS int8 AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE STRICT PARALLEL SAFE;
CREATE FUNCTION hamtop_sig_sfunc(internal, bytea, bytea, bytea, int4, bytea, int8) RETURNS internal AS 'MODULE_PATHNAME' LANGUAGE C;
-- hamtop_sig(ids, codes, question code, R, signature run, wanted signature)
CREATE AGGREGATE hamtop_sig(bytea, bytea, bytea, int4, bytea, int8) (SFUNC = hamtop_sig_sfunc, STYPE = internal, FINALFUNC = hamtop_final);
