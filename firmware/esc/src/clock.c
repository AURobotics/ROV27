#include "clock.h"
#include "at32f421.h"

static volatile uint32_t ms_ticks;

// sclk = HICK / 2 * 30 = 4 MHz * 30 = 120 MHz. AHB, APB1, APB2 all undivided.
static void system_clock_config(void)
{
  crm_reset();

  // 120 MHz needs 3 flash wait cycles
  flash_psr_set(FLASH_WAIT_CYCLE_3);

  crm_clock_source_enable(CRM_CLOCK_SOURCE_HICK, TRUE);
  while(crm_flag_get(CRM_HICK_STABLE_FLAG) != SET)
  {
  }

  crm_pll_config(CRM_PLL_SOURCE_HICK, CRM_PLL_MULT_30);
  crm_clock_source_enable(CRM_CLOCK_SOURCE_PLL, TRUE);
  while(crm_flag_get(CRM_PLL_STABLE_FLAG) != SET)
  {
  }

  crm_ahb_div_set(CRM_AHB_DIV_1);
  crm_apb2_div_set(CRM_APB2_DIV_1);
  crm_apb1_div_set(CRM_APB1_DIV_1);

  // auto step mode ramps the clock up gradually during the switch
  crm_auto_step_mode_enable(TRUE);
  crm_sysclk_switch(CRM_SCLK_PLL);
  while(crm_sysclk_switch_status_get() != CRM_SCLK_PLL)
  {
  }
  crm_auto_step_mode_enable(FALSE);

  system_core_clock_update();
}

void clock_init(void)
{
  system_clock_config();

  systick_clock_source_config(SYSTICK_CLOCK_SOURCE_AHBCLK_NODIV);
  SysTick_Config(system_core_clock / 1000);
}

uint32_t millis(void)
{
  return ms_ticks;
}

void delay_ms(uint32_t ms)
{
  uint32_t start = ms_ticks;
  while((ms_ticks - start) < ms)
  {
  }
}

void SysTick_Handler(void)
{
  ms_ticks++;
}
