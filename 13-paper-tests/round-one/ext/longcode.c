/* code_similarity(code, table): inner product of a question with a row, estimated from the row's residual code.  One byte a level;
 * the table holds 256 float4 inner products per level.  A shorter code uses the first levels only.  Same sum as id_similarity in
 * 11-deep-think/study/ids/ext/idcode.c, without its fixed length of twelve bytes. */
#include "postgres.h"
#include "fmgr.h"
#include "varatt.h"
PG_MODULE_MAGIC;
PG_FUNCTION_INFO_V1(code_similarity);
Datum code_similarity(PG_FUNCTION_ARGS)
{
	bytea *c = PG_GETARG_BYTEA_PP(0), *b = PG_GETARG_BYTEA_PP(1);
	const unsigned char *u = (const unsigned char *) VARDATA_ANY(c);
	int n = VARSIZE_ANY_EXHDR(c), i;
	float4 t, s = 0;
	const char *p = VARDATA_ANY(b);
	if ((Size) VARSIZE_ANY_EXHDR(b) < (Size) n * 256 * sizeof(float4)) ereport(ERROR, (errmsg("the question table has fewer levels than the code")));
	for (i = 0; i < n; i++) { memcpy(&t, p + ((Size) i * 256 + u[i]) * sizeof(float4), sizeof(t)); s += t; }
	PG_RETURN_FLOAT4(s);
}
