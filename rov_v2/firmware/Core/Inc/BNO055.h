#ifndef BNO055_H
#define BNO055_H
#include "main.h"
#include <stdint.h>
#define BNO055_I2C_ADR (0x28 << 1)
#define BNO055_ID 0X00
#define BNO055_ID_VAL 0XA0

#define BNO055_OPR_MODE 0X3D

#define BNO055_CONFIG_MODE 0X00
#define BNO055_IMU_MODE 0X08
#define BNO055_NDOF_MODE 0X0C

#define BNO055_UNIT_SEL 0X3B
#define BNO055_DEF_UNIT 0X00

#define BNO055_AXIS_MAP_CONFIG 0x41     // default axis mapping configuration
#define BNO055_AXIS_MAP_SIGN 0x42       // default axis sign configuration
#define BNO055_DEFAULT_AXIS_CONFIG 0x24 // Default axis mapping configuration
#define BNO055_DEFAULT_AXIS_SIGN 0x00   // Default axis sign configuration

#define BNO055_EUL_HEADING_LSB 0x1A
#define BNO055_EUL_ROLL_LSB 0x1C
#define BNO055_EUL_PITCH_LSB 0x1E

#define BNO055_GYR_DATA_X_LSB 0x14

#define BNO055_CALIB_STAT  0x35
#define BNO055_CALIB_OFFSET_START  0x55
#define BNO055_CALIB_OFFSET_SIZE   22

#define BNO055_FLASH_ADDRESS 0x0800FC00
#define BNO055_FLASH_ADDRESS       0x0800FC00UL
#define BNO055_FLASH_MAGIC         0xB055
#define BNO055_FLASH_MAGIC_ADDRESS (BNO055_FLASH_ADDRESS + 22)
#define BNO055_FLASH_CHECK_ADDRESS (BNO055_FLASH_ADDRESS + 24)
#define BNO055_FLASH_MAGIC_ADDRESS (BNO055_FLASH_ADDRESS + BNO055_CALIB_OFFSET_SIZE)

typedef struct   //el aulerangles
{
    int16_t heading;
    int16_t pitch;
    int16_t roll;
} BNO055_EulerAngles;

typedef struct //bodyrates
{
    int16_t x;
    int16_t y;
    int16_t z;
} BNO055_BodyRates;

typedef struct
{
    uint8_t system;
    uint8_t gyro;
    uint8_t accel;
    uint8_t mag;
} BNO055_CalibrationStatus;

typedef struct
{
    uint8_t data[BNO055_CALIB_OFFSET_SIZE];
} BNO055_CalibrationOffsets;

HAL_StatusTypeDef BNO055_ReadRegister(I2C_HandleTypeDef *hi2c, uint8_t reg, uint8_t *data);
HAL_StatusTypeDef BNO055_WriteRegister(I2C_HandleTypeDef *hi2c, uint8_t reg, uint8_t *data);
HAL_StatusTypeDef BNO055_CheckConnection(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef BNO055_setMode(I2C_HandleTypeDef *hi2c, uint8_t mode);
HAL_StatusTypeDef BNO055_init(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef BNO055_units(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef BNO055_SetAxisMapping(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef BNO055_ReadEulerAngles(I2C_HandleTypeDef *hi2c, BNO055_EulerAngles *angles);
HAL_StatusTypeDef BNO055_ReadBodyRates(I2C_HandleTypeDef *hi2c,BNO055_BodyRates *rates);
HAL_StatusTypeDef BNO055_ReadCalibrationStatus(I2C_HandleTypeDef *hi2c,BNO055_CalibrationStatus *calib);
uint8_t BNO055_IsFullyCalibrated(BNO055_CalibrationStatus *calib);
HAL_StatusTypeDef BNO055_ReadCalibrationOffsets(I2C_HandleTypeDef *hi2c,BNO055_CalibrationOffsets *offsets);
HAL_StatusTypeDef BNO055_WriteCalibrationOffsets(I2C_HandleTypeDef *hi2c,BNO055_CalibrationOffsets *offsets);
HAL_StatusTypeDef BNO055_SaveCalibrationToFlash(BNO055_CalibrationOffsets *offsets);
HAL_StatusTypeDef BNO055_LoadCalibrationFromFlash(BNO055_CalibrationOffsets *offsets);
HAL_StatusTypeDef BNO055_CalibrationTask(I2C_HandleTypeDef *hi2c, uint8_t *saved);

#endif