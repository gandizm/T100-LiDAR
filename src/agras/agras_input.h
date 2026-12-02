// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#pragma once

#include <atomic>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include "agras_control.h"
#include "livox_lidar_def.h"

namespace livox_ros {

struct AgrasOptions {
  std::string device_ip = "192.168.1.10";
  std::string bind_ip = "0.0.0.0";
  bool passive = false;
  bool unlock_360 = true;
  bool set_work_mode_1 = true;
  bool preserve_agras_markers = false;
  AgrasPushObserver on_push;
  std::function<void(uint8_t)> on_target;
  std::function<bool(const std::vector<uint8_t>&)> on_discovered;
  std::function<void()> on_disconnected;
};

// Optional settings for the next SDK initialization, scoped to this process.
bool SelectAgrasSdk(const AgrasOptions& options);
void SelectRetailSdk();

// Agras Ethernet transport. Decoding, time selection, framing and ROS publication
// are performed by the upstream Livox callback passed to this constructor.
class AgrasInput {
 public:
  using Callback = std::function<void(uint32_t, LivoxLidarEthernetPacket*)>;
  AgrasInput(const AgrasOptions& options, Callback callback);
  ~AgrasInput();
  void Start();
  void Stop();
  using Task = std::function<void(AgrasControl*)>;
  livox_status Submit(Task task);

  struct StreamEndpoint {
    uint32_t destination_ip;  // IPv4 in network order.
    uint16_t source_port;
    uint16_t destination_port;
  };
  std::optional<StreamEndpoint> ObservedStream(bool imu) const;

 private:
  struct Observation {
    std::atomic<uint64_t> endpoint{0};
    std::atomic<std::chrono::steady_clock::duration::rep> last_packet{0};
  };
  void Receive();
  void MonitorDevice();
  bool ValidPacket(uint8_t* datagram, size_t size, bool imu) const;

  AgrasOptions options_;
  Callback callback_;
  uint32_t device_addr_;
  int points_ = -1;
  int imu_ = -1;
  int control_ = -1;
  std::atomic<bool> running_{false};
  std::atomic<uint64_t> received_{0};
  std::array<Observation, 2> observed_;
  std::thread rx_thread_;
  std::thread control_thread_;
  std::mutex wait_mutex_;
  std::condition_variable wake_;
  std::deque<Task> pending_;
};
}  // namespace livox_ros
