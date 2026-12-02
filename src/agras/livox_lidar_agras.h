// Copyright (c) 2026 gandizm. See LICENSE for non-commercial terms.
#pragma once
#include "livox_lidar_api.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  uint8_t gyro_rad_s_le[12];  /* Three little-endian IEEE-754 float32 values. */
  uint8_t accel_g_le[12];
} LivoxAgrasImuBias;

typedef void (*LivoxAgrasBiasCallback)(livox_status status, uint32_t handle,
                                     const LivoxAgrasImuBias* bias, void* context);

livox_status LivoxAgrasReadImuBias(uint32_t handle, LivoxAgrasBiasCallback callback, void* context);

/* Save the result of LivoxAgrasReadImuBias before calling. Apply a measured
 * stationary residual (rad/s) only if the saved gyro bytes still match.
 * The firmware, target and actual work state are checked before writing.
 * On callback success the returned value is the verified device readback. */
livox_status LivoxAgrasApplyGyroResidual(uint32_t handle, uint8_t work_state,
    const uint8_t expected_gyro_le[12], const float residual_rad_s[3],
    LivoxAgrasBiasCallback callback, void* context);

/* Agras device states (1 and 2) are independent of the retail work-mode enum. */
livox_status LivoxAgrasSetWorkState(uint32_t handle, uint8_t work_state,
    LivoxLidarAsyncControlCallback callback, void* context);

#ifdef __cplusplus
}
#endif
