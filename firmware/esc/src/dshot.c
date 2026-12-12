// DShot capture on TMR3_CH1 (PB4) with DMA1 channel 4.
//
// TMR3 runs in subordinate reset mode, reset by every edge on CH1 (C1INC), and CH1
// captures on both edges. So each capture is the duration of the level that just ended.
// DMA copies 32 captures (one frame) into capture_buf, then the DMA-complete interrupt decodes it.
//
// Frame sync: CH2 is a plain compare at DSHOT_IDLE_GAP_US. Because the counter restarts on
// every edge, the compare only fires when the line has been quiet that long, i.e. between
// frames. That interrupt re-arms the DMA, so the next capture is always bit 0's rising edge.
// A capture that starts mid-frame fails the timing check and is simply dropped.
#include "dshot.h"
#include "at32f421.h"
#include "board.h"
#include "clock.h"
#include "config.h"

#define DSHOT_DMA_CHANNEL   DMA1_CHANNEL4        // fixed mapping for TMR3_CH1 (RM table 9-3)
#define DSHOT_DMA_FDT_FLAG  DMA1_FDT4_FLAG
#define DSHOT_DMA_IRQn      DMA1_Channel5_4_IRQn

#define IDLE_GAP_TICKS      (DSHOT_IDLE_GAP_US * TICKS_PER_US)
#define MIN_BIT_TICKS       ((uint16_t)(DSHOT_MIN_BIT_NS * TICKS_PER_US / 1000u))
#define MAX_BIT_TICKS       ((uint16_t)(DSHOT_MAX_BIT_NS * TICKS_PER_US / 1000u))

static uint16_t capture_buf[DSHOT_CAPTURE_COUNT];

// Written by the DMA ISR, read by the main loop with interrupts disabled.
static dshot_frame_t latest_frame;
static volatile bool frame_fresh;
static volatile uint32_t last_frame_ms;
static dshot_stats_t stats;

static void capture_rearm(void)
{
  dma_channel_enable(DSHOT_DMA_CHANNEL, FALSE);
  // drop any capture request left over from before the gap
  tmr_dma_request_enable(TMR3, TMR_C1_DMA_REQUEST, FALSE);
  dma_flag_clear(DSHOT_DMA_FDT_FLAG);
  dma_data_number_set(DSHOT_DMA_CHANNEL, DSHOT_CAPTURE_COUNT);
  dma_channel_enable(DSHOT_DMA_CHANNEL, TRUE);
  tmr_dma_request_enable(TMR3, TMR_C1_DMA_REQUEST, TRUE);
}

static void gpio_config(void)
{
  gpio_init_type gpio;

  crm_periph_clock_enable(DSHOT_GPIO_CLK, TRUE);

  gpio_default_para_init(&gpio);
  gpio.gpio_pins = DSHOT_PIN;
  gpio.gpio_mode = GPIO_MODE_MUX;
  gpio.gpio_pull = GPIO_PULL_NONE;   // board has a 10k pull-down (R16)
  gpio_init(DSHOT_GPIO, &gpio);
  gpio_pin_mux_config(DSHOT_GPIO, DSHOT_PIN_SOURCE, DSHOT_PIN_MUX);
}

static void dma_config(void)
{
  dma_init_type dma;

  crm_periph_clock_enable(CRM_DMA1_PERIPH_CLOCK, TRUE);

  dma_reset(DSHOT_DMA_CHANNEL);
  dma_default_para_init(&dma);
  dma.peripheral_base_addr = (uint32_t)&TMR3->c1dt;
  dma.memory_base_addr = (uint32_t)capture_buf;
  dma.direction = DMA_DIR_PERIPHERAL_TO_MEMORY;
  dma.buffer_size = DSHOT_CAPTURE_COUNT;
  dma.peripheral_inc_enable = FALSE;
  dma.memory_inc_enable = TRUE;
  dma.peripheral_data_width = DMA_PERIPHERAL_DATA_WIDTH_HALFWORD;
  dma.memory_data_width = DMA_MEMORY_DATA_WIDTH_HALFWORD;
  dma.loop_mode_enable = FALSE;
  dma.priority = DMA_PRIORITY_HIGH;
  dma_init(DSHOT_DMA_CHANNEL, &dma);

  dma_interrupt_enable(DSHOT_DMA_CHANNEL, DMA_FDT_INT, TRUE);
  nvic_irq_enable(DSHOT_DMA_IRQn, IRQ_PRIO_DSHOT_DMA, 0);
}

static void timer_config(void)
{
  tmr_input_config_type ic;
  tmr_output_config_type oc;

  crm_periph_clock_enable(CRM_TMR3_PERIPH_CLOCK, TRUE);

  // full 16-bit range, no prescaler: 120 ticks per us, wraps after 546 us
  tmr_base_init(TMR3, 0xFFFF, 0);

  // CH1: capture on both edges
  tmr_input_default_para_init(&ic);
  ic.input_channel_select = TMR_SELECT_CHANNEL_1;
  ic.input_polarity_select = TMR_INPUT_BOTH_EDGE;
  ic.input_mapped_select = TMR_CC_CHANNEL_MAPPED_DIRECT;
  ic.input_filter_value = DSHOT_INPUT_FILTER;
  tmr_input_channel_init(TMR3, &ic, TMR_CHANNEL_INPUT_DIV_1);

  // counter resets on every CH1 edge
  tmr_trigger_input_select(TMR3, TMR_SUB_INPUT_SEL_C1INC);
  tmr_sub_mode_select(TMR3, TMR_SUB_RESET_MODE);

  // CH2: internal compare only (no pin), fires after IDLE_GAP_TICKS without an edge
  tmr_output_default_para_init(&oc);
  tmr_output_channel_config(TMR3, TMR_SELECT_CHANNEL_2, &oc);
  tmr_channel_value_set(TMR3, TMR_SELECT_CHANNEL_2, IDLE_GAP_TICKS);

  tmr_flag_clear(TMR3, TMR_C2_FLAG);
  tmr_interrupt_enable(TMR3, TMR_C2_INT, TRUE);
  nvic_irq_enable(TMR3_GLOBAL_IRQn, IRQ_PRIO_DSHOT_IDLE, 0);

  tmr_counter_enable(TMR3, TRUE);
}

void dshot_init(void)
{
  gpio_config();
  dma_config();
  timer_config();
}

bool dshot_read(dshot_frame_t *out)
{
  bool fresh;

  __disable_irq();
  *out = latest_frame;
  fresh = frame_fresh;
  frame_fresh = false;
  __enable_irq();

  return fresh;
}

uint32_t dshot_last_frame_ms(void)
{
  return last_frame_ms;
}

void dshot_get_stats(dshot_stats_t *out)
{
  __disable_irq();
  *out = stats;
  __enable_irq();
}

// Line idle: re-arm capture for the next frame.
void TMR3_GLOBAL_IRQHandler(void)
{
  if(tmr_interrupt_flag_get(TMR3, TMR_C2_FLAG) != RESET)
  {
    tmr_flag_clear(TMR3, TMR_C2_FLAG);
    capture_rearm();
  }
}

// 32 edges captured: decode one frame.
void DMA1_Channel5_4_IRQHandler(void)
{
  uint16_t raw;
  uint16_t bit_ticks;
  dshot_frame_t frame;

  if(dma_interrupt_flag_get(DSHOT_DMA_FDT_FLAG) == RESET)
  {
    return;
  }
  dma_flag_clear(DSHOT_DMA_FDT_FLAG);
  dma_channel_enable(DSHOT_DMA_CHANNEL, FALSE);   // wait for the next idle gap

  if(!dshot_widths_to_raw(capture_buf, MIN_BIT_TICKS, MAX_BIT_TICKS, &raw, &bit_ticks))
  {
    stats.timing_errors++;
    return;
  }

  if(!dshot_parse(raw, &frame))
  {
    stats.crc_errors++;   // never act on, or reset the failsafe for, a bad frame
    return;
  }

  latest_frame = frame;
  frame_fresh = true;
  last_frame_ms = millis();
  stats.good_frames++;
  stats.bitrate_kbps = (uint16_t)(TIMER_CLOCK_HZ / 1000u / bit_ticks);
}
