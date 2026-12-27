EXTENSION = coderuns
MODULE_big = coderuns
DATA = coderuns--0.1.sql coderuns--0.1--0.2.sql coderuns--0.2--0.3.sql
OBJS = coderuns.o
OPTFLAGS ?= -march=native
PG_CFLAGS += $(OPTFLAGS) -O3
PG_CONFIG ?= pg_config
PGXS := $(shell $(PG_CONFIG) --pgxs)
include $(PGXS)
