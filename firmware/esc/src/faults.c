// Cortex-M fault handlers. Spin here so a debugger can show where it died.
// Later: force all gate outputs off before spinning.

void HardFault_Handler(void)
{
  while(1)
  {
  }
}

void MemManage_Handler(void)
{
  while(1)
  {
  }
}

void BusFault_Handler(void)
{
  while(1)
  {
  }
}

void UsageFault_Handler(void)
{
  while(1)
  {
  }
}
