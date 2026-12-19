# Host unit tests (plain gcc, no Zephyr):  make -C tests   (or: make -C tests clean)
CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC = ../src

test: test_main
	./test_main

test_main: test_main.c $(SRC)/mqtt_min.c $(SRC)/esp_at_util.c $(SRC)/mqtt_min.h $(SRC)/esp_at_util.h
	$(CC) $(CFLAGS) -I$(SRC) -o $@ test_main.c $(SRC)/mqtt_min.c $(SRC)/esp_at_util.c

clean:
	rm -f test_main

.PHONY: test clean
