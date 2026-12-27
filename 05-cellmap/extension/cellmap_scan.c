/*
 * The query path, for  [WHERE <anything>] ORDER BY embedding <-> q LIMIT k.  Cells are visited nearest first, the
 * one-bit codes rule most rows out unread, and the search stops once the rows still unseen are expected to hold
 * fewer than (1 - target_recall) * k better answers. The filter is applied in one of two places:
 *
 *   early: Postgres's own index scan lists the allowed rows (any index, any AND/OR), the map turns the list into an
 *          exact count per cell, and only allowed rows are looked at. Costs a fixed amount per allowed row.
 *   late:  look at every row of the nearest cells and test the WHERE clause on the few that are read. Costs nothing
 *          up front, but is hopeless when the allowed rows are elsewhere.
 *
 * Nobody can tell from the filter alone which is better, so don't guess: search late until it has cost about as
 * much as listing would, and only then list. That is never much worse than twice the better choice.
 * Few allowed rows: list and score them all. No usable filter index: late, to the end if need be.
 * A consumer that wants more than k rows gets the rest scored, so an answer is never short while allowed rows remain.
 */
#include "cellmap.h"
#include <math.h>
#include "access/amapi.h"
#include "access/relscan.h"
#include "access/tableam.h"
#include "access/visibilitymap.h"
#include "catalog/pg_am_d.h"
#include "catalog/pg_amop.h"
#include "commands/defrem.h"
#include "commands/explain.h"
#include "executor/executor.h"
#include "miscadmin.h"
#include "nodes/extensible.h"
#include "nodes/makefuncs.h"
#include "nodes/nodeFuncs.h"
#include "nodes/tidbitmap.h"
#include "access/heapam.h"
#include "portability/instr_time.h"
#include "optimizer/cost.h"
#include "optimizer/optimizer.h"
#include "optimizer/pathnode.h"
#include "optimizer/paths.h"
#include "optimizer/restrictinfo.h"
#include "utils/guc.h"
#include "utils/lsyscache.h"
#include "utils/memutils.h"
#include "utils/spccache.h"
#include "utils/syscache.h"

#if PG_VERSION_NUM < 160000 || PG_VERSION_NUM >= 180000
#error "cellmap 0.1 supports PostgreSQL 16 and 17"
#endif

#define CM_AHEAD 12				/* entries to load ahead of the one being compared */

static bool cm_enable = true;
static bool cm_prefer = true;
static double cm_target = 0.99;
static double cm_max_sel = 1;
static int	cm_exact_rows = 1000;
static bool cm_codes = true;
static double cm_eps = 1.9;
static double cm_list_cost = 0.01;
static int	cm_mode = 0;		/* 0 auto, 1 early, 2 late */
static const struct config_enum_entry cm_modes[] = {{"auto", 0, false}, {"early", 1, false}, {"late", 2, false}, {NULL, 0, false}};
static set_rel_pathlist_hook_type prev_hook = NULL;

/* ---------- planner ---------- */
static Plan *cm_plan(PlannerInfo *root, RelOptInfo *rel, CustomPath *path, List *tlist, List *clauses, List *plans);
static Node *cm_create_state(CustomScan *cs);
static const CustomPathMethods cm_path_methods = {.CustomName = "CellMapScan", .PlanCustomPath = cm_plan};
static const CustomScanMethods cm_scan_methods = {.CustomName = "CellMapScan", .CreateCustomScanState = cm_create_state};

/* If the query orders by <column> <op> <something constant for this scan>, return that something */
static Expr *
cm_match_order(PlannerInfo *root, RelOptInfo *rel, IndexOptInfo *idx)
{
	PathKey    *pk;
	ListCell   *lc;

	if (list_length(root->query_pathkeys) != 1)
		return NULL;
	pk = linitial(root->query_pathkeys);
	if (pk->pk_strategy != BTLessStrategyNumber || pk->pk_nulls_first)
		return NULL;
	foreach(lc, pk->pk_eclass->ec_members)
	{
		EquivalenceMember *em = lfirst(lc);
		OpExpr	   *op = (OpExpr *) em->em_expr;

		if (em->em_is_const || !IsA(op, OpExpr) || list_length(op->args) != 2 ||
			!SearchSysCacheExists3(AMOPOPID, ObjectIdGetDatum(op->opno), CharGetDatum(AMOP_ORDER), ObjectIdGetDatum(idx->opfamily[0])))
			continue;
		for (int side = 0; side < 2; side++)	/* both operators are symmetric */
		{
			Node	   *col = list_nth(op->args, side),
					   *val = list_nth(op->args, 1 - side);

			if (match_index_to_operand(col, 0, idx) && !contain_var_clause(val) &&
				!contain_volatile_functions(val))
				return (Expr *) val;
		}
	}
	return NULL;
}

/*
 * The cheapest bitmap plan for this table's WHERE clause. The core planner builds
 * one but may already have thrown it away as dominated, so ask for it again
 * with plain index scans discouraged.
 */
static BitmapHeapPath *
cm_bitmap_path(PlannerInfo *root, RelOptInfo *rel)
{
	List	   *paths = rel->pathlist,
			   *partial = rel->partial_pathlist,
			   *ppi = rel->ppilist;
	bool		par = rel->consider_parallel,
				is = enable_indexscan,
				ios = enable_indexonlyscan,
				bs = enable_bitmapscan;
	BitmapHeapPath *best = NULL;
	ListCell   *lc;

	rel->pathlist = rel->partial_pathlist = NIL;
	rel->consider_parallel = false;
	enable_indexscan = enable_indexonlyscan = false;
	enable_bitmapscan = true;
	PG_TRY();
	{
		create_index_paths(root, rel);
	}
	PG_FINALLY();
	{
		enable_indexscan = is;
		enable_indexonlyscan = ios;
		enable_bitmapscan = bs;
	}
	PG_END_TRY();
	foreach(lc, rel->pathlist)
	{
		Path	   *p = lfirst(lc);

		if (IsA(p, BitmapHeapPath) && p->param_info == NULL && (!best || p->total_cost < best->path.total_cost))
			best = (BitmapHeapPath *) p;
	}
	rel->pathlist = paths;
	rel->partial_pathlist = partial;
	rel->ppilist = ppi;
	rel->consider_parallel = par;
	return best;
}

/* Rows expected to be read when m are allowed: all if few, else few, because the codes rule out the rest */
static double
cm_rows_scored(double m)
{
	return m <= cm_exact_rows ? m : cm_codes ? 300 : Min(m, cm_exact_rows + 10 * sqrt(m) + 0.02 * m);
}

/*
 * For a AND b, core intersects two bitmaps. That is right when every match will
 * be read from the heap, but we read only a few. If one condition is much
 * more selective, use its index alone and check the other on the rows
 * scored; the per-cell counts are then upper bounds, and the stop
 * rule's self-correction absorbs the difference.
 */
static BitmapHeapPath *
cm_simplify_and(PlannerInfo *root, RelOptInfo *rel, BitmapHeapPath *bhp, double row_cost)
{
	Cost		cost,
				best;
	Selectivity sel,
				all;
	Path	   *pick = NULL;
	ListCell   *lc;
	double		m;

	if (!IsA(bhp->bitmapqual, BitmapAndPath))
		return bhp;
	cost_bitmap_tree_node(bhp->bitmapqual, &cost, &all);
	m = Max(1, all * rel->tuples);
	/* intersecting also means hashing and sorting pages, which core does not charge for */
	best = cost * 2 + cm_rows_scored(m) * row_cost;
	foreach(lc, ((BitmapAndPath *) bhp->bitmapqual)->bitmapquals)
	{
		Path	   *one = lfirst(lc);
		double		rows;

		cost_bitmap_tree_node(one, &cost, &sel);
		rows = Min(sel * rel->tuples, cm_rows_scored(m) * sel / Max(all, 1e-9));
		if (cost + rows * row_cost < best)
		{
			best = cost + rows * row_cost;
			pick = one;
		}
	}
	return pick ? create_bitmap_heap_path(root, rel, pick, NULL, 1.0, 0) : bhp;
}

static void
cm_pathlist(PlannerInfo *root, RelOptInfo *rel, Index rti, RangeTblEntry *rte)
{
	static Oid	am = InvalidOid;
	ListCell   *lc;

	if (prev_hook)
		prev_hook(root, rel, rti, rte);
	if (!cm_enable || rel->reloptkind != RELOPT_BASEREL || rte->rtekind != RTE_RELATION ||
		(rte->relkind != RELKIND_RELATION && rte->relkind != RELKIND_MATVIEW) || rte->tablesample || rte->inh ||
		root->limit_tuples <= 0 || root->limit_tuples > 10000 ||
		root->query_pathkeys == NIL || root->parse->commandType != CMD_SELECT ||
		bms_membership(root->all_baserels) != BMS_SINGLETON || !bms_is_empty(rel->lateral_relids))
		return;
	am = get_am_oid("cellmap", true);
	if (!OidIsValid(am))
		return;
	foreach(lc, rel->indexlist)
	{
		IndexOptInfo *idx = lfirst(lc);
		Expr	   *query;
		BitmapHeapPath *bhp = NULL;
		CustomPath *cp;
		Cost		bcost = 0;
		Selectivity bsel = 1;
		Cost		heap;
		ListCell   *l3;
		bool		filtered = rel->baserestrictinfo != NIL,
					ordered = false;
		double		m = rel->tuples,
					fetch = cm_rows_scored(rel->tuples),
					row_cost,
					spc_random,
					spc_seq;

		if (idx->relam != am || (idx->indpred != NIL && !idx->predOK) || idx->indexkeys[0] == 0 ||
			!(query = cm_match_order(root, rel, idx)))
			continue;
		foreach(l3, rel->pathlist)
			ordered |= IsA(lfirst(l3), IndexPath) && ((IndexPath *) lfirst(l3))->indexorderbys != NIL;
		/* with no filter a graph index is the faster choice, if there is one */
		if (!filtered && ordered && cm_mode != 2)
			return;
		get_tablespace_page_costs(rel->reltablespace, &spc_random, &spc_seq);
		/* half: rows of one cell are read in physical order, and many share a page */
		row_cost = spc_random * 0.5 + cpu_tuple_cost + rel->baserestrictcost.per_tuple + cpu_operator_cost;
		if (filtered && (bhp = cm_bitmap_path(root, rel)) != NULL)
		{
			Selectivity one;

			cost_bitmap_tree_node(bhp->bitmapqual, &bcost, &bsel);
			fetch = cm_rows_scored(Max(1, bsel * rel->tuples));
			bhp = cm_simplify_and(root, rel, bhp, row_cost);
			cost_bitmap_tree_node(bhp->bitmapqual, &bcost, &one);
			m = Max(1, one * rel->tuples);
			fetch = Min(m, fetch * one / Max(bsel, 1e-9));
		}
		else if (filtered)
		{
			/* every row read may fail the filter */
			bsel = Max(rel->rows, 1) / Max(rel->tuples, 1);
			fetch = Min(rel->tuples, fetch + root->limit_tuples / bsel);
		}
		heap = fetch * row_cost;

		/*
		 * We read a subset of the rows an exact plan reads through the same
		 * index, so never charge more per row than the planner charges that
		 * plan. It often assumes, wrongly, that the rows lie next to each other.
		 */
		if (bhp)
			foreach(l3, rel->pathlist)
			{
				Path	   *p = lfirst(l3);

				if (p->param_info == NULL && p->total_cost > bcost &&
					(IsA(p, BitmapHeapPath) || (IsA(p, IndexPath) && ((IndexPath *) p)->indexorderbys == NIL)))
					heap = Min(heap, (p->total_cost - bcost) * Min(1, fetch / m));
			}

		cp = makeNode(CustomPath);
		cp->path.pathtype = T_CustomScan;
		cp->path.parent = rel;
		cp->path.pathtarget = rel->reltarget;
		cp->path.rows = rel->rows;
		cp->path.startup_cost = bcost + ((bhp ? m : 0) + 2000) * cpu_operator_cost + heap;
		cp->path.total_cost = cp->path.startup_cost + rel->rows * cpu_tuple_cost;
		cp->path.pathkeys = root->query_pathkeys;
		cp->flags = CUSTOMPATH_SUPPORT_PROJECTION;
		cp->custom_paths = bhp ? list_make1(bhp) : NIL;
		cp->custom_private = list_make4(makeInteger(idx->indexoid), query, makeInteger((int) root->limit_tuples),
									   makeInteger((int) Min(m, 2e9)));
		cp->methods = &cm_path_methods;

		/*
		 * An ordered vector-index scan under a filter is priced as if its answer
		 * were as good as ours. It is not, so don't let the two compete on price.
		 */
		if (cm_prefer && filtered && bsel <= cm_max_sel)
		{
			ListCell   *l2;
			List	   *keep = NIL;

			foreach(l2, rel->pathlist)
			{
				IndexPath  *ip = lfirst(l2);

				if (!(IsA(ip, IndexPath) && ip->indexorderbys != NIL))
					keep = lappend(keep, ip);
			}
			rel->pathlist = keep;
		}
		add_path(rel, (Path *) cp);
		return;
	}
}

static Plan *
cm_plan(PlannerInfo *root, RelOptInfo *rel, CustomPath *path, List *tlist, List *clauses, List *plans)
{
	CustomScan *cs = makeNode(CustomScan);

	cs->scan.plan.targetlist = tlist;
	cs->scan.plan.qual = extract_actual_clauses(clauses, false);
	cs->scan.scanrelid = rel->relid;
	cs->flags = path->flags;
	/* only the part that produces the bitmap is wanted, not the heap scan above it */
	cs->custom_plans = plans ? list_make1(outerPlan((Plan *) linitial(plans))) : NIL;
	cs->custom_exprs = list_make1(lsecond(path->custom_private));
	cs->custom_private = list_make3(linitial(path->custom_private), lthird(path->custom_private), lfourth(path->custom_private));
	cs->methods = &cm_scan_methods;
	return (Plan *) cs;
}

/* ---------- executor ---------- */
typedef struct CmHit
{
	double		d;
	ItemPointerData tid;
} CmHit;
typedef struct CmCell
{
	double		d;				/* query to centroid, squared */
	double		inv;			/* 1 / spread of this cell's score */
	int			cell;			/* -1: rows with no entry */
	int			at,
				n;				/* early: its allowed rows. late: its rows added since the build */
	int			rows;			/* all rows this visit looks at */
} CmCell;
typedef struct CmCand
{
	float		est,
				low;
	uint32		entry;
	uint32		slot;
} CmCand;

typedef struct CmState
{
	CustomScanState css;
	Relation	index;
	ExprState  *query;
	AttrNumber	attno;
	int			k;
	double		mlist;			/* rows the filter's index is expected to list */
	IndexFetchTableData *fetch;
	MemoryContext ctx;			/* reset on rescan */
	/* search */
	bool		started,
				all,
				late,
				exact;
	CmCache    *c;
	CmMeta		m;				/* fresh */
	float	   *q,
			   *rq,				/* rotated */
			   *x;
	CmCodeQuery cq;
	float	   *dc;				/* query to every centroid */
	uint32	   *ids;			/* entries, grouped by cell */
	ItemPointerData *loose;		/* rows with no entry */
	int			nloose;
	CmCell	   *cells;
	float	   *ca,				/* per cell, in visiting order: score = ca - cb * cutoff, times cn rows */
			   *cb,
			   *cn;
	int			ncells,
				next;
	CmCand	   *cand;
	int			ncand,
				capcand;
	float	   *near;			/* late: distances of all rows read, allowed or not */
	int			nnear,
				capnear;
	CmHit	   *heap;			/* max-heap of the best k, later sorted */
	int			nheap,
				capheap,
				emit;
	Buffer		ebuf;			/* last entry page */
	BlockNumber eblk;
	/* for EXPLAIN ANALYZE */
	int64		allowed,
				fetched,
				coded,
				loops,
				visited,
				nlate,
				nexact,
				gaveup;
	double		tlist,
				tlate;
} CmState;

static Node *
cm_create_state(CustomScan *cs)
{
	extern const CustomExecMethods cm_exec_methods;
	CmState    *s = (CmState *) newNode(sizeof(CmState), T_CustomScanState);

	s->css.methods = &cm_exec_methods;
	s->css.slotOps = &TTSOpsBufferHeapTuple;
	return (Node *) s;
}

static void
cm_begin(CustomScanState *css, EState *estate, int eflags)
{
	CmState    *s = (CmState *) css;
	CustomScan *cs = (CustomScan *) css->ss.ps.plan;

	css->custom_ps = cs->custom_plans ? list_make1(ExecInitNode(linitial(cs->custom_plans), estate, eflags)) : NIL;
	s->k = intVal(lsecond(cs->custom_private));
	s->query = ExecInitExpr(linitial(cs->custom_exprs), &css->ss.ps);
	if (eflags & EXEC_FLAG_EXPLAIN_ONLY)
		return;
	s->index = index_open((Oid) intVal(linitial(cs->custom_private)), AccessShareLock);
	s->mlist = intVal(lthird(cs->custom_private));
	s->attno = s->index->rd_index->indkey.values[0];
	s->fetch = table_index_fetch_begin(css->ss.ss_currentRelation);
	s->ctx = AllocSetContextCreate(CurrentMemoryContext, "cellmap scan", ALLOCSET_DEFAULT_SIZES);
}

/* Read one row; true if visible and it passes the whole WHERE clause */
static bool
cm_fetch(CmState *s, ItemPointer tid, TupleTableSlot *slot)
{
	ItemPointerData t = *tid;
	bool		again = false;

	return table_index_fetch_tuple(s->fetch, &t, s->css.ss.ps.state->es_snapshot, slot, &again, NULL);
}

static void
cm_push(CmState *s, double d, ItemPointer tid)
{
	int			i;

	if (s->all)
	{
		if (s->nheap == s->capheap)
		{
			s->capheap *= 2;
			s->heap = repalloc_huge(s->heap, sizeof(CmHit) * (Size) s->capheap);
		}
		s->heap[s->nheap].d = d;
		s->heap[s->nheap++].tid = *tid;
		return;
	}
	if (s->nheap < s->k)
	{
		for (i = s->nheap++; i > 0 && s->heap[(i - 1) / 2].d < d; i = (i - 1) / 2)
			s->heap[i] = s->heap[(i - 1) / 2];
	}
	else
	{
		if (d >= s->heap[0].d)
			return;
		for (i = 0;;)
		{
			int			ch = 2 * i + 1;

			if (ch >= s->nheap)
				break;
			if (ch + 1 < s->nheap && s->heap[ch + 1].d > s->heap[ch].d)
				ch++;
			if (s->heap[ch].d <= d)
				break;
			s->heap[i] = s->heap[ch];
			i = ch;
		}
	}
	s->heap[i].d = d;
	s->heap[i].tid = *tid;
}

/* Score one row; false if it is not visible, not allowed or has no distance */
static bool
cm_score_one(CmState *s, ItemPointer tid)
{
	ExprContext *ec = s->css.ss.ps.ps_ExprContext;
	TupleTableSlot *slot = s->css.ss.ss_ScanTupleSlot;
	MemoryContext old;
	bool		isnull,
				ok;
	double		d = 0;
	Datum		v;

	CHECK_FOR_INTERRUPTS();
	ResetExprContext(ec);
	s->fetched++;
	if (!cm_fetch(s, tid, slot))
		return false;
	ec->ecxt_scantuple = slot;
	/* late, the distance of a row that fails the filter is still worth knowing */
	if (!s->late && !ExecQual(s->css.ss.ps.qual, ec))
		return false;
	v = slot_getattr(slot, s->attno, &isnull);
	if (isnull)
		return false;
	old = MemoryContextSwitchTo(ec->ecxt_per_tuple_memory);
	if ((ok = cm_load(v, &s->c->m, s->x)))
		d = cm_l2sq(s->q, s->x, s->c->m.dim);
	MemoryContextSwitchTo(old);
	if (!ok)
		return false;
	if (s->late)
	{
		if (s->nnear == s->capnear)
			s->near = repalloc_huge(s->near, sizeof(float) * (Size) (s->capnear *= 2));
		s->near[s->nnear++] = d;
		if (!ExecQual(s->css.ss.ps.qual, ec))
			return false;
	}
	cm_push(s, d, tid);
	return true;
}

static int
cm_cmp_hit(const void *a, const void *b)
{
	const CmHit *x = a,
			   *y = b;

	if (x->d != y->d)
		return x->d < y->d ? -1 : 1;
	return ItemPointerCompare((ItemPointer) &x->tid, (ItemPointer) &y->tid);
}

static int
cm_cmp_cell(const void *a, const void *b)
{
	double		x = ((const CmCell *) a)->d,
				y = ((const CmCell *) b)->d;

	return x < y ? -1 : x > y;
}

/* ---------- index pages ---------- */
static void
cm_drop_entry(CmState *s)
{
	if (BufferIsValid(s->ebuf))
		ReleaseBuffer(s->ebuf);
	s->ebuf = InvalidBuffer;
	s->eblk = InvalidBlockNumber;
}

/* Entries are written before the map or the metadata mentions them, and never change after: no page lock */
static inline const CmEntry *
cm_entry(CmState *s, uint32 e)
{
	BlockNumber b = cm_entry_block(&s->m, e);

	if (b != s->eblk || !BufferIsValid(s->ebuf))
	{
		cm_drop_entry(s);
		s->ebuf = ReadBuffer(s->index, b);
		s->eblk = b;
	}
	return CmEntryAt(&s->m, BufferGetPage(s->ebuf), e);
}

typedef struct CmMap			/* map pages, pinned as they are first touched */
{
	uint32		npages;
	Buffer	   *buf;
	uint32	  **page;
	int64		last;
	bool		keep;			/* row ids arrive in no useful order: keep every page */
} CmMap;
#define CM_MAX_PINS Min(NBuffers / 16, 16384)

static void
cm_map_open(CmState *s, CmMap *p)
{
	memset(p, 0, sizeof(*p));
	for (int i = 0; i < CM_RUNS; i++)
		p->npages += s->m.map[i].pages;
	p->buf = palloc0(sizeof(Buffer) * Max(p->npages, 1));
	p->page = palloc0(sizeof(uint32 *) * Max(p->npages, 1));
	p->last = -1;
}

static void
cm_map_close(CmMap *p)
{
	for (uint32 i = 0; i < p->npages; i++)
		if (p->page[i])
			ReleaseBuffer(p->buf[i]);
	pfree(p->buf);
	pfree(p->page);
}

static inline uint32
cm_map_get(CmState *s, CmMap *p, uint64 slot)
{
	uint64		pg = slot / CM_PER_PAGE;

	if (pg >= p->npages)
		return CM_UNKNOWN;
	if (p->page[pg] == NULL)
	{
		if (!p->keep && p->last >= 0)
		{
			ReleaseBuffer(p->buf[p->last]);
			p->page[p->last] = NULL;
		}
		p->buf[pg] = ReadBuffer(s->index, cm_run_block(s->m.map, pg));
		p->page[pg] = (uint32 *) PageGetContents(BufferGetPage(p->buf[pg]));
		p->last = pg;
	}
	/* four-byte reads are atomic, and the value is only a hint: no page lock */
	return ((volatile uint32 *) p->page[pg])[slot % CM_PER_PAGE];
}

/* ---------- early: the allowed rows, and how many each cell holds ---------- */
typedef struct CmCollect
{
	Size		n,
				cap;
	uint32	   *ids;
	uint16	   *cell;
	int		   *cnt;
	int			caploose;
	CmMap		map;
} CmCollect;

static inline void
cm_add(CmState *s, CmCollect *c, BlockNumber block, OffsetNumber off)
{
	uint32		e = CM_UNKNOWN;
	int			cell;

	if (s->m.cells > 0 && off <= s->m.slots)
		e = cm_map_get(s, &c->map, (uint64) block * s->m.slots + off - 1);
	if (e == CM_SKIP)
		return;
	if (e == CM_UNKNOWN || e > s->m.total)
	{
		if (s->nloose == c->caploose)
			s->loose = repalloc_huge(s->loose, sizeof(ItemPointerData) * (Size) (c->caploose *= 2));
		ItemPointerSet(&s->loose[s->nloose++], block, off);
		return;
	}
	e--;
	cell = e < s->m.built ? cm_cell_of(s->c, e) : cm_entry(s, e)->cell;
	if (c->n == c->cap)
	{
		c->cap *= 2;
		c->ids = repalloc_huge(c->ids, sizeof(uint32) * c->cap);
		c->cell = repalloc_huge(c->cell, sizeof(uint16) * c->cap);
	}
	c->ids[c->n] = e;
	c->cell[c->n++] = cell;
	c->cnt[cell]++;
}

static void
cm_from_bitmap(CmState *s, CmCollect *c, TIDBitmap *tbm)
{
	Relation	heap = s->css.ss.ss_currentRelation;
	BlockNumber nblocks = RelationGetNumberOfBlocks(heap);
	TBMIterator *it = tbm_begin_iterate(tbm);
	TBMIterateResult *r;

	while ((r = tbm_iterate(it)) != NULL)
	{
		CHECK_FOR_INTERRUPTS();
		if (r->blockno >= nblocks)
			continue;
		if (r->ntuples >= 0)
			for (int i = 0; i < r->ntuples; i++)
				cm_add(s, c, r->blockno, r->offsets[i]);
		else
		{
			/* out of work_mem, so only the page is known: consider every row on it */
			Buffer		hb = ReadBuffer(heap, r->blockno);
			int			nt;

			LockBuffer(hb, BUFFER_LOCK_SHARE);
			nt = PageGetMaxOffsetNumber(BufferGetPage(hb));
			UnlockReleaseBuffer(hb);
			for (int i = 1; i <= nt; i++)
				cm_add(s, c, r->blockno, i);
		}
	}
	tbm_end_iterate(it);
}

/*
 * One index answers the whole filter: read its row ids directly. Building a
 * bitmap only to sort its pages again is the largest cost of a 100,000-row
 * filter, and nothing here needs that order.
 */
static bool
cm_from_index(CmState *s, CmCollect *c)
{
	BitmapIndexScanState *b = linitial(s->css.custom_ps);
	ItemPointer tid;
	double		n = 0;

	/* executor-managed arrays can return a row twice, which only a bitmap removes */
	if (!IsA(b, BitmapIndexScanState) || b->biss_NumArrayKeys > 0 || c->map.npages > CM_MAX_PINS ||
		b->biss_RelationDesc->rd_indam->amgettuple == NULL)
		return false;
	if (b->ss.ps.instrument)
		InstrStartNode(b->ss.ps.instrument);
	if (b->ss.ps.chgParam != NULL || (!b->biss_RuntimeKeysReady && b->biss_NumRuntimeKeys != 0))
		ExecReScan((PlanState *) b);
	c->map.keep = true;
	while ((tid = index_getnext_tid(b->biss_ScanDesc, ForwardScanDirection)) != NULL)
	{
		if (((int64) n++ & 1023) == 0)
			CHECK_FOR_INTERRUPTS();
		cm_add(s, c, ItemPointerGetBlockNumber(tid), ItemPointerGetOffsetNumber(tid));
	}
	if (b->ss.ps.instrument)
		InstrStopNode(b->ss.ps.instrument, n);
	return true;
}

/* No filter index: every row the snapshot shows, whatever the entries say */
static void
cm_from_heap(CmState *s, CmCollect *c)
{
	TableScanDesc scan = table_beginscan(s->css.ss.ss_currentRelation, s->css.ss.ps.state->es_snapshot, 0, NULL);
	TupleTableSlot *slot = table_slot_create(s->css.ss.ss_currentRelation, NULL);
	OffsetNumber root[MaxHeapTuplesPerPage];
	BlockNumber last = InvalidBlockNumber;

	while (table_scan_getnextslot(scan, ForwardScanDirection, slot))
	{
		CHECK_FOR_INTERRUPTS();
		if (s->nloose == c->caploose)
			s->loose = repalloc_huge(s->loose, sizeof(ItemPointerData) * (Size) (c->caploose *= 2));
		/* a row updated in place can only be fetched through the start of its chain, as an index would */
		if (ItemPointerGetBlockNumber(&slot->tts_tid) != last)
		{
			Buffer		hb = ReadBuffer(s->css.ss.ss_currentRelation, last = ItemPointerGetBlockNumber(&slot->tts_tid));

			LockBuffer(hb, BUFFER_LOCK_SHARE);
			heap_get_root_tuples(BufferGetPage(hb), root);
			UnlockReleaseBuffer(hb);
		}
		{
			OffsetNumber off = root[ItemPointerGetOffsetNumber(&slot->tts_tid) - 1];

			if (OffsetNumberIsValid(off))
				ItemPointerSet(&s->loose[s->nloose++], last, off);
		}
	}
	ExecDropSingleTupleTableSlot(slot);
	table_endscan(scan);
}

static void
cm_set_cell(CmState *s, CmCell *cc, int cell)
{
	cc->cell = cell;
	cc->d = s->dc[cell];
	cc->inv = 1 / (sqrt(CmVar(s->c)[cell] + 4 * cc->d * CmR2(s->c)[cell] * s->c->m.sig2) + 1e-12);
}

/* Count per cell, then place */
static void
cm_group(CmState *s, const uint32 *ids, const uint16 *cell, Size n, const int *cnt)
{
	int			C = s->m.cells,
				at = 0;
	int		   *start = palloc(sizeof(int) * (C + 1));

	s->ids = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(uint32) * Max(n, 1));
	s->cells = palloc(sizeof(CmCell) * (C + 1));
	s->ncells = 0;
	for (int i = 0; i < C; i++)
	{
		int			whole = s->late ? CmFirst(s->c)[i + 1] - CmFirst(s->c)[i] : 0;
		CmCell	   *cc = &s->cells[s->ncells];

		start[i] = at;
		at += cnt[i];
		if (cnt[i] + whole == 0)
			continue;
		cm_set_cell(s, cc, i);
		cc->at = start[i];
		cc->n = cnt[i];
		cc->rows = cnt[i] + whole;
		s->ncells++;
	}
	for (Size i = 0; i < n; i++)
		s->ids[start[cell[i]]++] = ids[i];
	pfree(start);
	qsort(s->cells, s->ncells, sizeof(CmCell), cm_cmp_cell);
	s->ca = palloc(sizeof(float) * 3 * (s->ncells + 1));
	s->cb = s->ca + s->ncells;
	s->cn = s->cb + s->ncells;
	for (int i = 0; i < s->ncells; i++)
	{
		CmCell	   *cc = &s->cells[i];

		s->ca[i] = (cc->d + CmR2(s->c)[cc->cell]) * cc->inv;
		s->cb[i] = cc->inv;
		s->cn[i] = cc->rows;
	}
}

static void
cm_collect(CmState *s)
{
	CmCollect	c = {0};
	instr_time	t0,
				t1;

	INSTR_TIME_SET_CURRENT(t0);
	c.cap = 4096;
	c.caploose = 256;
	c.ids = palloc(sizeof(uint32) * c.cap);
	c.cell = palloc(sizeof(uint16) * c.cap);
	c.cnt = palloc0(sizeof(int) * (s->m.cells + 1));
	s->loose = palloc(sizeof(ItemPointerData) * c.caploose);
	s->nloose = 0;
	cm_map_open(s, &c.map);
	if (s->css.custom_ps == NIL)
		cm_from_heap(s, &c);
	else if (!cm_from_index(s, &c))
	{
		Node	   *bm = MultiExecProcNode(linitial(s->css.custom_ps));

		if (bm == NULL || !IsA(bm, TIDBitmap))
			elog(ERROR, "unrecognized result from filter plan");
		cm_from_bitmap(s, &c, (TIDBitmap *) bm);
		tbm_free((TIDBitmap *) bm);
	}
	cm_map_close(&c.map);
	if (c.n > INT_MAX / 2)
		elog(ERROR, "too many rows match the filter");
	s->allowed += c.n + s->nloose;
	s->exact = c.n <= (Size) cm_exact_rows || s->m.cells == 0;
	if (s->exact)
	{
		s->ids = c.ids;
		s->cells = palloc0(sizeof(CmCell));
		s->cells[0].cell = -1;
		s->cells[0].rows = s->cells[0].n = c.n;
		s->ncells = 1;
	}
	else
	{
		cm_group(s, c.ids, c.cell, c.n, c.cnt);
		pfree(c.ids);
	}
	pfree(c.cell);
	pfree(c.cnt);
	INSTR_TIME_SET_CURRENT(t1);
	INSTR_TIME_SUBTRACT(t1, t0);
	s->tlist += INSTR_TIME_GET_MILLISEC(t1);
}

/* late: every cell with all its rows. Only rows added since the build need looking up. */
static void
cm_whole_cells(CmState *s)
{
	uint32		n = s->m.total - s->m.built;
	uint32	   *ids = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(uint32) * Max(n, 1));
	uint16	   *cell = MemoryContextAllocHuge(CurrentMemoryContext, sizeof(uint16) * Max(n, 1));
	int		   *cnt = palloc0(sizeof(int) * (s->m.cells + 1));

	for (uint32 i = 0; i < n; i++)
	{
		ids[i] = s->m.built + i;
		cell[i] = cm_entry(s, ids[i])->cell;
		cnt[cell[i]]++;
	}
	cm_group(s, ids, cell, n, cnt);
	pfree(ids);
	pfree(cell);
	pfree(cnt);
}

/* ---------- the search ---------- */
/* Rows of cells [from, to) expected within a cutoff. cm_tail() for many cells at once. */
static double
cm_expect(CmState *s, int from, int to, float kd)
{
	const float *a = s->ca,
			   *b = s->cb,
			   *n = s->cn,
			   *t = s->c->m.tailp;
	float		sum = 0;

	for (int i = from; i < to; i++)
	{
		float		p = Max(0.0f, Min((float) CM_NTAIL, (a[i] - b[i] * kd + 4) * 4));
		int			j = Min((int) p, CM_NTAIL - 1);

		sum += n[i] * (t[j] + (t[j + 1] - t[j]) * (p - j));
	}
	return sum;
}

/* Is the answer good enough to stop before visiting cells[next]? */
static bool
cm_done(CmState *s)
{
	double		kd,
				seen = 1e-9,
				limit;
	int			truth = s->k;

	if (s->nheap < s->k)
		return false;
	kd = s->heap[0].d;
	if (s->late)
	{
		/* how many rows, allowed or not, turned out to lie within the k-th answer */
		truth = 0;
		for (int i = 0; i < s->nnear; i++)
			truth += s->near[i] <= kd;
	}
	/*
	 * The model also predicts how many hits the visited cells should have
	 * given, and there we know the truth. Scale by how far off it was.
	 */
	seen += cm_expect(s, 0, s->next, kd);
	/* late counts every unseen row as if it were allowed: they may well be, there */
	limit = (1 - cm_target) * s->k * Min(10, seen / Max(truth, 1));
	return cm_expect(s, s->next, s->ncells, kd) <= limit;
}

static inline void
cm_consider(CmState *s, const CmEntry *en, uint32 e, float cut)
{
	CmCand	   *c;
	float		est = 0,
				low = -1;

	if (cm_codes)
	{
		if (cm_code_far(&s->c->m, &s->cq, en, cut))
			return;
		cm_code_dist(&s->c->m, &s->cq, en, &est, &low);
	}
	if (s->ncand == s->capcand)
		s->cand = repalloc_huge(s->cand, sizeof(CmCand) * (Size) (s->capcand *= 2));
	c = &s->cand[s->ncand++];
	c->est = est;
	c->low = low;
	c->entry = e;
	c->slot = en->slot;
}

static void
cm_visit(CmState *s, CmCell *cc)
{
	float		cut = s->nheap < s->k ? INFINITY : s->heap[0].d * (1 + 1e-6);

	if (cm_codes)
	{
		cm_code_query(&s->c->m, s->rq, CmCentroid(s->c, cc->cell), cc->d, cm_eps, &s->cq);
		s->coded += cc->rows;
	}
	if (s->late)
		for (uint32 e = CmFirst(s->c)[cc->cell], end = CmFirst(s->c)[cc->cell + 1]; e < end;)
		{
			const char *p = (const char *) cm_entry(s, e);
			uint32		stop = Min(end, (e / s->m.perPage + 1) * s->m.perPage);

			for (; e < stop; e++, p += s->m.entrySize)
			{
				__builtin_prefetch(p + CM_AHEAD * s->m.entrySize);
				cm_consider(s, (const CmEntry *) p, e, cut);
			}
		}
	for (int i = cc->at, end = cc->at + cc->n; i < end; i++)
	{
		const CmEntry *en = cm_entry(s, s->ids[i]);

		/* the listed rows are scattered: ask for the coming ones on this page before they are needed */
		if (i + CM_AHEAD < end && cm_entry_block(&s->m, s->ids[i + CM_AHEAD]) == s->eblk)
			__builtin_prefetch(CmEntryAt(&s->m, BufferGetPage(s->ebuf), s->ids[i + CM_AHEAD]));
		cm_consider(s, en, s->ids[i], cut);
	}
}

static int
cm_cmp_cand(const void *a, const void *b)
{
	const CmCand *x = a,
			   *y = b;

	if (x->est != y->est)
		return x->est < y->est ? -1 : 1;
	return x->slot < y->slot ? -1 : x->slot > y->slot;
}

/* Read the candidates that may still matter, most promising first. False if the budget ran out. */
static bool
cm_read_cands(CmState *s, CmMap *map, double budget)
{
	qsort(s->cand, s->ncand, sizeof(CmCand), cm_cmp_cand);
	for (int i = 0; i < s->ncand; i++)
	{
		CmCand	   *c = &s->cand[i];
		ItemPointerData tid;

		if (s->nheap == s->k && c->low >= s->heap[0].d)
			continue;
		if (s->late)
		{
			/* hopeless is usually plain early: compare what k allowed rows would take at this rate */
			if (s->nnear >= budget || (s->nnear >= 64 && s->nnear % 32 == 0 && s->nheap < s->k &&
									   (double) s->nnear * s->k / (s->nheap + 1) > 2 * budget))
				return false;
			if (cm_map_get(s, map, c->slot) != c->entry + 1)
				continue;		/* the row id has a newer entry */
		}
		ItemPointerSet(&tid, c->slot / s->m.slots, c->slot % s->m.slots + 1);
		cm_score_one(s, &tid);
	}
	s->ncand = 0;
	return true;
}

static void
cm_reset(CmState *s)
{
	s->ncells = s->next = s->nheap = s->emit = s->ncand = s->nnear = s->nloose = 0;
	s->late = s->exact = false;
}

/* Visit cells until done; false if the budget ran out first */
static bool
cm_run(CmState *s, double budget)
{
	CmMap		map;
	int			check = 0,
				rows = 0;
	int			batch = Max(20 * s->k, 500);
	bool		ok = true;

	for (int i = 0; i < s->nloose; i++)
		cm_score_one(s, &s->loose[i]);
	if (s->late)
	{
		cm_map_open(s, &map);
		map.keep = map.npages <= CM_MAX_PINS;
	}
	while (ok && s->next < s->ncells)
	{
		CmCell	   *cc = &s->cells[s->next];

		if (!s->exact && s->next >= check && rows == 0)
		{
			if (cm_done(s))
				break;
			/* the test costs about as much as a small cell: run it on a slowly widening grid */
			check = s->next + 1 + s->next / 16;
		}
		if (s->exact)
			for (int i = 0; i < cc->n; i++)
			{
				uint32		slot = cm_entry(s, s->ids[i])->slot;
				ItemPointerData tid;

				ItemPointerSet(&tid, slot / s->m.slots, slot % s->m.slots + 1);
				cm_score_one(s, &tid);
			}
		else
			cm_visit(s, cc);
		s->next++;
		rows += cc->rows;
		/* look at the codes of several cells before reading rows: a good cutoff first saves reads */
		if (rows >= batch || s->next == s->ncells || (s->next > 1 && s->nheap == s->k))
		{
			ok = cm_read_cands(s, s->late ? &map : NULL, budget);
			rows = 0;
		}
	}
	if (s->late)
		cm_map_close(&map);
	s->visited += s->next;
	return ok;
}

static void
cm_search(CmState *s)
{
	ExprContext *ec = s->css.ss.ps.ps_ExprContext;
	MemoryContext old = MemoryContextSwitchTo(s->ctx);
	bool		isnull,
				done = false;
	Datum		v;
	int			P;

	s->started = true;
	s->loops++;
	s->c = cm_cache(s->index);
	cm_meta(s->index, &s->m);
	P = s->c->m.pad;
	s->q = palloc(sizeof(float) * s->c->m.dim);
	s->x = palloc(sizeof(float) * s->c->m.dim);
	s->rq = palloc(sizeof(float) * P);
	s->cq.r = palloc(sizeof(float) * P);
	s->cq.u = palloc(P);
	for (int b = 0; b < 4; b++)
		s->cq.plane[b] = palloc(P / 8);
	s->dc = palloc(sizeof(float) * (s->m.cells + 1));
	s->cand = palloc(sizeof(CmCand) * (s->capcand = 1024));
	s->near = palloc(sizeof(float) * (s->capnear = 256));
	s->heap = palloc(sizeof(CmHit) * s->k);
	s->capheap = s->k;
	cm_reset(s);
	ResetExprContext(ec);
	v = ExecEvalExprSwitchContext(s->query, ec, &isnull);
	/* no direction to search in (NULL, or a zero vector under cosine): every distance is NULL or NaN */
	if (!isnull && cm_load(v, &s->c->m, s->q))
	{
		bool		early_ok = s->css.custom_ps != NIL,
					late_ok = s->m.cells > 0 && !s->m.overflow;
		double		budget = early_ok && cm_mode != 2 ? s->mlist * cm_list_cost : INFINITY;

		cm_rotate(&s->c->m, s->q, s->rq);
		for (int i = 0; i < s->m.cells; i++)
			s->dc[i] = cm_l2sq(s->rq, CmCentroid(s->c, i), P);
		if (late_ok && (!early_ok || cm_mode == 2 ||
						(cm_mode == 0 && s->mlist > cm_exact_rows && budget >= Max(4 * s->k, 64))))
		{
			instr_time	t0,
						t1;

			INSTR_TIME_SET_CURRENT(t0);
			s->late = true;
			cm_whole_cells(s);
			done = cm_run(s, budget);
			INSTR_TIME_SET_CURRENT(t1);
			INSTR_TIME_SUBTRACT(t1, t0);
			s->tlate += INSTR_TIME_GET_MILLISEC(t1);
			if (done)
				s->nlate++;
			else
			{
				s->gaveup++;
				cm_reset(s);
			}
		}
		if (!done)
		{
			cm_collect(s);
			s->nexact += s->exact;
			cm_run(s, INFINITY);
		}
	}
	cm_drop_entry(s);
	qsort(s->heap, s->nheap, sizeof(CmHit), cm_cmp_hit);
	MemoryContextSwitchTo(old);
}

/*
 * The consumer wants more than the k rows planned for. Score everything not yet
 * scored or not kept, and hand out what has not been returned. Later rows can
 * be nearer than earlier ones, but none is lost.
 */
static void
cm_search_rest(CmState *s)
{
	MemoryContext old = MemoryContextSwitchTo(s->ctx);
	CmHit	   *done = s->heap;
	int			ndone = s->nheap,
				j = 0;

	s->all = true;
	/* fewer than k found after visiting every cell: there is nothing left */
	if (s->next == s->ncells && s->nheap < s->k)
	{
		MemoryContextSwitchTo(old);
		return;
	}
	cm_reset(s);
	cm_collect(s);
	s->capheap = 1024;
	s->heap = palloc(sizeof(CmHit) * s->capheap);
	for (int i = 0; i < s->nloose; i++)
		cm_score_one(s, &s->loose[i]);
	for (int i = 0; i < s->ncells; i++)
		for (int e = s->cells[i].at; e < s->cells[i].at + s->cells[i].n; e++)
		{
			uint32		slot = cm_entry(s, s->ids[e])->slot;
			ItemPointerData tid;

			ItemPointerSet(&tid, slot / s->m.slots, slot % s->m.slots + 1);
			cm_score_one(s, &tid);
		}
	cm_drop_entry(s);
	qsort(s->heap, s->nheap, sizeof(CmHit), cm_cmp_hit);
	/* both lists are sorted the same way: drop what was already returned */
	for (int i = 0, d = 0; i < s->nheap; i++)
	{
		while (d < ndone && cm_cmp_hit(&done[d], &s->heap[i]) < 0)
			d++;
		if (d < ndone && cm_cmp_hit(&done[d], &s->heap[i]) == 0)
			continue;
		s->heap[j++] = s->heap[i];
	}
	s->nheap = j;
	s->emit = 0;
	MemoryContextSwitchTo(old);
}

static TupleTableSlot *
cm_next(ScanState *ss)
{
	CmState    *s = (CmState *) ss;
	TupleTableSlot *slot = ss->ss_ScanTupleSlot;

	if (!s->started)
		cm_search(s);
	for (;;)
	{
		if (s->emit < s->nheap)
		{
			if (cm_fetch(s, &s->heap[s->emit++].tid, slot))
				return slot;
			continue;
		}
		if (s->all)
			break;
		cm_search_rest(s);
	}
	return ExecClearTuple(slot);
}

static bool cm_recheck(ScanState *ss, TupleTableSlot *slot) { return true; }

static TupleTableSlot *
cm_exec(CustomScanState *css)
{
	return ExecScan(&css->ss, cm_next, cm_recheck);
}

static void
cm_rescan_state(CustomScanState *css)
{
	CmState    *s = (CmState *) css;
	PlanState  *child = css->custom_ps ? linitial(css->custom_ps) : NULL;

	table_index_fetch_reset(s->fetch);
	MemoryContextReset(s->ctx);
	cm_drop_entry(s);
	s->started = s->all = false;
	cm_reset(s);
	if (child && css->ss.ps.chgParam)
		UpdateChangedParamSet(child, css->ss.ps.chgParam);
	if (child && child->chgParam == NULL)
		ExecReScan(child);
	ExecScanReScan(&css->ss);
}

static void
cm_end(CustomScanState *css)
{
	CmState    *s = (CmState *) css;

	cm_drop_entry(s);
	if (s->fetch)
		table_index_fetch_end(s->fetch);
	if (s->index)
		index_close(s->index, NoLock);
	if (css->custom_ps)
		ExecEndNode(linitial(css->custom_ps));
}

static void
cm_explain(CustomScanState *css, List *ancestors, ExplainState *es)
{
	CmState    *s = (CmState *) css;
	CustomScan *cs = (CustomScan *) css->ss.ps.plan;

	ExplainPropertyText("Cell Map", get_rel_name((Oid) intVal(linitial(cs->custom_private))), es);
	if (!es->analyze || s->loops == 0)
		return;
	ExplainPropertyText("Mode", s->nexact == s->loops ? "exact" : s->nlate == s->loops ? "filter late" :
						s->nlate || s->nexact ? "mixed" : s->gaveup ? "filter early, after trying late" : "filter early", es);
	if (s->nlate < s->loops)
		ExplainPropertyInteger("Allowed Rows", NULL, s->allowed / s->loops, es);
	if (s->nexact < s->loops)
	{
		ExplainPropertyInteger("Cells Visited", NULL, s->visited / s->loops, es);
		ExplainPropertyInteger("Codes Compared", NULL, s->coded / s->loops, es);
	}
	ExplainPropertyInteger("Rows Scored", NULL, s->fetched / s->loops, es);
	if (es->timing && es->verbose)
	{
		ExplainPropertyFloat("Listing Time", "ms", s->tlist / s->loops, 3, es);
		ExplainPropertyFloat("Late Time", "ms", s->tlate / s->loops, 3, es);
	}
}
const CustomExecMethods cm_exec_methods = {
	.CustomName = "CellMapScan",
	.BeginCustomScan = cm_begin,
	.ExecCustomScan = cm_exec,
	.EndCustomScan = cm_end,
	.ReScanCustomScan = cm_rescan_state,
	.ExplainCustomScan = cm_explain,
};

void
cm_scan_init(void)
{
	DefineCustomBoolVariable("cellmap.enable", "Use cellmap indexes for filtered nearest-neighbour queries", NULL,
							 &cm_enable, true, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomBoolVariable("cellmap.prefer", "Under a selective filter, drop ordered vector-index scans from the plan search", NULL,
							 &cm_prefer, true, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomRealVariable("cellmap.target_recall", "Expected share of the true nearest rows to return", NULL,
							 &cm_target, 0.99, 0.0, 1.0, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomRealVariable("cellmap.max_selectivity", "Largest estimated share of rows for which cellmap.prefer applies", NULL,
							 &cm_max_sel, 1.0, 0.0, 1.0, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomIntVariable("cellmap.exact_rows", "Score every allowed row when there are no more than this many", NULL,
							&cm_exact_rows, 1000, 0, INT_MAX, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomBoolVariable("cellmap.codes", "Rule rows out by their one-bit codes instead of reading them", NULL,
							 &cm_codes, true, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomRealVariable("cellmap.epsilon", "Safety margin of the codes, in standard deviations", NULL,
							 &cm_eps, 1.9, 0, 10, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomRealVariable("cellmap.list_cost", "Cost of listing one allowed row, as a share of the cost of reading one", NULL,
							 &cm_list_cost, 0.01, 0, 1000, PGC_USERSET, 0, NULL, NULL, NULL);
	DefineCustomEnumVariable("cellmap.mode", "When to apply the filter", NULL,
							 &cm_mode, 0, cm_modes, PGC_USERSET, 0, NULL, NULL, NULL);
	MarkGUCPrefixReserved("cellmap");
	RegisterCustomScanMethods(&cm_scan_methods);
	prev_hook = set_rel_pathlist_hook;
	set_rel_pathlist_hook = cm_pathlist;
}
