// Pin map for the ROV27 ESC, AT32F421C8T7, schematic Rev 1.0 (2026-11-30).
// The only file that knows which pin does what. See ESC_WIKI.md "Our board: MCU pinout".
#ifndef BOARD_H
#define BOARD_H

#include "at32f421.h"

// No crystal on this board (PF0/PF1 unconnected): clock runs from HICK.

// Status LED, active high (LED2 + 330R to GND)
#define LED_GPIO        GPIOB
#define LED_PIN         GPIO_PINS_7
#define LED_GPIO_CLK    CRM_GPIOB_PERIPH_CLOCK

// Gate drive: TMR1. CH1 = phase C, CH2 = phase B, CH3 = phase A (letters reversed!)
// PWM_PHA_H  PA10  TMR1_CH3      PWM_PHA_L  PB1  TMR1_CH3C
// PWM_PHB_H  PA9   TMR1_CH2      PWM_PHB_L  PB0  TMR1_CH2C
// PWM_PHC_H  PA8   TMR1_CH1      PWM_PHC_L  PA7  TMR1_CH1C

// BEMF: CMP1, neutral on + input, floating phase on - input
// NEUTRAL  PA1  CMP1_INP1
// PHA_BEMF PA0  CMP1_INM6    PHB_BEMF PA4  CMP1_INM4    PHC_BEMF PA5  CMP1_INM5

// DShot input: PB4 = TMR3_CH1 (mux 1, RM table 6-2). 220R series + 10k pull-down on board.
#define DSHOT_GPIO         GPIOB
#define DSHOT_PIN          GPIO_PINS_4
#define DSHOT_PIN_SOURCE   GPIO_PINS_SOURCE4
#define DSHOT_PIN_MUX      GPIO_MUX_1
#define DSHOT_GPIO_CLK     CRM_GPIOB_PERIPH_CLOCK

// CURRENT  PA3  ADC1_IN3     V_MEASURE PA6  ADC1_IN6

#endif
