/*
 * How fast can 1-bit codes be compared with a question of 4 bits per dimension?
 *
 * Three ways over the same random codes, laid out in 8 kB pages spread over a large buffer as in PostgreSQL's cache:
 *   one      one member at a time, five population counts per 64 dimensions (what the extension does now), AVX-512
 *   block32  32 members at a time with AVX2: each half byte of the codes picks one of 16 prepared sums with a byte shuffle
 *   block64  the same, 64 members at a time with AVX-512
 * All three compute the same number: the sum of the question's 4-bit values over the member's set bits.
 *
 *   gcc -O3 -march=native scan_speed.c -o /tmp/... -lm && ./scan_speed <dims> <members>
 */
#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define PAGE 8192
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }

int main(int argc, char **argv)
{
	int dims = atoi(argv[1]), members = atoi(argv[2]), bytes = dims / 8, nw = bytes / 8, nib = bytes * 2;
	int per = 64 * ((PAGE - 200) / (64 * (bytes + 12))), pages = (members + per - 1) / per, slots = 60000;
	if (per == 0) per = 32 * ((PAGE - 200) / (32 * (bytes + 12)));
	pages = (members + per - 1) / per;
	unsigned char *buf = aligned_alloc(64, (size_t) slots * PAGE), *q = malloc(dims);
	int *slot = malloc(sizeof(int) * pages);
	srand(7);
	for (size_t i = 0; i < (size_t) slots * PAGE; i += 4) { uint32_t r = rand() * 2u + (rand() & 1); memcpy(buf + i, &r, 4); }
	for (int i = 0; i < dims; i++) q[i] = rand() & 15;
	for (int i = 0; i < pages; i++) slot[i] = rand() % slots;

	/* the question as four bit planes, and as 16 prepared sums per half byte (bit i of a code is 0x80 >> i % 8 of byte i / 8) */
	uint64_t *pl = calloc(4 * nw, 8);
	for (int i = 0; i < dims; i++) for (int p = 0; p < 4; p++) if (q[i] >> p & 1) ((unsigned char *) (pl + p * nw))[i / 8] |= 0x80 >> (i % 8);
	unsigned char *lut = aligned_alloc(64, nib * 16);
	for (int b = 0; b < nib; b++) for (int v = 0; v < 16; v++) { int s = 0; for (int k = 0; k < 4; k++) if (v & (8 >> k)) s += q[b * 4 + k]; lut[b * 16 + v] = s; }

	double best[3] = {1e9, 1e9, 1e9}; long long sum[3] = {0};
	for (int rep = 0; rep < 60; rep++)
	{
		long long acc = 0; double t = now();
		for (int p = 0; p < pages; p++)
		{
			unsigned char *c = buf + (size_t) slot[p] * PAGE + 64;
			for (int i = 0; i < per; i++, c += bytes)
			{
				int dot = 0, pc = 0;
				for (int j = 0; j < nw; j++) { uint64_t x; memcpy(&x, c + 8 * j, 8); pc += __builtin_popcountll(x);
					dot += __builtin_popcountll(x & pl[j]) + 2 * __builtin_popcountll(x & pl[nw + j]) + 4 * __builtin_popcountll(x & pl[2 * nw + j]) + 8 * __builtin_popcountll(x & pl[3 * nw + j]); }
				acc += dot + pc;
			}
		}
		t = now() - t; if (t < best[0]) best[0] = t; sum[0] = acc;

		/* blocks of 32: byte b of a block holds, for 32 members, half bytes b (members 0-15 low half, 16-31 high half) */
		acc = 0; t = now();
		const __m256i low = _mm256_set1_epi8(15);
		for (int p = 0; p < pages; p++)
		{
			unsigned char *c = buf + (size_t) slot[p] * PAGE + 64;
			for (int blk = 0; blk < per / 32; blk++, c += 32 * bytes)
			{
				__m256i lo16 = _mm256_setzero_si256(), hi16 = lo16, m8 = _mm256_set1_epi16(255);
				for (int b = 0; b < nib; b += 2)
				{
					__m256i x = _mm256_loadu_si256((__m256i *) (c + 16 * b));
					__m256i l0 = _mm256_broadcastsi128_si256(_mm_load_si128((__m128i *) (lut + 16 * b))), l1 = _mm256_broadcastsi128_si256(_mm_load_si128((__m128i *) (lut + 16 * b + 16)));
					__m256i s = _mm256_add_epi8(_mm256_shuffle_epi8(l0, _mm256_and_si256(x, low)), _mm256_shuffle_epi8(l1, _mm256_and_si256(_mm256_srli_epi16(x, 4), low)));
					lo16 = _mm256_add_epi16(lo16, _mm256_and_si256(s, m8)); hi16 = _mm256_add_epi16(hi16, _mm256_srli_epi16(s, 8));
				}
				__m256i z = _mm256_add_epi16(lo16, hi16); acc += _mm256_extract_epi16(z, 0) + _mm256_extract_epi16(z, 9);
			}
		}
		t = now() - t; if (t < best[1]) best[1] = t; sum[1] = acc;

		acc = 0; t = now();
		const __m512i low5 = _mm512_set1_epi8(15), m85 = _mm512_set1_epi16(255);
		for (int p = 0; p < pages; p++)
		{
			unsigned char *c = buf + (size_t) slot[p] * PAGE + 64;
			for (int blk = 0; blk < per / 64; blk++, c += 64 * bytes)
			{
				__m512i lo16 = _mm512_setzero_si512(), hi16 = lo16;
				for (int b = 0; b < nib; b += 2)
				{
					__m512i x = _mm512_loadu_si512(c + 32 * b);
					__m512i l0 = _mm512_broadcast_i32x4(_mm_load_si128((__m128i *) (lut + 16 * b))), l1 = _mm512_broadcast_i32x4(_mm_load_si128((__m128i *) (lut + 16 * b + 16)));
					__m512i s = _mm512_add_epi8(_mm512_shuffle_epi8(l0, _mm512_and_si512(x, low5)), _mm512_shuffle_epi8(l1, _mm512_and_si512(_mm512_srli_epi16(x, 4), low5)));
					lo16 = _mm512_add_epi16(lo16, _mm512_and_si512(s, m85)); hi16 = _mm512_add_epi16(hi16, _mm512_srli_epi16(s, 8));
				}
				acc += _mm512_reduce_add_epi32(_mm512_add_epi16(lo16, hi16));
			}
		}
		t = now() - t; if (t < best[2]) best[2] = t; sum[2] = acc;
	}
	int m = pages * per;
	printf("%d dimensions, %d members in %d pages of %d: one %.3f ms (%.1f ns a member), block32 %.3f ms (%.1f ns), block64 %.3f ms (%.1f ns)   [%lld %lld %lld]\n",
		   dims, m, pages, per, best[0], best[0] * 1e6 / m, best[1], best[1] * 1e6 / m, best[2], best[2] * 1e6 / m, sum[0] % 97, sum[1] % 97, sum[2] % 97);
	return 0;
}
