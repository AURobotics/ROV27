// Build step 1: clock + LED blink.
// Pass: LED on PB7 toggles every 500 ms (1 Hz blink). A wrong rate means the clock is wrong.
#include "at32f421.h"
#include "board.h"
#include "clock.h"

#define BLINK_HALF_PERIOD_MS  500

static void led_init(void)
{
  gpio_init_type gpio;

  crm_periph_clock_enable(LED_GPIO_CLK, TRUE);

  gpio_default_para_init(&gpio);
  gpio.gpio_pins = LED_PIN;
  gpio.gpio_mode = GPIO_MODE_OUTPUT;
  gpio.gpio_out_type = GPIO_OUTPUT_PUSH_PULL;
  gpio.gpio_pull = GPIO_PULL_NONE;
  gpio.gpio_drive_strength = GPIO_DRIVE_STRENGTH_MODERATE;
  gpio_init(LED_GPIO, &gpio);
}

int main(void)
{
  clock_init();
  led_init();

  while(1)
  {
    gpio_bits_toggle(LED_GPIO, LED_PIN);
    delay_ms(BLINK_HALF_PERIOD_MS);
  }
}
