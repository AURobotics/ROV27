// Tunables. Every number here carries its unit in the name.
#ifndef CONFIG_H
#define CONFIG_H

// Clocks (see clock.c): APB1 undivided, so TMR3 counts at the system clock
#define TIMER_CLOCK_HZ            120000000u
#define TICKS_PER_US              (TIMER_CLOCK_HZ / 1000000u)

// DShot input
// Accepted bit periods: DShot600 (1.67 us) down to DShot150 (6.67 us), with 25% margin.
#define DSHOT_MIN_BIT_NS          1250u
#define DSHOT_MAX_BIT_NS          8300u
// Line low this long = gap between frames. Must be longer than any level inside a frame
// (DShot150 '0' low time is 4.2 us) and shorter than the sender's gap between frames.
#define DSHOT_IDLE_GAP_US         10u
// TMR3 input filter, 0 = off. Raise if CRC errors appear on a noisy line.
#define DSHOT_INPUT_FILTER        0u

// Interrupt priorities (0 = highest). Wiki order: TMR1 break, commutation, comparator, DShot.
#define IRQ_PRIO_DSHOT_DMA        3u
#define IRQ_PRIO_DSHOT_IDLE       4u

#endif
