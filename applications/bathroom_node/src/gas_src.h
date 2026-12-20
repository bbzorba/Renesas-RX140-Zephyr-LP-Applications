/* Gas sensor source abstraction. Returns the module-side voltage (AO, mV). */
#ifndef GAS_SRC_H
#define GAS_SRC_H

int gas_src_init(void);
/* 0 on success (*module_mv >= 0), negative errno on failure */
int gas_src_read_mv(int *module_mv);

#endif
