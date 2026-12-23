# Host unit tests (plain gcc, no Zephyr):  make -C tests
CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC = ../src

test: test_main ota_host
	./test_main
	python3 test_ota.py

ota_host: ota_host.c $(SRC)/ota_proto.c $(SRC)/ota_proto.h $(SRC)/sha256.c $(SRC)/sha256.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ ota_host.c $(SRC)/ota_proto.c $(SRC)/sha256.c

test_main: test_main.c $(SRC)/gas_logic.c $(SRC)/gas_logic.h $(SRC)/lux_logic.c $(SRC)/lux_logic.h $(SRC)/log_ring.c $(SRC)/log_ring.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ test_main.c $(SRC)/gas_logic.c $(SRC)/lux_logic.c $(SRC)/log_ring.c

clean:
	rm -f test_main ota_host

.PHONY: test clean
