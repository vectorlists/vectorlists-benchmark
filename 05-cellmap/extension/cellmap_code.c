/*
 * One bit per dimension (RaBitQ: Gao and Long, SIGMOD 2024), written from the paper.
 * A random rotation makes every coordinate of (row - centroid) look alike, so its signs alone
 * estimate the row's distance to a query, with an error whose size is known in advance.
 */
#include "cellmap.h"
#include <math.h>
#ifdef __AVX512BW__
#include <immintrin.h>
#endif

/* In-place Walsh-Hadamard transform of n = 2^m floats, scaled to keep lengths */
static void
fht(float *x, int n)
{
	float		s = 1 / sqrtf(n);

	for (int h = 1; h < n; h *= 2)
		for (int i = 0; i < n; i += 2 * h)
		{
			float	   *restrict a = x + i,
					   *restrict b = x + i + h;

			for (int j = 0; j < h; j++)
			{
				float		u = a[j],
							v = b[j];

				a[j] = u + v;
				b[j] = u - v;
			}
		}
	for (int i = 0; i < n; i++)
		x[i] *= s;
}

/* A fixed random rotation in O(n log n): four rounds of random signs and Hadamard, mixing halves when n is not 2^m */
void
cm_rotate(const CmMeta *m, const float *in, float *out)
{
	int			P = m->pad,
				two = 64;
	uint64		s = UINT64CONST(0x9E3779B97F4A7C15);

	while (two * 2 <= P)
		two *= 2;
	memcpy(out, in, sizeof(float) * m->dim);
	memset(out + m->dim, 0, sizeof(float) * (P - m->dim));
	for (int round = 0; round < 4; round++)
	{
		for (int w = 0; w < P; w += 64)
		{
			uint64		z = (s += UINT64CONST(0x9E3779B97F4A7C15));

			z = (z ^ (z >> 30)) * UINT64CONST(0xBF58476D1CE4E5B9);
			z = (z ^ (z >> 27)) * UINT64CONST(0x94D049BB133111EB);
			z ^= z >> 31;
			for (int j = 0; j < 64; j++)
				out[w + j] *= 1 - 2 * (float) ((z >> j) & 1);
		}
		fht(round % 2 ? out + P - two : out, two);
		if (two != P)
			for (int i = 0; i < P / 2; i++)
			{
				float		a = out[i],
							b = out[i + P / 2];

				out[i] = (a + b) * (float) M_SQRT1_2;
				out[i + P / 2] = (a - b) * (float) M_SQRT1_2;
			}
	}
}

/* x: a rotated row. cent: its rotated centroid */
void
cm_encode(const CmMeta *m, const float *x, const float *cent, CmEntry *e)
{
	double		n2 = 0,
				l1 = 0;
	int			ones = 0;

	memset(e->bits, 0, m->pad / 8);
	for (int i = 0; i < m->pad; i++)
	{
		float		t = x[i] - cent[i];

		n2 += t * t;
		l1 += fabsf(t);
		if (t > 0)
		{
			e->bits[i / 64] |= UINT64CONST(1) << (i % 64);
			ones++;
		}
	}
	e->ones = ones;
	e->r2 = n2;
	/* 2 |o| / (sqrt(P) <code, o/|o|>)  =  2 |o|^2 / |o|_1 */
	e->g = l1 > 0 ? 2 * n2 / l1 : 0;
}

/* Prepare a rotated query for one cell */
void
cm_code_query(const CmMeta *m, const float *q, const float *cent, double dc2, double eps, CmCodeQuery *p)
{
	float		lo = INFINITY,
				hi = -INFINITY,
				sum = 0,
				inv;
	int			P = m->pad;

	for (int i = 0; i < P; i++)
	{
		float		t = p->r[i] = q[i] - cent[i];

		lo = Min(lo, t);
		hi = Max(hi, t);
		sum += t;
	}
	p->lo = lo;
	p->step = hi > lo ? (hi - lo) / 15 : 1;
	p->sum = sum;
	p->dc2 = dc2;
	p->err = eps * sqrt(dc2 / Max(P - 1, 1));
	inv = 1 / p->step;
	for (int i = 0; i < P; i++)
		p->u[i] = (uint8) ((p->r[i] - lo) * inv + 0.5f);
	for (int b = 0; b < 4; b++)
		for (int w = 0; w < P / 64; w++)
		{
#ifdef __AVX512BW__
			p->plane[b][w] = _mm512_test_epi8_mask(_mm512_loadu_si512(p->u + w * 64), _mm512_set1_epi8(1 << b));
#else
			uint64		z = 0;

			for (int j = 0; j < 64; j++)
				z |= (uint64) ((p->u[w * 64 + j] >> b) & 1) << j;
			p->plane[b][w] = z;
#endif
		}
}
