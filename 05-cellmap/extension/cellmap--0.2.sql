\echo Use "CREATE EXTENSION cellmap CASCADE" to load this file. \quit
CREATE FUNCTION cellmap_handler(internal) RETURNS index_am_handler AS 'MODULE_PATHNAME' LANGUAGE C;
CREATE ACCESS METHOD cellmap TYPE INDEX HANDLER cellmap_handler;
-- Support function 1 only tells the access method which metric the operator class uses.
CREATE FUNCTION cellmap_metric_l2() RETURNS int4 AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE PARALLEL SAFE;
CREATE FUNCTION cellmap_metric_cosine() RETURNS int4 AS 'MODULE_PATHNAME' LANGUAGE C IMMUTABLE PARALLEL SAFE;
CREATE OPERATOR CLASS vector_l2_ops DEFAULT FOR TYPE vector USING cellmap AS
  OPERATOR 1 <-> (vector, vector) FOR ORDER BY float_ops, FUNCTION 1 (vector, vector) cellmap_metric_l2();
CREATE OPERATOR CLASS vector_cosine_ops FOR TYPE vector USING cellmap AS
  OPERATOR 1 <=> (vector, vector) FOR ORDER BY float_ops, FUNCTION 1 (vector, vector) cellmap_metric_cosine();
