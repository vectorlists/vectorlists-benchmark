#ifndef CELLMAP_H
#define CELLMAP_H
#include "postgres.h"
#include <math.h>
#ifdef __AVX512VPOPCNTDQ__
#include <immintrin.h>
#endif
#include "access/genam.h"
#include "access/generic_xlog.h"
#include "fmgr.h"
#include "storage/bufmgr.h"
#include "utils/rel.h"

/*
 * On disk:  page 0      metadata; the only page that changes size-related facts later
 *           centroids   rotated, plus per-cell statistics (written once at build)
 *           entries     one CmEntry per row, grouped by cell (written once at build)
 *           map runs    one uint32 per possible heap TID: its entry number + 1
 *           tail runs   entries of rows added since the build, in arrival order
 *
 * All of it is a hint. A wrong or missing entry can cost time or recall, never a wrong
 * row: every row is re-read from the heap under the query's snapshot and re-checked
 * against the full WHERE clause. An entry is live only while the map points back at it, so
 * deletes and reused TIDs need no clean-up.
 */
#define CM_MAGIC 0xCE11B002
#define CM_MAX_CELLS 60000
#define CM_UNKNOWN 0			/* no entry: always score the row. Zeroed pages mean this */
#define CM_SKIP 0xFFFFFFFF		/* NULL (or zero, for cosine) vector: no distance exists */
#define CM_NTAIL 48				/* bins of the measured tail, z from -4 to 8 */
#define CM_BYTES ((int) (BLCKSZ - MAXALIGN(SizeOfPageHeaderData)))
#define CM_PER_PAGE (CM_BYTES / (int) sizeof(uint32))
#define CM_FLOATS (CM_BYTES / (int) sizeof(float))

typedef struct CmVector			/* pgvector's vector, on disk */
{
	int32		vl_len_;
	int16		dim;
	int16		unused;
	float		x[FLEXIBLE_ARRAY_MEMBER];
} CmVector;

#define CM_RUNS 48				/* each run is an eighth of what exists, so this is never the limit */
typedef struct CmRun			/* consecutive pages */
{
	BlockNumber start;
	BlockNumber pages;
} CmRun;

typedef struct CmMeta
{
	uint32		magic;
	int32		dim;
	int32		pad;			/* dim rounded up to 64: length of rotated vectors and of codes */
	int32		cells;			/* 0: built on an empty table, every row is "unknown" */
	int32		cosine;
	int32		slots;			/* map entries kept per heap block */
	int32		entrySize;
	int32		perPage;		/* entries on a page */
	BlockNumber entryStart;
	uint32		built;			/* entries grouped by cell; the tail continues the numbering */
	uint32		total;			/* built + tail */
	bool		overflow;		/* some row has no map slot: only the filter's index can find it */
	CmRun		map[CM_RUNS];
	CmRun		tail[CM_RUNS];
	float		sig2;			/* spread of the angle between row and query, seen from a centroid */
	float		tailp[CM_NTAIL + 1];
} CmMeta;

typedef struct CmEntry
{
	uint32		slot;			/* heap block * slots + offset - 1 */
	uint16		cell;
	uint16		ones;			/* bits set */
	float		r2;				/* squared distance to the centroid */
	float		g;
	uint64		bits[FLEXIBLE_ARRAY_MEMBER];
} CmEntry;

typedef struct CmCodeQuery
{
	float		lo,
				step,
				sum,
				err;
	float		dc2;
	uint64	   *plane[4];
	float	   *r;
	uint8	   *u;
} CmCodeQuery;

typedef struct CmCache			/* one chunk in rd_amcache: the parts a build fixes for good */
{
	CmMeta		m;				/* total, overflow and the runs may be out of date: see cm_meta() */
	uint16	   *cellAt;			/* cell of every CM_COARSE-th built entry */
	int			groups;			/* nearby centroids, to find the nearest without trying all. 0: not made yet */
	uint16	   *leader,			/* a centroid standing for each group */
			   *gfirst,			/* first member of each group; [groups] = cells */
			   *member;
	float		data[FLEXIBLE_ARRAY_MEMBER];	/* cells*pad centroids, then the per-cell arrays below */
} CmCache;
#define CM_COARSE 32
#define CmCentroid(c, i) ((c)->data + (Size) (i) * (c)->m.pad)
#define CmR2(c) ((c)->data + (Size) (c)->m.cells * (c)->m.pad)
#define CmVar(c) (CmR2(c) + (c)->m.cells)
#define CmFirst(c) ((uint32 *) (CmVar(c) + (c)->m.cells))	/* first entry of each cell; [cells] = built */
#define CM_STATS 3				/* the three per-cell arrays above */
#define CM_GROUP_BYTES(cells) (sizeof(uint16) * (3 * (Size) (cells) + 4))
#define CM_DATA_FLOATS(cells, pad) ((Size) (cells) * ((pad) + CM_STATS) + 1)

static inline float
cm_l2sq(const float *a, const float *b, int dim)
{
	float		s = 0;

	for (int i = 0; i < dim; i++)
	{
		float		t = a[i] - b[i];

		s += t * t;
	}
	return s;
}

/* Block of page n of a list of runs, or InvalidBlockNumber past its end */
static inline BlockNumber
cm_run_block(const CmRun *r, uint32 n)
{
	for (int i = 0; i < CM_RUNS && r[i].pages; i++)
	{
		if (n < r[i].pages)
			return r[i].start + n;
		n -= r[i].pages;
	}
	return InvalidBlockNumber;
}

static inline BlockNumber
cm_entry_block(const CmMeta *m, uint32 e)
{
	return e < m->built ? m->entryStart + e / m->perPage : cm_run_block(m->tail, (e - m->built) / m->perPage);
}
#define CmEntryAt(m, page, e) ((CmEntry *) ((char *) PageGetContents(page) + \
	(((e) < (m)->built ? (e) : (e) - (m)->built) % (m)->perPage) * (Size) (m)->entrySize))

static inline uint32
cm_cell_of(const CmCache *c, uint32 e)
{
	uint32		i = c->cellAt[e / CM_COARSE];

	while (CmFirst(c)[i + 1] <= e)
		i++;
	return i;
}

/* sum over the bits of x of the 4-bit query values under them */
static inline int
cm_code_dot(const uint64 *x, uint64 *const *plane, int W)
{
#ifdef __AVX512VPOPCNTDQ__
	__m512i		s = _mm512_setzero_si512();

	for (int w = 0; w < W; w += 8)
	{
		__mmask8	k = W - w >= 8 ? 0xFF : (1 << (W - w)) - 1;
		__m512i		v = _mm512_maskz_loadu_epi64(k, x + w);

#define CM_PLANE(b) _mm512_popcnt_epi64(_mm512_and_si512(v, _mm512_maskz_loadu_epi64(k, plane[b] + w)))
		s = _mm512_add_epi64(s, _mm512_add_epi64(
				_mm512_add_epi64(CM_PLANE(0), _mm512_slli_epi64(CM_PLANE(1), 1)),
				_mm512_add_epi64(_mm512_slli_epi64(CM_PLANE(2), 2), _mm512_slli_epi64(CM_PLANE(3), 3))));
#undef CM_PLANE
	}
	return (int) _mm512_reduce_add_epi64(s);
#else
	int			a = 0;

	for (int w = 0; w < W; w++)
		a += __builtin_popcountll(x[w] & plane[0][w]) + 2 * __builtin_popcountll(x[w] & plane[1][w]) +
			4 * __builtin_popcountll(x[w] & plane[2][w]) + 8 * __builtin_popcountll(x[w] & plane[3][w]);
	return a;
#endif
}

/* Is this row very unlikely to be nearer than cut?  Same test as low >= cut below, without the root */
static inline bool
cm_code_far(const CmMeta *m, const CmCodeQuery *p, const CmEntry *e, float cut)
{
	float		dot = 2 * (p->step * cm_code_dot(e->bits, p->plane, m->pad / 64) + p->lo * e->ones) - p->sum;
	float		d = e->r2 + p->dc2 - e->g * dot - cut;

	return d >= 0 && d * d >= 4 * p->err * p->err * (e->g * e->g * m->pad * 0.25f - e->r2);
}

/* Estimated squared distance, and a value it is very unlikely to be below */
static inline void
cm_code_dist(const CmMeta *m, const CmCodeQuery *p, const CmEntry *e, float *est, float *low)
{
	float		dot = 2 * (p->step * cm_code_dot(e->bits, p->plane, m->pad / 64) + p->lo * e->ones) - p->sum;

	*est = e->r2 + p->dc2 - e->g * dot;
	/* spread of the part of the row its signs do not describe: |o| sqrt(1/<code,o>^2 - 1) */
	*low = *est - 2 * p->err * sqrtf(Max(0.0f, e->g * e->g * m->pad * 0.25f - e->r2));
}

extern CmCache *cm_cache(Relation index);
extern void cm_meta(Relation index, CmMeta *m);
extern void cm_rotate(const CmMeta *m, const float *in, float *out);
extern void cm_encode(const CmMeta *m, const float *x, const float *cent, CmEntry *e);
extern void cm_code_query(const CmMeta *m, const float *q, const float *cent, double dc2, double eps, CmCodeQuery *p);

extern bool cm_load(Datum v, const CmMeta *m, float *out);
extern double cm_tail(const CmMeta *m, double z);
extern void cm_scan_init(void);
#endif
