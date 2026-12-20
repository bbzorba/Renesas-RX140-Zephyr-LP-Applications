/* Internal RX140 S12AD 12-bit ADC (AVCC0 = 3.3 V reference), channel CONFIG_APP_GAS_ADC_CHANNEL. */
#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/kernel.h>

#include "gas_logic.h"
#include "gas_src.h"

#if DT_NODE_HAS_STATUS(DT_NODELABEL(adc), okay)
#define ADC_VREF_MV DT_PROP(DT_NODELABEL(adc), vref_mv)
static const struct device *const adc_dev = DEVICE_DT_GET(DT_NODELABEL(adc));
#else
#error "adc node not enabled in the overlay"
#endif

static uint16_t sample;

int gas_src_init(void)
{
	const struct adc_channel_cfg cfg = {
		.gain = ADC_GAIN_1,
		.reference = ADC_REF_INTERNAL,
		.acquisition_time = ADC_ACQ_TIME_DEFAULT,
		.channel_id = CONFIG_APP_GAS_ADC_CHANNEL,
	};

	if (!device_is_ready(adc_dev)) {
		return -ENODEV;
	}
	return adc_channel_setup(adc_dev, &cfg);
}

int gas_src_read_mv(int *module_mv)
{
	const struct adc_sequence seq = {
		.channels = BIT(CONFIG_APP_GAS_ADC_CHANNEL),
		.buffer = &sample,
		.buffer_size = sizeof(sample),
		.resolution = 12,
	};
	int ret = adc_read(adc_dev, &seq);
	int mv;

	if (ret != 0) {
		return ret;
	}
	mv = gas_scale_mv(gas_raw_to_mv(sample, ADC_VREF_MV), CONFIG_APP_GAS_DIV_TOP_OHM,
			  CONFIG_APP_GAS_DIV_BOTTOM_OHM);
	if (mv < 0) {
		return -EINVAL;
	}
	*module_mv = mv;
	return 0;
}
