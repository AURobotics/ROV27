#include "phase_switch.h"
#include <stddef.h>
#define STEP_COUNT  6

static const commutation_step_t steps[STEP_COUNT] = 
{
  //high     low      floating rising
  { PHASE_A, PHASE_B, PHASE_C, false },   // step 1
  { PHASE_A, PHASE_C, PHASE_B, true  },   // step 2
  { PHASE_B, PHASE_C, PHASE_A, false },   // step 3
  { PHASE_B, PHASE_A, PHASE_C, true  },   // step 4
  { PHASE_C, PHASE_A, PHASE_B, false },   // step 5
  { PHASE_C, PHASE_B, PHASE_A, true  },   // step 6
};

const commutation_step_t *commutation_get(int step)
{
  // handle of step (1->6)
  if (step < 1 || step >6){
    return NULL;
  }
  // give correct address
  return &steps[step-1];
}