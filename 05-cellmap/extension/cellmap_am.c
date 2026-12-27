/* The index access method: build, insert, and the row-to-cell map. */
#include "cellmap.h"
#include <math.h>
#include "access/amapi.h"
#include "access/reloptions.h"
#include "access/tableam.h"
#include "catalog/index.h"
#include "commands/vacuum.h"
#include "common/pg_prng.h"
#include "miscadmin.h"
#include "nodes/execnodes.h"
#include "storage/lmgr.h"
#include "utils/memutils.h"
#include "varatt.h"

PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(cellmap_handler);
PG_FUNCTION_INFO_V1(cellmap_metric_l2);
PG_FUNCTION_INFO_V1(cellmap_metric_cosine);
Datum		cellmap_metric_l2(PG_FUNCTION_ARGS) { PG_RETURN_INT32(0); }
Datum		cellmap_metric_cosine(PG_FUNCTION_ARGS) { PG_RETURN_INT32(1); }
void		_PG_init(void);

typedef struct CmOptions
{
	int32		vl_len_;
	int			cells;
} CmOptions;
static relopt_kind cm_relopt_kind;

void
_PG_init(void)
{
	cm_relopt_kind = add_reloption_kind();
	add_int_reloption(cm_relopt_kind, "cells", "Number of cells (0: 2 * sqrt(rows))", 0, 0, CM_MAX_CELLS, AccessExclusiveLock);
	cm_scan_init();
}

/* Copy a vector out (dim floats, not rotated), normalised for cosine. False if it has no usable direction. */
bool
cm_load(Datum v, const CmMeta *m, float *out)
{
	CmVector   *vec = (CmVector *) PG_DETOAST_DATUM(v);
	float		n = 0;

	if (vec->dim != m->dim)
		ereport(ERROR, (errcode(ERRCODE_DATA_EXCEPTION),
						errmsg("different vector dimensions %d and %d", vec->dim, m->dim)));
	memcpy(out, vec->x, sizeof(float) * m->dim);
	if ((Pointer) vec != DatumGetPointer(v))
		pfree(vec);
	if (!m->cosine)
		return true;
	for (int i = 0; i < m->dim; i++)
		n += out[i] * out[i];
	if (!(n > 0))
		return false;
	n = 1 / sqrtf(n);
	for (int i = 0; i < m->dim; i++)
		out[i] *= n;
	return true;
}

/* Measured probability that a row of a cell scoring z beats the cutoff distance */
double
cm_tail(const CmMeta *m, double z)
{
	double		p = (z + 4) * 4;
	int			i;

	if (p <= 0)
		return m->tailp[0];
	if (p >= CM_NTAIL)
		return 0;
	i = (int) p;
	return m->tailp[i] + (m->tailp[i + 1] - m->tailp[i]) * (p - i);
}

static void
cm_group_space(CmCache *c, void *space, int cells)
{
	c->groups = 0;
	c->leader = space;
	c->gfirst = c->leader + cells + 1;
	c->member = c->gfirst + cells + 2;
}

/* About sqrt(cells) groups, led by centroids taken at even steps (their order is random) */
static void
cm_make_groups(CmCache *c)
{
	int			C = c->m.cells,
				G = Max(1, (int) sqrt(C));
	uint16	   *of = palloc(sizeof(uint16) * C),
			   *at = palloc0(sizeof(uint16) * (G + 1));

	memset(c->gfirst, 0, sizeof(uint16) * (G + 1));
	for (int g = 0; g < G; g++)
		c->leader[g] = (int64) g * C / G;
	for (int i = 0; i < C; i++)
	{
		float		best = INFINITY;

		for (int g = 0; g < G; g++)
		{
			float		d = cm_l2sq(CmCentroid(c, i), CmCentroid(c, c->leader[g]), c->m.pad);

			if (d < best)
			{
				best = d;
				of[i] = g;
			}
		}
		c->gfirst[of[i] + 1]++;
	}
	for (int g = 0; g < G; g++)
		at[g + 1] = c->gfirst[g + 1] += c->gfirst[g];
	for (int i = 0; i < C; i++)
		c->member[at[of[i]]++] = i;
	pfree(of);
	pfree(at);
	c->groups = G;
}

/*
 * The nearest centroid, or one nearly as near: tries only the most promising groups. A row in its
 * second-best cell is still found, because the statistics describe the cells as filled.
 */
static int
cm_nearest(CmCache *c, const float *x, float *best)
{
	int			b = 0,
				G,
				tries;
	float		dg[512];

	*best = INFINITY;
	if (c->m.cells >= 256 && c->groups == 0)
		cm_make_groups(c);
	G = c->m.cells >= 256 ? c->groups : 1;
	tries = G == 1 ? 1 : Min(G, Max(8, G / 5));
	if (G > 1)
		for (int g = 0; g < G; g++)
			dg[g] = cm_l2sq(x, CmCentroid(c, c->leader[g]), c->m.pad);
	for (int t = 0; t < tries; t++)
	{
		int			g = 0,
					from = 0,
					to = c->m.cells;

		if (G > 1)
		{
			for (int i = 1; i < G; i++)
				if (dg[i] < dg[g])
					g = i;
			dg[g] = INFINITY;
			from = c->gfirst[g];
			to = c->gfirst[g + 1];
		}
		for (int j = from; j < to; j++)
		{
			int			i = G > 1 ? c->member[j] : j;
			float		d = cm_l2sq(x, CmCentroid(c, i), c->m.pad);

			if (d < *best)
			{
				*best = d;
				b = i;
			}
		}
	}
	return b;
}

/* ---------- pages ---------- */
static void
cm_page_init(Page page)
{
	PageInit(page, BLCKSZ, 0);
	/* everything is content: generic WAL drops the hole between lower and upper */
	((PageHeader) page)->pd_lower = ((PageHeader) page)->pd_upper;
	memset(PageGetContents(page), 0, CM_BYTES);
}

static void
cm_append(Relation index, ForkNumber fork, const void *data, Size len)
{
	Buffer		buf = ReadBufferExtended(index, fork, P_NEW, RBM_ZERO_AND_LOCK, NULL);
	GenericXLogState *st = GenericXLogStart(index);
	Page		page = GenericXLogRegisterBuffer(st, buf, GENERIC_XLOG_FULL_IMAGE);

	cm_page_init(page);
	memcpy(PageGetContents(page), data, len);
	if (fork == INIT_FORKNUM)
	{
		/* the init fork must reach WAL even though the index is unlogged */
		GenericXLogAbort(st);
		START_CRIT_SECTION();
		cm_page_init(BufferGetPage(buf));
		memcpy(PageGetContents(BufferGetPage(buf)), data, len);
		MarkBufferDirty(buf);
		log_newpage_buffer(buf, false);
		END_CRIT_SECTION();
	}
	else
		GenericXLogFinish(st);
	UnlockReleaseBuffer(buf);
}

static void
cm_append_all(Relation index, const char *data, Size len)
{
	for (Size at = 0; at < len; at += CM_BYTES)
	{
		CHECK_FOR_INTERRUPTS();
		cm_append(index, MAIN_FORKNUM, data + at, Min(len - at, (Size) CM_BYTES));
	}
}

/* The metadata as of now */
void
cm_meta(Relation index, CmMeta *m)
{
	Buffer		buf = ReadBuffer(index, 0);

	LockBuffer(buf, BUFFER_LOCK_SHARE);
	memcpy(m, PageGetContents(BufferGetPage(buf)), sizeof(*m));
	UnlockReleaseBuffer(buf);
	if (m->magic != CM_MAGIC)
		ereport(ERROR, (errmsg("index \"%s\" was not built by this version of cellmap", RelationGetRelationName(index)),
						errhint("REINDEX it.")));
}

/* Centroids and statistics never change after a build, so keep them in the relcache. */
CmCache *
cm_cache(Relation index)
{
	CmMeta		m;
	CmCache    *c;
	Size		len,
				coarse;

	if (index->rd_amcache)
		return (CmCache *) index->rd_amcache;
	cm_meta(index, &m);
	len = m.cells ? sizeof(float) * CM_DATA_FLOATS(m.cells, m.pad) : 0;
	coarse = m.built / CM_COARSE + 1;
	c = MemoryContextAllocHuge(index->rd_indexcxt, offsetof(CmCache, data) + len + sizeof(uint16) * coarse + CM_GROUP_BYTES(m.cells));
	c->m = m;
	c->cellAt = (uint16 *) ((char *) c->data + len);
	cm_group_space(c, c->cellAt + coarse, m.cells);
	for (Size at = 0; at < len; at += CM_BYTES)
	{
		Buffer		buf = ReadBuffer(index, 1 + at / CM_BYTES);

		LockBuffer(buf, BUFFER_LOCK_SHARE);
		memcpy((char *) c->data + at, PageGetContents(BufferGetPage(buf)), Min(len - at, (Size) CM_BYTES));
		UnlockReleaseBuffer(buf);
	}
	for (uint32 i = 0, cell = 0; m.built > 0 && i < coarse && i * CM_COARSE < m.built; i++)
	{
		while (CmFirst(c)[cell + 1] <= i * CM_COARSE)
			cell++;
		c->cellAt[i] = cell;
	}
	index->rd_amcache = c;
	return c;
}

/* ---------- build ---------- */
typedef struct CmBuild
{
	Relation	index;
	CmCache    *c;
	float	   *sample;
	int			want,
				have;
	double		seen;			/* usable vectors */
	double		rows;
	int			maxOff;
	uint32	   *map;			/* per heap TID: entry number + 1 */
	Size		mapLen;
	char	   *ent;			/* entries in row order */
	Size		nent,
				capent;
	bool		overflow;
	double	   *r2,
			   *r4,
			   *cnt;
	float	   *x,				/* a row, as stored and rotated */
			   *rx;
	pg_prng_state rng;
	MemoryContext tmp;
} CmBuild;

static void
cm_sample_cb(Relation index, ItemPointer tid, Datum *values, bool *isnull, bool alive, void *arg)
{
	CmBuild    *b = arg;
	int			at;
	MemoryContext old;

	b->rows++;
	b->maxOff = Max(b->maxOff, (int) ItemPointerGetOffsetNumber(tid));
	if (isnull[0])
		return;
	at = b->have < b->want ? b->have : (int) Min(pg_prng_double(&b->rng) * (b->seen + 1), 2e9);
	b->seen++;
	if (at >= b->want)
		return;
	old = MemoryContextSwitchTo(b->tmp);
	if (cm_load(values[0], &b->c->m, b->x))
	{
		cm_rotate(&b->c->m, b->x, b->sample + (Size) at * b->c->m.pad);
		if (at == b->have)
			b->have++;
	}
	MemoryContextSwitchTo(old);
	MemoryContextReset(b->tmp);
}

static void
cm_assign_cb(Relation index, ItemPointer tid, Datum *values, bool *isnull, bool alive, void *arg)
{
	CmBuild    *b = arg;
	CmMeta	   *m = &b->c->m;
	Size		at = (Size) ItemPointerGetBlockNumber(tid) * m->slots + ItemPointerGetOffsetNumber(tid) - 1;
	uint32		e = CM_SKIP;
	MemoryContext old = MemoryContextSwitchTo(b->tmp);

	if (ItemPointerGetOffsetNumber(tid) > m->slots || at >= b->mapLen)
		b->overflow = true;		/* appeared after the first pass */
	else
	{
		if (!isnull[0] && cm_load(values[0], m, b->x))
		{
			float		d;
			int			cell;
			CmEntry    *n;

			cm_rotate(m, b->x, b->rx);
			cell = cm_nearest(b->c, b->rx, &d);
			if (b->nent == b->capent)
				b->ent = repalloc_huge(b->ent, (b->capent *= 2) * m->entrySize);
			n = (CmEntry *) (b->ent + b->nent * m->entrySize);
			n->slot = at;
			n->cell = cell;
			cm_encode(m, b->rx, CmCentroid(b->c, cell), n);
			e = ++b->nent;
			b->cnt[cell]++;
			b->r2[cell] += d;
			b->r4[cell] += (double) d * d;
		}
		b->map[at] = e;
	}
	MemoryContextSwitchTo(old);
	MemoryContextReset(b->tmp);
}

static void
cm_kmeans(CmBuild *b, int *assign)
{
	CmCache    *c = b->c;
	int			C = c->m.cells,
				D = c->m.pad;
	double	   *sum = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(double) * C * D);
	int		   *n = palloc(sizeof(int) * C);
	float		d;

	/* the reservoir is a random sample but not in random order: shuffle the seeds */
	for (int i = 0; i < C; i++)
	{
		int			j = i + pg_prng_uint64_range(&b->rng, 0, b->have - 1 - i);

		for (int k = 0; k < D; k++)
		{
			float		t = b->sample[(Size) i * D + k];

			b->sample[(Size) i * D + k] = b->sample[(Size) j * D + k];
			b->sample[(Size) j * D + k] = t;
		}
		memcpy(CmCentroid(c, i), b->sample + (Size) i * D, sizeof(float) * D);
	}
	for (int it = 0; it < 8; it++)
	{
		c->groups = 0;			/* the centroids have moved */
		memset(sum, 0, sizeof(double) * C * D);
		memset(n, 0, sizeof(int) * C);
		for (int i = 0; i < b->have; i++)
		{
			const float *x = b->sample + (Size) i * D;
			int			a = cm_nearest(c, x, &d);

			if (i % 256 == 0)
				CHECK_FOR_INTERRUPTS();
			n[a]++;
			for (int k = 0; k < D; k++)
				sum[(Size) a * D + k] += x[k];
		}
		for (int i = 0; i < C; i++)
			if (n[i])
				for (int k = 0; k < D; k++)
					CmCentroid(c, i)[k] = sum[(Size) i * D + k] / n[i];
			else
				memcpy(CmCentroid(c, i), b->sample + (Size) pg_prng_uint64_range(&b->rng, 0, b->have - 1) * D, sizeof(float) * D);
	}
	c->groups = 0;
	for (int i = 0; i < b->have; i++)
		assign[i] = cm_nearest(c, b->sample + (Size) i * D, &d);
	pfree(sum);
	pfree(n);
}

static int
cm_cmp_float(const void *a, const void *b)
{
	float		x = *(const float *) a,
				y = *(const float *) b;

	return x < y ? -1 : x > y;
}

/*
 * Learn, from the data, how often a row beats a cutoff given its cell's score.
 * A normal curve is the textbook choice but overshoots several-fold on
 * embeddings, whose real dimension is far below the stored one.
 */
static void
cm_calibrate(CmBuild *b, const int *assign)
{
	static const int ranks[] = {10, 30, 100, 300, 1000, 4000, 12000, 24000};
	CmCache    *c = b->c;
	int			C = c->m.cells,
				D = c->m.pad,
				ns = Min(b->have, 40000),
				nq = Min(ns, 200);
	double		hit[CM_NTAIL + 1] = {0},
				tot[CM_NTAIL + 1] = {0},
				s = 0,
				prev = 0;
	int			cnt = 0;
	int		   *nc = palloc0(sizeof(int) * C),
			   *h = palloc(sizeof(int) * C);
	float	   *d = palloc(sizeof(float) * ns),
			   *e = palloc(sizeof(float) * ns),
			   *dc = palloc(sizeof(float) * C);

	for (int t = 0; t < 20000; t++)
	{
		int			i = pg_prng_uint64_range(&b->rng, 0, b->have - 1),
					q = pg_prng_uint64_range(&b->rng, 0, b->have - 1);
		const float *x = b->sample + (Size) i * D,
				   *y = b->sample + (Size) q * D,
				   *z = CmCentroid(c, assign[i]);
		double		dot = 0,
					nx = 0,
					ny = 0;

		if (assign[i] == assign[q])
			continue;
		for (int k = 0; k < D; k++)
		{
			double		p = x[k] - z[k],
						o = y[k] - z[k];

			dot += p * o;
			nx += p * p;
			ny += o * o;
		}
		if (nx * ny > 0)
		{
			s += dot * dot / (nx * ny);
			cnt++;
		}
	}
	c->m.sig2 = cnt ? s / cnt : 0.05;
	for (int i = 0; i < ns; i++)
		nc[assign[i]]++;
	for (int t = 0; t < nq; t++)
	{
		int			q = (int) ((int64) t * ns / nq);
		const float *x = b->sample + (Size) q * D;

		CHECK_FOR_INTERRUPTS();
		for (int i = 0; i < ns; i++)
			e[i] = d[i] = cm_l2sq(x, b->sample + (Size) i * D, D);
		for (int i = 0; i < C; i++)
			dc[i] = cm_l2sq(x, CmCentroid(c, i), D);
		qsort(e, ns, sizeof(float), cm_cmp_float);
		for (int r = 0; r < lengthof(ranks); r++)
		{
			float		kd = e[Min(ranks[r], ns - 1)];

			memset(h, 0, sizeof(int) * C);
			for (int i = 0; i < ns; i++)
				if (d[i] < kd && i != q)
					h[assign[i]]++;
			for (int i = 0; i < C; i++)
				if (nc[i])
				{
					double		z = (dc[i] + CmR2(c)[i] - kd) / (sqrt(CmVar(c)[i] + 4.0 * dc[i] * CmR2(c)[i] * c->m.sig2) + 1e-12);
					int			bin = (int) Max(0, Min(CM_NTAIL, floor((z + 4) * 4 + 0.5)));

					hit[bin] += h[i];
					tot[bin] += nc[i];
				}
		}
	}
	for (int i = CM_NTAIL; i >= 0; i--)
	{
		if (tot[i] > 0)
			prev = Max(prev, hit[i] / tot[i]);
		c->m.tailp[i] = prev;
	}
}

static void
cm_meta_init(Relation index, CmMeta *m)
{
	memset(m, 0, sizeof(*m));
	m->magic = CM_MAGIC;
	m->dim = TupleDescAttr(index->rd_att, 0)->atttypmod;
	m->pad = TYPEALIGN(64, m->dim);
	m->cosine = DatumGetInt32(OidFunctionCall0(index_getprocid(index, 1, 1)));
	m->slots = 8;
	m->entrySize = offsetof(CmEntry, bits) + m->pad / 8;
	m->perPage = CM_BYTES / m->entrySize;
}

static void
cm_put_meta(Relation index, const CmMeta *m)
{
	Buffer		buf = ReadBuffer(index, 0);
	GenericXLogState *st = GenericXLogStart(index);

	LockBuffer(buf, BUFFER_LOCK_EXCLUSIVE);
	memcpy(PageGetContents(GenericXLogRegisterBuffer(st, buf, 0)), m, sizeof(*m));
	GenericXLogFinish(st);
	UnlockReleaseBuffer(buf);
}

static IndexBuildResult *
cm_build(Relation heap, Relation index, IndexInfo *info)
{
	IndexBuildResult *res = palloc0(sizeof(*res));
	CmOptions  *opt = (CmOptions *) index->rd_options;
	int			dim = TupleDescAttr(index->rd_att, 0)->atttypmod;
	int			C = opt ? opt->cells : 0;
	double		est = RelationGetNumberOfBlocks(heap);
	CmBuild		b = {0};
	CmMeta	   *m;

	if (dim < 1)
		ereport(ERROR, (errmsg("column does not have dimensions"), errhint("Declare it as vector(n).")));
	if (RelationGetNumberOfBlocks(index) != 0)
		elog(ERROR, "index \"%s\" already contains data", RelationGetRelationName(index));
	if (C == 0)
	{
		BlockNumber pages;
		double		allvis;

		table_relation_estimate_size(heap, NULL, &pages, &est, &allvis);
		C = (int) Max(1, Min(CM_MAX_CELLS, 2 * sqrt(Max(est, 1))));
	}
	b.index = index;
	b.c = MemoryContextAllocExtended(CurrentMemoryContext, offsetof(CmCache, data) + sizeof(float) * CM_DATA_FLOATS(C, TYPEALIGN(64, dim)), MCXT_ALLOC_HUGE | MCXT_ALLOC_ZERO);
	m = &b.c->m;
	cm_meta_init(index, m);
	b.want = Max(C * 32, 10000);
	b.sample = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(float) * (Size) b.want * m->pad);
	b.x = palloc(sizeof(float) * dim);
	b.rx = palloc(sizeof(float) * m->pad);
	b.tmp = AllocSetContextCreate(CurrentMemoryContext, "cellmap build", ALLOCSET_DEFAULT_SIZES);
	pg_prng_seed(&b.rng, 42);
	table_index_build_scan(heap, index, info, true, true, cm_sample_cb, &b, NULL);

	m->cells = C = Min(C, b.have);
	cm_group_space(b.c, palloc(CM_GROUP_BYTES(C)), C);
	/* leave room for blocks to gain line pointers later */
	m->slots = Min(MaxHeapTuplesPerPage, Max(8, b.maxOff * 125 / RelationGetFillFactor(heap, HEAP_DEFAULT_FILLFACTOR) + 1));
	cm_append(index, MAIN_FORKNUM, m, sizeof(CmMeta));
	if (C > 0)
	{
		double		blocks = RelationGetNumberOfBlocks(heap);
		int		   *assign = palloc(sizeof(int) * b.have);
		uint32	   *to,
				   *at = palloc0(sizeof(uint32) * (C + 1));
		char	   *out;
		int			fill = 0;

		if (blocks * m->slots >= CM_SKIP)
			ereport(ERROR, (errcode(ERRCODE_PROGRAM_LIMIT_EXCEEDED), errmsg("table is too large for a cellmap index")));
		b.r2 = palloc0(sizeof(double) * C);
		b.r4 = palloc0(sizeof(double) * C);
		b.cnt = palloc0(sizeof(double) * C);
		cm_kmeans(&b, assign);
		b.mapLen = TYPEALIGN(CM_PER_PAGE, (Size) blocks * m->slots);
		b.map = MemoryContextAllocExtended(CurrentMemoryContext, sizeof(uint32) * b.mapLen, MCXT_ALLOC_HUGE | MCXT_ALLOC_ZERO);
		b.capent = (Size) Max(b.seen, 16);
		b.ent = MemoryContextAllocHuge(CurrentMemoryContext, b.capent * m->entrySize);
		table_index_build_scan(heap, index, info, true, true, cm_assign_cb, &b, NULL);
		for (int i = 0; i < C; i++)
		{
			double		n = Max(b.cnt[i], 1);

			CmFirst(b.c)[i + 1] = CmFirst(b.c)[i] + (uint32) b.cnt[i];
			CmR2(b.c)[i] = b.r2[i] / n;
			CmVar(b.c)[i] = Max(0, b.r4[i] / n - (b.r2[i] / n) * (b.r2[i] / n));
		}
		cm_calibrate(&b, assign);
		cm_append_all(index, (char *) b.c->data, sizeof(float) * CM_DATA_FLOATS(C, m->pad));

		/* group the entries by cell, keeping row order inside a cell */
		m->entryStart = RelationGetNumberOfBlocks(index);
		m->built = m->total = b.nent;
		m->overflow = b.overflow;
		to = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(uint32) * Max(b.nent, 1));	/* new place -> old place */
		memcpy(at, CmFirst(b.c), sizeof(uint32) * (C + 1));
		for (Size i = 0; i < b.nent; i++)
			to[at[((CmEntry *) (b.ent + i * m->entrySize))->cell]++] = i;
		out = palloc0(CM_BYTES);
		for (Size i = 0; i < b.nent; i++)
		{
			CmEntry    *e = (CmEntry *) (b.ent + (Size) to[i] * m->entrySize);

			b.map[e->slot] = i + 1;
			memcpy(out + (Size) fill++ * m->entrySize, e, m->entrySize);
			if (fill == m->perPage || i == b.nent - 1)
			{
				CHECK_FOR_INTERRUPTS();
				cm_append(index, MAIN_FORKNUM, out, (Size) fill * m->entrySize);
				fill = 0;
			}
		}
		m->map[0].start = RelationGetNumberOfBlocks(index);
		m->map[0].pages = b.mapLen / CM_PER_PAGE;
		cm_append_all(index, (char *) b.map, sizeof(uint32) * b.mapLen);
		cm_put_meta(index, m);
	}
	res->heap_tuples = res->index_tuples = b.rows;
	return res;
}

static void
cm_buildempty(Relation index)
{
	CmMeta		m;

	cm_meta_init(index, &m);
	cm_append(index, INIT_FORKNUM, &m, sizeof(m));
}

/* ---------- insert: find the cell, append one entry, point the map at it ---------- */

/* Block of page n of the map or the tail, adding a run of zeroed pages if needed. Caller holds the metadata page. */
static BlockNumber
cm_run_extend(Relation index, CmRun *run, uint32 n)
{
	uint32		have = 0,
				add;
	int			i = 0;
	BlockNumber b = cm_run_block(run, n);

	if (b != InvalidBlockNumber)
		return b;
	for (; i < CM_RUNS && run[i].pages; i++)
		have += run[i].pages;
	if (i == CM_RUNS)
		return InvalidBlockNumber;
	add = Max(n + 1 - have, Max(8, have / 8));
	run[i].start = RelationGetNumberOfBlocks(index);
	for (uint32 p = 0; p < add; p++)
		cm_append(index, MAIN_FORKNUM, "", 0);
	run[i].pages = add;
	return run[i].start + n - have;
}

static bool
cm_insert(Relation index, Datum *values, bool *isnull, ItemPointer tid, Relation heap,
		  IndexUniqueCheck unique, bool unchanged, IndexInfo *info)
{
	CmCache    *c = cm_cache(index);
	CmMeta	   *shared,
				m;
	int			off = ItemPointerGetOffsetNumber(tid);
	uint64		at = (uint64) ItemPointerGetBlockNumber(tid) * c->m.slots + off - 1;
	CmEntry    *e = NULL;
	Buffer		mb,
				pb = InvalidBuffer,
				tb = InvalidBuffer;
	BlockNumber pblk = InvalidBlockNumber,
				tblk = InvalidBlockNumber;
	uint32		old = CM_UNKNOWN;
	bool		same = false;

	if (c->m.cells == 0)
		return false;			/* "unknown", so always scored */
	if (!isnull[0])
	{
		float	   *x = palloc(sizeof(float) * c->m.dim),
				   *rx = palloc(sizeof(float) * c->m.pad);
		float		d;

		if (cm_load(values[0], &c->m, x))
		{
			e = palloc0(c->m.entrySize);
			cm_rotate(&c->m, x, rx);
			e->slot = at;
			e->cell = cm_nearest(c, rx, &d);
			cm_encode(&c->m, rx, CmCentroid(c, e->cell), e);
		}
		pfree(x);
		pfree(rx);
	}

	mb = ReadBuffer(index, 0);
	LockBuffer(mb, BUFFER_LOCK_EXCLUSIVE);	/* one insert at a time from here on */
	shared = (CmMeta *) PageGetContents(BufferGetPage(mb));
	m = *shared;
	if (off <= m.slots && at < CM_SKIP - 1 && m.total < CM_SKIP - 1)
		pblk = cm_run_extend(index, m.map, at / CM_PER_PAGE);
	if (pblk != InvalidBlockNumber)
	{
		pb = ReadBuffer(index, pblk);
		LockBuffer(pb, BUFFER_LOCK_EXCLUSIVE);
		old = ((uint32 *) PageGetContents(BufferGetPage(pb)))[at % CM_PER_PAGE];
		if (e == NULL)
			same = old == CM_SKIP;
		else if (old != CM_UNKNOWN && old != CM_SKIP)
		{
			/* CREATE INDEX CONCURRENTLY offers every row twice */
			Buffer		ob = ReadBuffer(index, cm_entry_block(&m, old - 1));

			same = memcmp(CmEntryAt(&m, BufferGetPage(ob), old - 1), e, m.entrySize) == 0;
			ReleaseBuffer(ob);
		}
		if (!same && e != NULL)
			tblk = cm_run_extend(index, m.tail, (m.total - m.built) / m.perPage);
	}
	if (!same)
	{
		GenericXLogState *st;
		bool		lost = pblk == InvalidBlockNumber || (e != NULL && tblk == InvalidBlockNumber);

		if (tblk != InvalidBlockNumber)
		{
			tb = ReadBuffer(index, tblk);
			LockBuffer(tb, BUFFER_LOCK_EXCLUSIVE);
		}
		st = GenericXLogStart(index);
		if (pblk != InvalidBlockNumber)
			((uint32 *) PageGetContents(GenericXLogRegisterBuffer(st, pb, 0)))[at % CM_PER_PAGE] =
				lost ? CM_UNKNOWN : e == NULL ? CM_SKIP : m.total + 1;
		if (tblk != InvalidBlockNumber)
		{
			memcpy(CmEntryAt(&m, GenericXLogRegisterBuffer(st, tb, 0), m.total), e, m.entrySize);
			m.total++;
		}
		m.overflow |= lost;
		memcpy(PageGetContents(GenericXLogRegisterBuffer(st, mb, 0)), &m, sizeof(m));
		GenericXLogFinish(st);
		if (BufferIsValid(tb))
			UnlockReleaseBuffer(tb);
	}
	if (BufferIsValid(pb))
		UnlockReleaseBuffer(pb);
	UnlockReleaseBuffer(mb);
	return false;
}

/*
 * Vacuum has nothing to do. A dead row's entry leads to a TID the heap no longer
 * shows; and the insert that reuses the TID points the map at a new entry, which
 * retires the old one. The same reasoning makes CREATE INDEX CONCURRENTLY
 * safe: reporting no TIDs makes it re-insert every row, which is idempotent.
 */
static IndexBulkDeleteResult *
cm_bulkdelete(IndexVacuumInfo *info, IndexBulkDeleteResult *stats, IndexBulkDeleteCallback cb, void *state)
{
	return stats ? stats : palloc0(sizeof(IndexBulkDeleteResult));
}

static IndexBulkDeleteResult *
cm_vacuumcleanup(IndexVacuumInfo *info, IndexBulkDeleteResult *stats)
{
	if (info->analyze_only)
		return stats;
	if (!stats)
		stats = palloc0(sizeof(IndexBulkDeleteResult));
	stats->num_pages = RelationGetNumberOfBlocks(info->index);
	stats->num_index_tuples = info->num_heap_tuples;
	stats->estimated_count = info->estimated_count;
	return stats;
}

/* Never used as a plain index scan: only through the custom scan. */
static void
cm_cost(struct PlannerInfo *root, struct IndexPath *path, double loops, Cost *startup, Cost *total,
		Selectivity *sel, double *corr, double *pages)
{
	*startup = *total = 1.0e10;
	*sel = 1;
	*corr = 0;
	*pages = 1;
}

static bytea *
cm_options(Datum reloptions, bool validate)
{
	static const relopt_parse_elt tab[] = {{"cells", RELOPT_TYPE_INT, offsetof(CmOptions, cells)}};

	return (bytea *) build_reloptions(reloptions, validate, cm_relopt_kind, sizeof(CmOptions), tab, lengthof(tab));
}

static bool cm_validate(Oid opclass) { return true; }
static IndexScanDesc
cm_beginscan(Relation index, int nkeys, int norderbys)
{
	return RelationGetIndexScan(index, nkeys, norderbys);
}
static void cm_rescan(IndexScanDesc s, ScanKey k, int n, ScanKey o, int m) {}
static void cm_endscan(IndexScanDesc s) {}

Datum
cellmap_handler(PG_FUNCTION_ARGS)
{
	IndexAmRoutine *am = makeNode(IndexAmRoutine);

	am->amstrategies = 0;
	am->amsupport = 1;
	am->amcanorderbyop = true;
	am->amstorage = false;
	am->amkeytype = InvalidOid;
	am->amparallelvacuumoptions = VACUUM_OPTION_NO_PARALLEL;
	am->ambuild = cm_build;
	am->ambuildempty = cm_buildempty;
	am->aminsert = cm_insert;
	am->ambulkdelete = cm_bulkdelete;
	am->amvacuumcleanup = cm_vacuumcleanup;
	am->amcostestimate = cm_cost;
	am->amoptions = cm_options;
	am->amvalidate = cm_validate;
	am->ambeginscan = cm_beginscan;
	am->amrescan = cm_rescan;
	am->amendscan = cm_endscan;
	PG_RETURN_POINTER(am);
}
