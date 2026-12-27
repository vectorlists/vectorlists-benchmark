/*
 * coderuns: a prototype.  One aggregate, hamtop, that reads packed runs of 1-bit codes and keeps the ids of the R codes nearest a question's
 * code by Hamming distance.  A run is an ordinary table row holding up to 128 rows of the indexed table for one filter value:
 *   ids   4 bytes per row (int4send)        codes  W bytes per row (the body of bit_send)
 *   tss   4 bytes per row, optional: an integer attribute tested against [lo, hi] before the code is compared
 *   cells 2 bytes per row, optional: the row's cell, tested against a bitmap of wanted cells
 * Postgres does storage, visibility and the choice of runs (an index scan on the filter value); this code only does the inner loop.
 */
#include "postgres.h"
#include "fmgr.h"
#include "catalog/pg_type.h"
#include "port/pg_bswap.h"
#include "utils/array.h"
#include "varatt.h"

PG_MODULE_MAGIC;

typedef struct HamTop
{
	int			r;				/* codes to keep */
	int			n;				/* codes held */
	int			worst;			/* largest distance held */
	int			wi;				/* its slot */
	uint32	   *id;
	int32	   *d;
} HamTop;

static inline uint32 rd32(const unsigned char *p) { uint32 x; memcpy(&x, p, 4); return pg_ntoh32(x); }
static inline uint16 rd16(const unsigned char *p) { uint16 x; memcpy(&x, p, 2); return pg_ntoh16(x); }

/* keep the code if it is among the r nearest so far */
static inline void
keep(HamTop *s, uint32 id, int h)
{
	if (s->n < s->r)
	{
		s->id[s->n] = id;
		s->d[s->n] = h;
		if (h > s->worst) { s->worst = h; s->wi = s->n; }
		s->n++;
	}
	else if (h < s->worst)
	{
		int			t;

		s->id[s->wi] = id;
		s->d[s->wi] = h;
		s->worst = -1;
		for (t = 0; t < s->r; t++)
			if (s->d[t] > s->worst) { s->worst = s->d[t]; s->wi = t; }
	}
}

PG_FUNCTION_INFO_V1(hamtop_sfunc);
Datum
hamtop_sfunc(PG_FUNCTION_ARGS)
{
	MemoryContext agg;
	HamTop	   *s;
	bytea	   *ids, *codes, *q;
	const unsigned char *ip, *cp, *tp = NULL, *lp = NULL, *mp = NULL;
	uint64		qw[128];
	Size		w, mlen = 0;
	int			n, nw, i, j;
	int32		lo = PG_INT32_MIN, hi = PG_INT32_MAX;

	if (!AggCheckCallContext(fcinfo, &agg))
		elog(ERROR, "hamtop_sfunc called outside an aggregate");
	if (PG_ARGISNULL(0))
	{
		int			r = PG_ARGISNULL(4) ? 300 : PG_GETARG_INT32(4);

		if (r < 1 || r > 1000000)
			ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("hamtop: r must be between 1 and 1000000")));
		s = (HamTop *) MemoryContextAllocZero(agg, sizeof(HamTop));
		s->r = r;
		s->worst = -1;
		s->id = (uint32 *) MemoryContextAlloc(agg, sizeof(uint32) * r);
		s->d = (int32 *) MemoryContextAlloc(agg, sizeof(int32) * r);
	}
	else
		s = (HamTop *) PG_GETARG_POINTER(0);
	if (PG_ARGISNULL(1) || PG_ARGISNULL(2) || PG_ARGISNULL(3))
		PG_RETURN_POINTER(s);

	ids = PG_GETARG_BYTEA_PP(1);
	codes = PG_GETARG_BYTEA_PP(2);
	q = PG_GETARG_BYTEA_PP(3);
	w = VARSIZE_ANY_EXHDR(q);
	if (w == 0 || w % 8 != 0 || w > sizeof(qw))
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("hamtop: the code must be a multiple of 8 bytes, at most %d", (int) sizeof(qw))));
	n = VARSIZE_ANY_EXHDR(ids) / 4;
	if (VARSIZE_ANY_EXHDR(codes) != (Size) n * w)
		ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("hamtop: %d ids but %d bytes of codes of width %d", n, (int) VARSIZE_ANY_EXHDR(codes), (int) w)));
	if (!PG_ARGISNULL(5))
	{
		bytea	   *t = PG_GETARG_BYTEA_PP(5);

		if (VARSIZE_ANY_EXHDR(t) != (Size) n * 4)
			ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("hamtop: attribute run does not match the id run")));
		tp = (const unsigned char *) VARDATA_ANY(t);
		if (!PG_ARGISNULL(6)) lo = PG_GETARG_INT32(6);
		if (!PG_ARGISNULL(7)) hi = PG_GETARG_INT32(7);
	}
	if (!PG_ARGISNULL(8) && !PG_ARGISNULL(9))
	{
		bytea	   *l = PG_GETARG_BYTEA_PP(8), *m = PG_GETARG_BYTEA_PP(9);

		if (VARSIZE_ANY_EXHDR(l) != (Size) n * 2)
			ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("hamtop: cell run does not match the id run")));
		lp = (const unsigned char *) VARDATA_ANY(l);
		mp = (const unsigned char *) VARDATA_ANY(m);
		mlen = VARSIZE_ANY_EXHDR(m);
	}
	memcpy(qw, VARDATA_ANY(q), w);
	nw = w / 8;
	ip = (const unsigned char *) VARDATA_ANY(ids);
	cp = (const unsigned char *) VARDATA_ANY(codes);

	for (i = 0; i < n; i++, cp += w)
	{
		int			h = 0;

		if (tp)
		{
			int32		a = (int32) rd32(tp + 4 * i);

			if (a < lo || a > hi)
				continue;
		}
		if (lp)
		{
			uint16		c = rd16(lp + 2 * i);

			if ((Size) (c >> 3) >= mlen || !(mp[c >> 3] & (1 << (c & 7))))
				continue;
		}
		for (j = 0; j < nw; j++)
		{
			uint64		x;

			memcpy(&x, cp + 8 * j, 8);
			h += __builtin_popcountll(x ^ qw[j]);
		}
		keep(s, rd32(ip + 4 * i), h);
	}
	PG_RETURN_POINTER(s);
}

PG_FUNCTION_INFO_V1(hamtop_final);
Datum
hamtop_final(PG_FUNCTION_ARGS)
{
	HamTop	   *s;
	Datum	   *el;
	int			i;

	if (PG_ARGISNULL(0))
		PG_RETURN_NULL();
	s = (HamTop *) PG_GETARG_POINTER(0);
	el = (Datum *) palloc(sizeof(Datum) * (s->n + 1));
	for (i = 0; i < s->n; i++)
		el[i] = Int32GetDatum((int32) s->id[i]);
	PG_RETURN_ARRAYTYPE_P(construct_array(el, s->n, INT4OID, 4, true, TYPALIGN_INT));
}

/* cellmask(int4[]): a bitmap with one bit per listed cell, for hamtop's last argument */
PG_FUNCTION_INFO_V1(cellmask);
Datum
cellmask(PG_FUNCTION_ARGS)
{
	ArrayType  *a = PG_GETARG_ARRAYTYPE_P(0);
	int32	   *v;
	int			n, i, mx = -1;
	bytea	   *out;
	Size		len;

	if (ARR_NDIM(a) > 1 || ARR_HASNULL(a) || ARR_ELEMTYPE(a) != INT4OID)
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("cellmask: a one-dimensional int4 array without nulls is needed")));
	n = ARR_NDIM(a) == 0 ? 0 : ARR_DIMS(a)[0];
	v = (int32 *) ARR_DATA_PTR(a);
	for (i = 0; i < n; i++)
	{
		if (v[i] < 0 || v[i] > 65535)
			ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("cellmask: cell %d is out of range", v[i])));
		if (v[i] > mx) mx = v[i];
	}
	len = (mx + 8) / 8;
	out = (bytea *) palloc0(VARHDRSZ + len);
	SET_VARSIZE(out, VARHDRSZ + len);
	for (i = 0; i < n; i++)
		((unsigned char *) VARDATA(out))[v[i] >> 3] |= (unsigned char) (1 << (v[i] & 7));
	PG_RETURN_BYTEA_P(out);
}

/*
 * tagsig(int4[]): a 64-bit signature with one bit set per tag.  A row can carry all wanted tags only if its signature has all their bits,
 * so a mismatch rules the row out and a match has to be checked against the row itself.
 */
PG_FUNCTION_INFO_V1(tagsig);
Datum
tagsig(PG_FUNCTION_ARGS)
{
	ArrayType  *a = PG_GETARG_ARRAYTYPE_P(0);
	int			i, n = ArrayGetNItems(ARR_NDIM(a), ARR_DIMS(a));
	const int32 *v = (const int32 *) ARR_DATA_PTR(a);
	uint64		sig = 0;

	if (ARR_ELEMTYPE(a) != INT4OID || ARR_HASNULL(a))
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("tagsig: the tags must be an integer array without nulls")));
	for (i = 0; i < n; i++)
		sig |= UINT64CONST(1) << (((uint64) (uint32) v[i] * UINT64CONST(0x9E3779B97F4A7C15)) >> 58);
	PG_RETURN_INT64((int64) sig);
}

/* hamtop_sig: as hamtop, but a row's code is compared only if its signature (8 bytes per row, int8send) has every bit of `want` */
PG_FUNCTION_INFO_V1(hamtop_sig_sfunc);
Datum
hamtop_sig_sfunc(PG_FUNCTION_ARGS)
{
	MemoryContext agg;
	HamTop	   *s;
	bytea	   *ids, *codes, *q, *sg;
	const unsigned char *ip, *cp, *sp;
	uint64		qw[128], want;
	Size		w;
	int			n, nw, i, j;

	if (!AggCheckCallContext(fcinfo, &agg))
		elog(ERROR, "hamtop_sig_sfunc called outside an aggregate");
	if (PG_ARGISNULL(0))
	{
		int			r = PG_ARGISNULL(4) ? 300 : PG_GETARG_INT32(4);

		if (r < 1 || r > 1000000)
			ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("hamtop_sig: r must be between 1 and 1000000")));
		s = (HamTop *) MemoryContextAllocZero(agg, sizeof(HamTop));
		s->r = r;
		s->worst = -1;
		s->id = (uint32 *) MemoryContextAlloc(agg, sizeof(uint32) * r);
		s->d = (int32 *) MemoryContextAlloc(agg, sizeof(int32) * r);
	}
	else
		s = (HamTop *) PG_GETARG_POINTER(0);
	if (PG_ARGISNULL(1) || PG_ARGISNULL(2) || PG_ARGISNULL(3) || PG_ARGISNULL(5) || PG_ARGISNULL(6))
		PG_RETURN_POINTER(s);
	ids = PG_GETARG_BYTEA_PP(1);
	codes = PG_GETARG_BYTEA_PP(2);
	q = PG_GETARG_BYTEA_PP(3);
	sg = PG_GETARG_BYTEA_PP(5);
	want = (uint64) PG_GETARG_INT64(6);
	w = VARSIZE_ANY_EXHDR(q);
	if (w == 0 || w % 8 != 0 || w > sizeof(qw))
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("hamtop_sig: the code must be a multiple of 8 bytes, at most %d", (int) sizeof(qw))));
	n = VARSIZE_ANY_EXHDR(ids) / 4;
	if (VARSIZE_ANY_EXHDR(codes) != (Size) n * w || VARSIZE_ANY_EXHDR(sg) != (Size) n * 8)
		ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("hamtop_sig: the code or signature run does not match the id run")));
	memcpy(qw, VARDATA_ANY(q), w);
	nw = w / 8;
	ip = (const unsigned char *) VARDATA_ANY(ids);
	cp = (const unsigned char *) VARDATA_ANY(codes);
	sp = (const unsigned char *) VARDATA_ANY(sg);
	for (i = 0; i < n; i++, cp += w)
	{
		uint64		x;
		int			h = 0;

		memcpy(&x, sp + 8 * i, 8);
		if ((pg_ntoh64(x) & want) != want)
			continue;
		for (j = 0; j < nw; j++)
		{
			memcpy(&x, cp + 8 * j, 8);
			h += __builtin_popcountll(x ^ qw[j]);
		}
		keep(s, rd32(ip + 4 * i), h);
	}
	PG_RETURN_POINTER(s);
}

/*
 * rabtop: as hamtop, but the question keeps 4 bits per dimension and two stored numbers per row turn the row's signs into an estimate of
 * the squared distance.  This is the estimator of RaBitQ (Gao and Long, SIGMOD 2024), used here without its random rotation.
 * With z = x - c (row minus the table's centre), s = sign(z) and y = q - c:
 *     |q - x|^2 = |z|^2 + |y|^2 - 2 <y, z>,   and <y, z> is estimated by <y, s> * |z|^2 / |z|_1
 * A row stores |z|^2 and |z|^2 / |z|_1 as two float4 (float4send).  |y|^2 is the same for every row and is left out.
 */
#define RAB_MAXW 64				/* words per code: up to 4096 dimensions */

typedef struct RabTop
{
	int			r;				/* rows to keep */
	int			n;				/* rows held, as a heap with the largest estimate on top */
	float	   *d;
	uint32	   *id;
} RabTop;

/* rabq(real[]): the question minus the centre, as smallest value, step, sum of the rounded values, and four bit planes laid out as the codes */
PG_FUNCTION_INFO_V1(rabq);
Datum
rabq(PG_FUNCTION_ARGS)
{
	ArrayType  *a = PG_GETARG_ARRAYTYPE_P(0);
	int			i, p, d = ArrayGetNItems(ARR_NDIM(a), ARR_DIMS(a)), w = d / 8;
	const float4 *v = (const float4 *) ARR_DATA_PTR(a);
	float		h[3], lo, hi;
	bytea	   *out;
	unsigned char *pl;

	if (ARR_ELEMTYPE(a) != FLOAT4OID || ARR_HASNULL(a) || d == 0 || d % 64 != 0 || d > RAB_MAXW * 64)
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("rabq: needs a real[] without nulls whose length is a multiple of 64, at most %d", RAB_MAXW * 64)));
	lo = hi = v[0];
	for (i = 1; i < d; i++)
	{
		if (v[i] < lo) lo = v[i];
		if (v[i] > hi) hi = v[i];
	}
	h[0] = lo;
	h[1] = hi > lo ? (hi - lo) / 15 : 1;
	h[2] = 0;
	out = (bytea *) palloc0(VARHDRSZ + sizeof(h) + 4 * w);
	SET_VARSIZE(out, VARHDRSZ + sizeof(h) + 4 * w);
	pl = (unsigned char *) VARDATA(out) + sizeof(h);
	for (i = 0; i < d; i++)
	{
		int			u = (int) ((v[i] - lo) / h[1] + 0.5f);

		if (u > 15) u = 15;
		h[2] += lo + h[1] * u;
		for (p = 0; p < 4; p++)
			if (u & (1 << p))
				pl[p * w + i / 8] |= 0x80 >> (i % 8);
	}
	memcpy(VARDATA(out), h, sizeof(h));
	PG_RETURN_BYTEA_P(out);
}

static inline float rdf4(const unsigned char *p) { uint32 x = rd32(p); float f; memcpy(&f, &x, 4); return f; }

static inline void
rab_keep(RabTop *s, uint32 id, float d)
{
	int			i, c;

	if (s->n < s->r)
	{
		for (i = s->n++; i > 0 && s->d[(i - 1) / 2] < d; i = (i - 1) / 2)
		{
			s->d[i] = s->d[(i - 1) / 2];
			s->id[i] = s->id[(i - 1) / 2];
		}
	}
	else if (d < s->d[0])
	{
		for (i = 0; (c = 2 * i + 1) < s->n; i = c)
		{
			if (c + 1 < s->n && s->d[c + 1] > s->d[c]) c++;
			if (s->d[c] <= d) break;
			s->d[i] = s->d[c];
			s->id[i] = s->id[c];
		}
	}
	else
		return;
	s->d[i] = d;
	s->id[i] = id;
}

static pg_attribute_always_inline void
rab_scan(RabTop *s, int n, int nw, const unsigned char *ip, const unsigned char *cp, const unsigned char *rp, const unsigned char *sp,
		 int sw, const uint64 *want, const unsigned char *tp, int32 lo, int32 hi, const uint64 *pl, const float *h)
{
	int			i, j;

	for (i = 0; i < n; i++, cp += 8 * nw)
	{
		uint64		x;
		int			pc = 0, dot = 0;

		if (sp)
		{
			memcpy(&x, sp + 8 * sw * i, 8);
			if ((x & want[0]) != want[0])
				continue;
			if (sw == 2)
			{
				memcpy(&x, sp + 16 * i + 8, 8);
				if ((x & want[1]) != want[1])
					continue;
			}
		}
		if (tp)
		{
			int32		t = (int32) rd32(tp + 4 * i);

			if (t < lo || t > hi)
				continue;
		}
		for (j = 0; j < nw; j++)
		{
			memcpy(&x, cp + 8 * j, 8);
			pc += __builtin_popcountll(x);
			dot += __builtin_popcountll(x & pl[j]) + 2 * __builtin_popcountll(x & pl[nw + j])
				+ 4 * __builtin_popcountll(x & pl[2 * nw + j]) + 8 * __builtin_popcountll(x & pl[3 * nw + j]);
		}
		rab_keep(s, rd32(ip + 4 * i), rdf4(rp + 8 * i) - 2 * rdf4(rp + 8 * i + 4) * (2 * (h[0] * pc + h[1] * dot) - h[2]));
	}
}

/* one packed run; the last arguments are (signatures of 8 or 16 bytes, wanted signature) or, with range set, (attribute, lowest, highest) */
static Datum
rab_step(FunctionCallInfo fcinfo, bool range)
{
	MemoryContext agg;
	RabTop	   *s;
	bytea	   *ids, *codes, *corr, *q;
	const unsigned char *ip, *cp, *rp, *sp = NULL, *tp = NULL;
	uint64		pl[4 * RAB_MAXW], want[2] = {0, 0};
	int			sw = 1;
	int32		lo = PG_INT32_MIN, hi = PG_INT32_MAX;
	float		h[3];
	int			n, w, nw;

	if (!AggCheckCallContext(fcinfo, &agg))
		elog(ERROR, "rabtop called outside an aggregate");
	if (PG_ARGISNULL(0))
	{
		int			r = PG_ARGISNULL(5) ? 100 : PG_GETARG_INT32(5);

		if (r < 1 || r > 1000000)
			ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("rabtop: r must be between 1 and 1000000")));
		s = (RabTop *) MemoryContextAllocZero(agg, sizeof(RabTop));
		s->r = r;
		s->d = (float *) MemoryContextAlloc(agg, sizeof(float) * r);
		s->id = (uint32 *) MemoryContextAlloc(agg, sizeof(uint32) * r);
	}
	else
		s = (RabTop *) PG_GETARG_POINTER(0);
	if (PG_ARGISNULL(1) || PG_ARGISNULL(2) || PG_ARGISNULL(3) || PG_ARGISNULL(4))
		PG_RETURN_POINTER(s);
	ids = PG_GETARG_BYTEA_PP(1);
	codes = PG_GETARG_BYTEA_PP(2);
	corr = PG_GETARG_BYTEA_PP(3);
	q = PG_GETARG_BYTEA_PP(4);
	w = ((int) VARSIZE_ANY_EXHDR(q) - (int) sizeof(h)) / 4;
	if (w <= 0 || w % 8 != 0 || w > RAB_MAXW * 8 || VARSIZE_ANY_EXHDR(q) != sizeof(h) + 4 * (Size) w)
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("rabtop: the question must come from rabq()")));
	n = VARSIZE_ANY_EXHDR(ids) / 4;
	if (VARSIZE_ANY_EXHDR(codes) != (Size) n * w || VARSIZE_ANY_EXHDR(corr) != (Size) n * 8)
		ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("rabtop: the code or correction run does not match the id run")));
	if (range && !PG_ARGISNULL(6))
	{
		bytea	   *g = PG_GETARG_BYTEA_PP(6);

		if (VARSIZE_ANY_EXHDR(g) != (Size) n * 4)
			ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("rabtop: the attribute run does not match the id run")));
		tp = (const unsigned char *) VARDATA_ANY(g);
		if (!PG_ARGISNULL(7)) lo = PG_GETARG_INT32(7);
		if (!PG_ARGISNULL(8)) hi = PG_GETARG_INT32(8);
	}
	else if (!range && !PG_ARGISNULL(6) && !PG_ARGISNULL(7))
	{
		bytea	   *g = PG_GETARG_BYTEA_PP(6), *wb = PG_GETARG_BYTEA_PP(7);

		sw = VARSIZE_ANY_EXHDR(wb) / 8;
		if ((sw != 1 && sw != 2) || VARSIZE_ANY_EXHDR(wb) != 8 * (Size) sw || VARSIZE_ANY_EXHDR(g) != (Size) n * 8 * sw)
			ereport(ERROR, (errcode(ERRCODE_DATA_CORRUPTED), errmsg("rabtop: the signature run does not match the id run or the wanted signature")));
		sp = (const unsigned char *) VARDATA_ANY(g);
		memcpy(want, VARDATA_ANY(wb), 8 * sw);	/* compared in stored byte order, so no swapping */
	}
	memcpy(h, VARDATA_ANY(q), sizeof(h));
	memcpy(pl, (const unsigned char *) VARDATA_ANY(q) + sizeof(h), 4 * w);
	nw = w / 8;
	ip = (const unsigned char *) VARDATA_ANY(ids);
	cp = (const unsigned char *) VARDATA_ANY(codes);
	rp = (const unsigned char *) VARDATA_ANY(corr);
	if (nw == 3)				/* 192 dimensions, compiled with the word count fixed */
		rab_scan(s, n, 3, ip, cp, rp, sp, sw, want, tp, lo, hi, pl, h);
	else if (nw == 6)			/* 384 dimensions */
		rab_scan(s, n, 6, ip, cp, rp, sp, sw, want, tp, lo, hi, pl, h);
	else
		rab_scan(s, n, nw, ip, cp, rp, sp, sw, want, tp, lo, hi, pl, h);
	PG_RETURN_POINTER(s);
}

PG_FUNCTION_INFO_V1(rabtop_sfunc);
Datum
rabtop_sfunc(PG_FUNCTION_ARGS)
{
	return rab_step(fcinfo, false);
}

PG_FUNCTION_INFO_V1(rabtop_range_sfunc);
Datum
rabtop_range_sfunc(PG_FUNCTION_ARGS)
{
	return rab_step(fcinfo, true);
}

/* tagsig16(int4[]): a 128-bit signature with two bits per tag; bit i is 0x80 >> (i % 8) of byte i / 8 */
PG_FUNCTION_INFO_V1(tagsig16);
Datum
tagsig16(PG_FUNCTION_ARGS)
{
	ArrayType  *a = PG_GETARG_ARRAYTYPE_P(0);
	int			i, n = ArrayGetNItems(ARR_NDIM(a), ARR_DIMS(a));
	const int32 *t = (const int32 *) ARR_DATA_PTR(a);
	bytea	   *out = (bytea *) palloc0(VARHDRSZ + 16);
	unsigned char *p = (unsigned char *) VARDATA(out);

	if (ARR_ELEMTYPE(a) != INT4OID || ARR_HASNULL(a))
		ereport(ERROR, (errcode(ERRCODE_INVALID_PARAMETER_VALUE), errmsg("tagsig16: needs an int4[] without nulls")));
	SET_VARSIZE(out, VARHDRSZ + 16);
	for (i = 0; i < n; i++)
	{
		int			b1 = (int) (((uint64) (uint32) t[i] * UINT64CONST(0x9E3779B97F4A7C15)) >> 57), b2 = (int) (((uint64) (uint32) t[i] * UINT64CONST(0xC2B2AE3D27D4EB4F)) >> 57);

		p[b1 / 8] |= 0x80 >> (b1 % 8);
		p[b2 / 8] |= 0x80 >> (b2 % 8);
	}
	PG_RETURN_BYTEA_P(out);
}

typedef struct RabItem { float d; uint32 id; } RabItem;

static int
rab_cmp(const void *a, const void *b)
{
	const RabItem *x = (const RabItem *) a, *y = (const RabItem *) b;

	return x->d < y->d ? -1 : x->d > y->d ? 1 : x->id < y->id ? -1 : x->id > y->id;
}

/* the ids kept, smallest estimate first, so that a caller can re-rank them in batches and stop early */
PG_FUNCTION_INFO_V1(rabtop_final);
Datum
rabtop_final(PG_FUNCTION_ARGS)
{
	RabTop	   *s;
	RabItem    *it;
	Datum	   *el;
	int			i;

	if (PG_ARGISNULL(0))
		PG_RETURN_NULL();
	s = (RabTop *) PG_GETARG_POINTER(0);
	it = (RabItem *) palloc(sizeof(RabItem) * (s->n + 1));
	el = (Datum *) palloc(sizeof(Datum) * (s->n + 1));
	for (i = 0; i < s->n; i++)
	{
		it[i].d = s->d[i];
		it[i].id = s->id[i];
	}
	qsort(it, s->n, sizeof(RabItem), rab_cmp);
	for (i = 0; i < s->n; i++)
		el[i] = Int32GetDatum((int32) it[i].id);
	PG_RETURN_ARRAYTYPE_P(construct_array(el, s->n, INT4OID, 4, true, TYPALIGN_INT));
}
