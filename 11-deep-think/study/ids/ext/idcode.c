/* Score a 128-bit id against a question.  The id is a version-8 UUID whose bytes 0-5, 7 and 9-13 are the twelve code bytes of the
 * row's vector; the second argument is the question's table of 12 x 256 float4 inner products with the code centres. */
#include "postgres.h"
#include "fmgr.h"
#include "catalog/pg_type.h"
#include "utils/array.h"
#include "utils/uuid.h"
#include "utils/memutils.h"
PG_MODULE_MAGIC;

static inline float4 score(const unsigned char *u, const float4 *t)
{
	return t[u[0]] + t[256 + u[1]] + t[512 + u[2]] + t[768 + u[3]] + t[1024 + u[4]] + t[1280 + u[5]]
		+ t[1536 + u[7]] + t[1792 + u[9]] + t[2048 + u[10]] + t[2304 + u[11]] + t[2560 + u[12]] + t[2816 + u[13]];
}
static const float4 *table_arg(bytea *b)
{
	if (VARSIZE_ANY_EXHDR(b) != 3072 * sizeof(float4))
		ereport(ERROR, (errmsg("the question table must hold 12 x 256 float4 values")));
	return (const float4 *) VARDATA_ANY(b);
}

PG_FUNCTION_INFO_V1(id_similarity);
Datum id_similarity(PG_FUNCTION_ARGS)
{
	PG_RETURN_FLOAT4(score(PG_GETARG_UUID_P(0)->data, table_arg(PG_GETARG_BYTEA_PP(1))));
}

/* aggregate id_top(id, table, k): the k best ids as uuid[], best last; keeps a min-heap, no sort node needed */
typedef struct { int k, n; float4 t[3072]; float4 *s; pg_uuid_t *u; } Top;

PG_FUNCTION_INFO_V1(id_top_step);
Datum id_top_step(PG_FUNCTION_ARGS)
{
	MemoryContext agg;
	Top *h;
	float4 v;
	pg_uuid_t *id;
	int i;

	if (!AggCheckCallContext(fcinfo, &agg)) elog(ERROR, "id_top_step called outside an aggregate");
	if (PG_ARGISNULL(0))
	{
		h = MemoryContextAlloc(agg, sizeof(Top)); h->k = PG_GETARG_INT32(3); h->n = 0;
		memcpy(h->t, table_arg(PG_GETARG_BYTEA_PP(2)), sizeof(h->t));
		h->s = MemoryContextAlloc(agg, h->k * sizeof(float4)); h->u = MemoryContextAlloc(agg, h->k * sizeof(pg_uuid_t));
	}
	else h = (Top *) PG_GETARG_POINTER(0);
	if (PG_ARGISNULL(1)) PG_RETURN_POINTER(h);
	id = PG_GETARG_UUID_P(1); v = score(id->data, h->t);
	if (h->n < h->k)
	{
		for (i = h->n++; i > 0 && h->s[(i - 1) / 2] > v; i = (i - 1) / 2) { h->s[i] = h->s[(i - 1) / 2]; h->u[i] = h->u[(i - 1) / 2]; }
		h->s[i] = v; h->u[i] = *id;
	}
	else if (v > h->s[0])
	{
		for (i = 0;;)
		{
			int c = 2 * i + 1;
			if (c >= h->n) break;
			if (c + 1 < h->n && h->s[c + 1] < h->s[c]) c++;
			if (h->s[c] >= v) break;
			h->s[i] = h->s[c]; h->u[i] = h->u[c]; i = c;
		}
		h->s[i] = v; h->u[i] = *id;
	}
	PG_RETURN_POINTER(h);
}

PG_FUNCTION_INFO_V1(id_top_final);
Datum id_top_final(PG_FUNCTION_ARGS)
{
	Top *h = PG_ARGISNULL(0) ? NULL : (Top *) PG_GETARG_POINTER(0);
	Datum *d;
	int i;
	if (h == NULL) PG_RETURN_NULL();
	d = palloc(h->n * sizeof(Datum));
	for (i = 0; i < h->n; i++) d[i] = UUIDPGetDatum(&h->u[i]);
	PG_RETURN_ARRAYTYPE_P(construct_array(d, h->n, UUIDOID, UUID_LEN, false, TYPALIGN_CHAR));
}
