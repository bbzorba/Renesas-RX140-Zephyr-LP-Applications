# Host unit tests (plain gcc, no Zephyr):  make -C tests
CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC = ../src

test: test_main
	./test_main

test_main: test_main.c $(SRC)/gas_logic.c $(SRC)/gas_logic.h $(SRC)/lux_logic.c $(SRC)/lux_logic.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ test_main.c $(SRC)/gas_logic.c $(SRC)/lux_logic.c

clean:
	rm -f test_main

.PHONY: test clean
