// 6-step commutation table: which phase is high, low and floating in each step.
// Pure logic, no hardware access, so it can be tested on the PC.
#ifndef COMMUTATION_H
#define COMMUTATION_H

#include <stdbool.h>

// one motor wire.
typedef enum // 3-phase identification
{
  PHASE_A, 
  PHASE_B,
  PHASE_C
} phase_t;

// What the three wires do during one step.
typedef struct
{
  phase_t high;      // connected to battery + (PWM)
  phase_t low;       // connected to ground
  phase_t floating;  // not driven: BEMF is measured here
  bool    rising;    // true if the floating phase's BEMF crosses neutral going up
} commutation_step_t;

// Returns step 1..6, or NULL for any other number.
const commutation_step_t *commutation_get(int step);

#endif