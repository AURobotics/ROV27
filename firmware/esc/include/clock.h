#ifndef CLOCK_H
#define CLOCK_H

#include <stdint.h>

// 120 MHz system clock from the internal 8 MHz HICK, plus a 1 ms SysTick.
void     clock_init(void);
uint32_t millis(void);
void     delay_ms(uint32_t ms);

#endif
