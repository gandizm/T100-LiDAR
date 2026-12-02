// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#pragma once
#include <atomic>
#include <cstdint>
#include <vector>
#include <netinet/in.h>

namespace livox_ros {

// The Agras control socket is used by the device monitor only.
class AgrasControl {
 public:
  AgrasControl(int socket_fd, uint32_t device_addr);
  uint8_t ReadState(uint32_t key);
  void Configure(uint8_t current_target, bool unlock, bool mode_one,
                 const std::atomic<bool>& running);

 private:
  std::vector<uint8_t> Request(uint8_t command_id, const std::vector<uint8_t>& payload);
  uint8_t ReadRoi();
  void SetRoi(uint8_t mask);
  void SetTarget(uint8_t state);
  int fd_;
  sockaddr_in destination_{};
  uint16_t sequence_ = 0;
};
}  // namespace livox_ros
