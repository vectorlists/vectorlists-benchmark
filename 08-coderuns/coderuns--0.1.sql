\echo Use "CREATE EXTENSION coderuns" to load this file. \quit
CREATE FUNCTION hamtop_sfunc(internal, bytea, bytea, bytea, int4, bytea, int4, int4, bytea, bytea) RETURNS internal AS 'MODULE_PATHNAME' LANGUAGE C;
CREATE FUNCTION hamtop_final(internal) RETURNS int4[] AS 'MODULE_PATHNAME' LANGUAGE C;
-- hamtop(ids, codes, question code, R, attribute run or NULL, lo, hi, cell run or NULL, cell bitmap or NULL)
CREATE AGGREGATE hamtop(bytea, bytea, bytea, int4, bytea, int4, int4, bytea, bytea) (SFUNC = hamtop_sfunc, STYPE = internal, FINALFUNC = hamtop_final);
CREATE FUNCTION cellmask(int4[]) RETURNS bytea AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE STRICT;
