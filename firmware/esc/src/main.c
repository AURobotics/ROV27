// Build step 2: DShot decoder.
// LED solid = CRC-good frames arriving; LED blinking at 1 Hz = no valid signal.
// Watch g_frame and g_stats in the debugger while sweeping the throttle.
#include "at32f421.h"
#include "board.h"
#include "clock.h"
#include "dshot.h"

#define BLINK_HALF_PERIOD_MS  500
#define SIGNAL_TIMEOUT_MS     100

dshot_frame_t g_frame;
dshot_stats_t g_stats;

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
  nvic_priority_group_config(NVIC_PRIORITY_GROUP_4);
  clock_init();
  led_init();
  dshot_init();

  uint32_t last_blink_ms = 0;

  while(1)
  {
    dshot_read(&g_frame);
    dshot_get_stats(&g_stats);

    bool signal_ok = (g_stats.good_frames > 0) &&
                     (millis() - dshot_last_frame_ms() < SIGNAL_TIMEOUT_MS);

    if(signal_ok)
    {
      gpio_bits_set(LED_GPIO, LED_PIN);
    }
    else if(millis() - last_blink_ms >= BLINK_HALF_PERIOD_MS)
    {
      last_blink_ms = millis();
      gpio_bits_toggle(LED_GPIO, LED_PIN);
    }
  }
}
