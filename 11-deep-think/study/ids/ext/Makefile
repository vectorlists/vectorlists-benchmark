MODULES = idcode
EXTENSION = idcode
DATA = idcode--0.1.sql
PG_CFLAGS = -O3 -march=native
PG_CONFIG = /usr/lib/postgresql/16/bin/pg_config
PGXS := $(shell $(PG_CONFIG) --pgxs)
include $(PGXS)
