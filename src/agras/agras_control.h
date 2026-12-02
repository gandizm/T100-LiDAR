// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#pragma once
#include <atomic>
#include <array>
#include <cstdint>
#include <functional>
#include <vector>
#include <netinet/in.h>

namespace livox_ros {

using AgrasPushObserver = std::function<void(uint8_t, uint8_t, const uint8_t*, size_t)>;

struct AgrasDestination {
  std::array<uint8_t, 4> ip;  // IPv4 octets in network order.
  uint16_t port;
};

// The Agras control socket is used by the device monitor only.
class AgrasControl {
 public:
  AgrasControl(int socket_fd, uint32_t device_addr, AgrasPushObserver on_push = {});
  uint8_t ReadState(uint32_t key);
  void ReceivePush(int timeout_ms);
  std::vector<uint8_t> Read(uint32_t uid, unsigned size);
  std::array<AgrasDestination, 2> ReadStreamDestinations();
  void Write(uint32_t uid, const std::vector<uint8_t>& value);
  void SetRoi(uint8_t mask);
  void SetTarget(uint8_t state);
  bool VerifiedFirmware();
  void Reboot();
  void ReportUtc(uint64_t edge_us);
  void Configure(uint8_t current_target, bool unlock, bool mode_one,
                 const std::atomic<bool>& running);

 private:
  using Buffer = std::array<uint8_t, 1024>;
  size_t ReceiveFrame(Buffer& buf, int timeout_ms);
  void Send(const std::vector<uint8_t>& frame);
  std::vector<uint8_t> Request(uint8_t command_id, const std::vector<uint8_t>& payload,
                               uint8_t command_set = 0x32);
  uint8_t ReadRoi();
  int fd_;
  sockaddr_in destination_{};
  uint16_t sequence_ = 0;
  AgrasPushObserver on_push_;
};
}  // namespace livox_ros
