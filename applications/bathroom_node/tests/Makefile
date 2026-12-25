# Host unit tests (plain gcc, no Zephyr):  make -C tests
CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -Wno-missing-field-initializers -Werror -O1 -g -fsanitize=address,undefined
SRC = ../src

test: test_main ota_host
	./test_main
	python3 test_ota.py

ota_host: ota_host.c $(SRC)/ota_proto.c $(SRC)/ota_proto.h $(SRC)/sha256.c $(SRC)/sha256.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ ota_host.c $(SRC)/ota_proto.c $(SRC)/sha256.c

test_main: test_main.c $(SRC)/bme680_calc.c $(SRC)/bme680_calc.h $(SRC)/hist.c $(SRC)/hist.h $(SRC)/log_ring.c $(SRC)/log_ring.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ test_main.c $(SRC)/bme680_calc.c $(SRC)/hist.c $(SRC)/log_ring.c -lm

clean:
	rm -f test_main ota_host

.PHONY: test clean
