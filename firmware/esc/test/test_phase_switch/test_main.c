#include <stddef.h>
#include <unity.h>
#include "phase_switch.h"

void setUp(void) {}      // Unity needs these two, even if they're empty
void tearDown(void) {}

static void test_step_1(void)
{
  const commutation_step_t *s = commutation_get(1);
  TEST_ASSERT_NOT_NULL(s);
  TEST_ASSERT_EQUAL(PHASE_A, s->high);
  TEST_ASSERT_EQUAL(PHASE_B, s->low);
  TEST_ASSERT_EQUAL(PHASE_C, s->floating);
  TEST_ASSERT_FALSE(s->rising);
}

static void test_step_6(void)
{
  const commutation_step_t *s = commutation_get(6);
  TEST_ASSERT_NOT_NULL(s);
  TEST_ASSERT_EQUAL(PHASE_C, s->high);
  TEST_ASSERT_EQUAL(PHASE_B, s->low);
  TEST_ASSERT_EQUAL(PHASE_A, s->floating);
  TEST_ASSERT_TRUE(s->rising);
}

static void test_bad_steps(void)
{
  TEST_ASSERT_NULL(commutation_get(0));
  TEST_ASSERT_NULL(commutation_get(7));
}

int main(void)
{
  UNITY_BEGIN();
  RUN_TEST(test_step_1);
  RUN_TEST(test_step_6);
  RUN_TEST(test_bad_steps);
  return UNITY_END();
}