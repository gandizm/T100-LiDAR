// Copyright (c) 2026 gandizm. See LICENSE for non-commercial terms.
#pragma once

#include <cstdint>
#include <memory>
#include "base/command_callback.h"
#include "livox_lidar_api.h"

namespace livox_ros { struct AgrasOptions; }

namespace livox::lidar::agras {
// The original exported SDK API remains the entry point. These hooks select
// Agras and translate commands after the standard SDK has encoded their values.
bool Requested();
bool Start(const char* host_ip);
bool Stop();
bool Active();
bool Select(const livox_ros::AgrasOptions& options);
void SetDiscovery(LivoxLidarInfoChangeCallback cb, void* context);
void SetStatus(LivoxLidarInfoCallback cb, void* context);
livox_status SendCommand(uint32_t handle, uint16_t command, const uint8_t* data,
                         uint16_t length, const std::shared_ptr<CommandCallback>& cb);
livox_status ReportRmc(uint32_t handle, const char* rmc, uint16_t length,
                       LivoxLidarRmcSyncTimeCallBack cb, void* context);
}  // namespace livox::lidar::agras
