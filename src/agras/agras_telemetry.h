// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#pragma once
#include <string>
#include <rclcpp/rclcpp.hpp>

namespace livox_ros {
struct AgrasOptions;

// Attach observers before starting the sole Agras control socket.
rclcpp::TimerBase::SharedPtr AttachAgrasTelemetry(rclcpp::Node& node, AgrasOptions& options,
                                                  const std::string& frame_id);
}  // namespace livox_ros
