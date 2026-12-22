/* No gas sensor fitted: always "no reading" (an open ADC pin would report a random voltage). */
#include "gas_src.h"

int gas_src_init(void)
{
	return 0;
}

int gas_src_read_mv(int *module_mv)
{
	*module_mv = -1;
	return 0;
}
