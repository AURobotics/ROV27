#include "BNO055.h"
#include "main.h"
#include <stdint.h>

// Read Register
HAL_StatusTypeDef BNO055_ReadRegister(I2C_HandleTypeDef *hi2c, uint8_t reg, uint8_t *data)
{
    return HAL_I2C_Mem_Read(hi2c, BNO055_I2C_ADR, reg,
                            I2C_MEMADD_SIZE_8BIT, data, 1, 100);
}

// Write Register
HAL_StatusTypeDef BNO055_WriteRegister(I2C_HandleTypeDef *hi2c, uint8_t reg, uint8_t *data)
{
    return HAL_I2C_Mem_Write(hi2c, BNO055_I2C_ADR, reg,
                             I2C_MEMADD_SIZE_8BIT, data, 1, 100);
}

// Check Connection
HAL_StatusTypeDef BNO055_CheckConnection(I2C_HandleTypeDef *hi2c)
{
    uint8_t chip_id;

    HAL_StatusTypeDef status =
        BNO055_ReadRegister(hi2c, BNO055_ID, &chip_id);

    if (status != HAL_OK || chip_id != BNO055_ID_VAL)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

// Set Operating Mode
HAL_StatusTypeDef BNO055_setMode(I2C_HandleTypeDef *hi2c, uint8_t mode)
{
    HAL_StatusTypeDef status;

    status = BNO055_WriteRegister(hi2c, BNO055_OPR_MODE, &mode);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    if (mode == BNO055_CONFIG_MODE)
    {
        HAL_Delay(25);
    }
    else
    {
        HAL_Delay(10);
    }

    return HAL_OK;
}

// Set Units
HAL_StatusTypeDef BNO055_units(I2C_HandleTypeDef *hi2c)
{
    uint8_t unit_sel = BNO055_DEF_UNIT;

    HAL_StatusTypeDef status =
        BNO055_WriteRegister(hi2c, BNO055_UNIT_SEL, &unit_sel);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    HAL_Delay(10);

    return HAL_OK;
}

// Set Axis Mapping
HAL_StatusTypeDef BNO055_SetAxisMapping(I2C_HandleTypeDef *hi2c)
{
    uint8_t axis_map_config = BNO055_DEFAULT_AXIS_CONFIG;
    uint8_t axis_map_sign = BNO055_DEFAULT_AXIS_SIGN;

    HAL_StatusTypeDef status;

    // Set Axis Mapping Configuration
    status = BNO055_WriteRegister(hi2c, BNO055_AXIS_MAP_CONFIG, &axis_map_config);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Set Axis Sign Configuration
    status = BNO055_WriteRegister(hi2c, BNO055_AXIS_MAP_SIGN, &axis_map_sign);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

// Initialization
HAL_StatusTypeDef BNO055_init(I2C_HandleTypeDef *hi2c)
{
    HAL_StatusTypeDef status;

    // Step 1: Check Connection
    status = BNO055_CheckConnection(hi2c);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 2: Enter CONFIG MODE
    status = BNO055_setMode(hi2c, BNO055_CONFIG_MODE);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 3: Set Units
    status = BNO055_units(hi2c);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 4: Set Axis Mapping
    status = BNO055_SetAxisMapping(hi2c);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 5: Enter NDOF MODE
    status = BNO055_setMode(hi2c, BNO055_NDOF_MODE);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_ReadEulerAngles(I2C_HandleTypeDef *hi2c,
                                         BNO055_EulerAngles *angles)
{
    uint8_t data[6];

    HAL_StatusTypeDef status;

    status = HAL_I2C_Mem_Read(hi2c, BNO055_I2C_ADR,
                              BNO055_EUL_HEADING_LSB,
                              I2C_MEMADD_SIZE_8BIT,
                              data,
                              6,
                              100);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    angles->heading = (int16_t)((data[1] << 8) | data[0]);

    angles->roll = (int16_t)((data[3] << 8) | data[2]);

    angles->pitch = (int16_t)((data[5] << 8) | data[4]);

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_ReadBodyRates(I2C_HandleTypeDef *hi2c,
                                       BNO055_BodyRates *rates)
{
    uint8_t data[6];

    HAL_StatusTypeDef status;

    status = HAL_I2C_Mem_Read(hi2c,
                              BNO055_I2C_ADR,
                              BNO055_GYR_DATA_X_LSB,
                              I2C_MEMADD_SIZE_8BIT,
                              data,
                              6,
                              100);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    rates->x = (int16_t)((data[1] << 8) | data[0]);

    rates->y = (int16_t)((data[3] << 8) | data[2]);

    rates->z = (int16_t)((data[5] << 8) | data[4]);

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_ReadCalibrationStatus(
    I2C_HandleTypeDef *hi2c,
    BNO055_CalibrationStatus *calib)
{
    uint8_t calib_data;

    HAL_StatusTypeDef status;

    status = BNO055_ReadRegister(hi2c, BNO055_CALIB_STAT, &calib_data);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    calib->system = (calib_data >> 6) & 0x03;

    calib->gyro = (calib_data >> 4) & 0x03;

    calib->accel = (calib_data >> 2) & 0x03;

    calib->mag = calib_data & 0x03;

    return HAL_OK;
}

uint8_t BNO055_IsFullyCalibrated(BNO055_CalibrationStatus *calib)
{
    if (calib->system == 3 &&
        calib->gyro == 3 &&
        calib->accel == 3 &&
        calib->mag == 3)
    {
        return 1;
    }

    return 0;
}

HAL_StatusTypeDef BNO055_ReadCalibrationOffsets(
    I2C_HandleTypeDef *hi2c,
    BNO055_CalibrationOffsets *offsets)
{
    HAL_StatusTypeDef status;

    // Step 1: Enter CONFIG MODE
    status = BNO055_setMode(hi2c, BNO055_CONFIG_MODE);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 2: Read Calibration Offsets
    status = HAL_I2C_Mem_Read(
        hi2c,
        BNO055_I2C_ADR,
        BNO055_CALIB_OFFSET_START,
        I2C_MEMADD_SIZE_8BIT,
        offsets->data,
        BNO055_CALIB_OFFSET_SIZE,
        100
    );

    // Step 3: Return to NDOF MODE
    HAL_StatusTypeDef restore_status =
        BNO055_setMode(hi2c, BNO055_NDOF_MODE);

    if (status != HAL_OK || restore_status != HAL_OK)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_WriteCalibrationOffsets(
    I2C_HandleTypeDef *hi2c,
    BNO055_CalibrationOffsets *offsets)
{
    HAL_StatusTypeDef status;

    // Step 1: Enter CONFIG MODE
    status = BNO055_setMode(hi2c, BNO055_CONFIG_MODE);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 2: Write Calibration Offsets
    status = HAL_I2C_Mem_Write(
        hi2c,
        BNO055_I2C_ADR,
        BNO055_CALIB_OFFSET_START,
        I2C_MEMADD_SIZE_8BIT,
        offsets->data,
        BNO055_CALIB_OFFSET_SIZE,
        100
    );

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    // Step 3: Return to NDOF MODE
    status = BNO055_setMode(hi2c, BNO055_NDOF_MODE);

    if (status != HAL_OK)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_SaveCalibrationToFlash(BNO055_CalibrationOffsets *offsets)
{
    FLASH_EraseInitTypeDef erase;
    uint32_t pageError = 0;
    HAL_StatusTypeDef status;

    uint16_t checksum = 0;

    for (uint8_t i = 0; i < BNO055_CALIB_OFFSET_SIZE; i++)
    {
        checksum += offsets->data[i];
    }

    HAL_FLASH_Unlock();

    erase.TypeErase = FLASH_TYPEERASE_PAGES;
    erase.PageAddress = BNO055_FLASH_ADDRESS;
    erase.NbPages = 1;

    status = HAL_FLASHEx_Erase(&erase, &pageError);

    if (status != HAL_OK)
    {
        HAL_FLASH_Lock();
        return status;
    }

    for (uint8_t i = 0; i < BNO055_CALIB_OFFSET_SIZE; i += 2)
    {
        uint16_t data = offsets->data[i] |
                        ((uint16_t)offsets->data[i + 1] << 8);

        status = HAL_FLASH_Program(
            FLASH_TYPEPROGRAM_HALFWORD,
            BNO055_FLASH_ADDRESS + i,
            data
        );

        if (status != HAL_OK)
        {
            HAL_FLASH_Lock();
            return status;
        }
    }

    status = HAL_FLASH_Program(
        FLASH_TYPEPROGRAM_HALFWORD,
        BNO055_FLASH_MAGIC_ADDRESS,
        BNO055_FLASH_MAGIC
    );

    if (status == HAL_OK)
    {
        status = HAL_FLASH_Program(
            FLASH_TYPEPROGRAM_HALFWORD,
            BNO055_FLASH_CHECK_ADDRESS,
            checksum
        );
    }

    HAL_FLASH_Lock();

    return status;
}

HAL_StatusTypeDef BNO055_LoadCalibrationFromFlash(BNO055_CalibrationOffsets *offsets)
{
    uint16_t magic;
    uint16_t storedChecksum;
    uint16_t calculatedChecksum = 0;

    volatile uint8_t *flashData =
        (volatile uint8_t *)BNO055_FLASH_ADDRESS;

    magic = *(volatile uint16_t *)BNO055_FLASH_MAGIC_ADDRESS;

    storedChecksum = *(volatile uint16_t *)BNO055_FLASH_CHECK_ADDRESS;

    if (magic != BNO055_FLASH_MAGIC)
    {
        return HAL_ERROR;
    }

    for (uint8_t i = 0; i < BNO055_CALIB_OFFSET_SIZE; i++)
    {
        offsets->data[i] = flashData[i];

        calculatedChecksum += offsets->data[i];
    }

    if (calculatedChecksum != storedChecksum)
    {
        return HAL_ERROR;
    }

    return HAL_OK;
}

HAL_StatusTypeDef BNO055_CalibrationTask(
    I2C_HandleTypeDef *hi2c,
    uint8_t *saved)
{
    BNO055_CalibrationStatus calib;
    BNO055_CalibrationOffsets offsets;

    HAL_StatusTypeDef status;

    if (*saved == 1)
    {
        return HAL_OK;
    }

    status = BNO055_ReadCalibrationStatus(hi2c, &calib);

    if (status != HAL_OK)
    {
        return status;
    }

    if (BNO055_IsFullyCalibrated(&calib))
    {
        status = BNO055_ReadCalibrationOffsets(hi2c, &offsets);

        if (status != HAL_OK)
        {
            return status;
        }

        status = BNO055_SaveCalibrationToFlash(&offsets);

        if (status == HAL_OK)
        {
            *saved = 1;
        }
    }

    return status;
}