EXTENSION = cellmap
MODULE_big = cellmap
DATA = cellmap--0.2.sql cellmap--0.1--0.2.sql
OBJS = cellmap_am.o cellmap_scan.o cellmap_code.o
OPTFLAGS ?= -march=native
PG_CFLAGS += $(OPTFLAGS) -O3 -fassociative-math -fno-signed-zeros -fno-trapping-math
SHLIB_LINK += -lm
PG_CONFIG ?= pg_config
PGXS := $(shell $(PG_CONFIG) --pgxs)
include $(PGXS)
# PGXS does not track headers: without this a changed struct leaves stale objects behind
$(OBJS): cellmap.h
