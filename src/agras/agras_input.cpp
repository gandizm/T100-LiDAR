// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#include "agras_input.h"
#include "agras_control.h"

#include <arpa/inet.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <array>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <utility>

namespace livox_ros {
namespace {
constexpr size_t kHeaderSize = offsetof(LivoxLidarEthernetPacket, data);
static_assert(kHeaderSize == 36, "Agras uses the Livox 36-byte measurement header");
constexpr size_t kPointBytes = 14;

uint32_t Address(const std::string& value) {
  in_addr addr{};
  if (inet_pton(AF_INET, value.c_str(), &addr) != 1) {
    throw std::invalid_argument("Invalid Agras IPv4 address: " + value);
  }
  return addr.s_addr;
}

int OpenSocket(uint32_t addr, uint16_t port, int buffer_size) {
  const int fd = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, 0);
  if (fd < 0) throw std::runtime_error(std::strerror(errno));
  sockaddr_in local{};
  local.sin_family = AF_INET;
  local.sin_addr.s_addr = addr;
  local.sin_port = htons(port);
  if (buffer_size > 0) setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &buffer_size, sizeof(buffer_size));
  if (bind(fd, reinterpret_cast<sockaddr*>(&local), sizeof(local)) != 0) {
    const std::string error = std::strerror(errno);
    close(fd);
    throw std::runtime_error("Agras UDP bind to port " + std::to_string(port) + ": " + error);
  }
  return fd;
}

uint32_t ImuChecksum(const uint8_t* data, size_t size) {
  uint32_t crc = ~uint32_t{0};
  for (size_t i = 0; i < size; ++i) {
    crc ^= data[i];
    for (unsigned bit = 0; bit < 8; ++bit) {
      crc = (crc >> 1) ^ ((crc & 1u) ? 0xedb88320u : 0u);
    }
  }
  return ~crc;
}

void NormalizeDirections(uint8_t* record, uint16_t count) {
  for (unsigned i = 0; i < count; ++i, record += kPointBytes) {
    const uint8_t reflectivity = record[12];
    const uint8_t tag = record[13];
    const bool shell_tag = tag == 0x47 || tag == 0x87 || tag == 0xc7;
    if (reflectivity != 0 && (reflectivity > 32 || !shell_tag)) continue;

    int32_t xyz[3];
    std::memcpy(xyz, record, sizeof(xyz));
    const double x = xyz[0], y = xyz[1], z = xyz[2];
    const double mm2 = x*x + y*y + z*z;
    // The measured positive-intensity shell occupies a narrower range than zero returns.
    const double min_mm = reflectivity == 0 ? 199990.0 : 199996.0;
    const double max_mm = reflectivity == 0 ? 200010.0 : 200000.0;
    if (mm2 >= min_mm * min_mm && mm2 <= max_mm * max_mm) {
      std::memset(record, 0, sizeof(xyz));
    }
  }
}
}  // namespace

AgrasInput::AgrasInput(const AgrasOptions& options, Callback callback)
    : options_(options), callback_(std::move(callback)), device_addr_(Address(options.device_ip)) {}

AgrasInput::~AgrasInput() { Stop(); }

void AgrasInput::Start() {
  if (running_.load()) return;
  const uint32_t addr = Address(options_.bind_ip);
  try {
    points_ = OpenSocket(addr, 60001, 8*1024*1024);
    imu_ = OpenSocket(addr, 60003, 2*1024*1024);
    if (!options_.passive && (options_.unlock_360 || options_.set_work_mode_1)) {
      control_ = OpenSocket(addr, 0, 0);
    }
    running_ = true;
    rx_thread_ = std::thread(&AgrasInput::Receive, this);
    if (control_ >= 0) control_thread_ = std::thread(&AgrasInput::MonitorDevice, this);
  } catch (...) {
    Stop();
    throw;
  }
  std::fprintf(stderr, "Agras UDP listening for %s on 60001/60003 (official Livox data path)\n",
               options_.device_ip.c_str());
}

void AgrasInput::Stop() {
  running_ = false;
  wake_.notify_all();
  if (control_thread_.joinable()) control_thread_.join();
  if (rx_thread_.joinable()) rx_thread_.join();
  for (auto* fd : {&control_, &imu_, &points_}) {
    if (*fd >= 0) { close(*fd); *fd = -1; }
  }
}

bool AgrasInput::ValidPacket(uint8_t* datagram, size_t size, bool imu) const {
  if (size < kHeaderSize) return false;
  auto* packet = reinterpret_cast<LivoxLidarEthernetPacket*>(datagram);
  if (packet->version != 1 || packet->length != size || packet->time_type > 2) return false;
  if (imu) {
    if (packet->data_type != kLivoxLidarImuData || packet->dot_num != 1 ||
        size != kHeaderSize + 6*sizeof(float) ||
        packet->crc32 != ImuChecksum(datagram + 28, size - 28)) return false;
    float axes[6];
    std::memcpy(axes, packet->data, sizeof(axes));
    for (float axis : axes) if (!std::isfinite(axis)) return false;
  } else {
    if (packet->data_type != kLivoxLidarCartesianCoordinateHighData || !packet->dot_num ||
        size != kHeaderSize + kPointBytes*packet->dot_num) return false;
    if (!options_.preserve_agras_markers) NormalizeDirections(packet->data, packet->dot_num);
  }
  return true;
}

void AgrasInput::Receive() {
  pollfd ports[] = {{points_, POLLIN, 0}, {imu_, POLLIN, 0}};
  alignas(8) std::array<uint8_t, 2048> data;
  while (running_.load()) {
    if (poll(ports, 2, 100) <= 0) continue;
    for (const auto& p : ports) {
      if (!(p.revents & POLLIN)) continue;
      sockaddr_in source{};
      socklen_t len = sizeof(source);
      const ssize_t n = recvfrom(p.fd, data.data(), data.size(), MSG_TRUNC,
                                 reinterpret_cast<sockaddr*>(&source), &len);
      if (n < 0 || size_t(n) > data.size() || source.sin_addr.s_addr != device_addr_) continue;
      if (!ValidPacket(data.data(), size_t(n), p.fd == imu_)) continue;
      ++received_;
      callback_(device_addr_, reinterpret_cast<LivoxLidarEthernetPacket*>(data.data()));
    }
  }
}

void AgrasInput::MonitorDevice() {
  AgrasControl control(control_, device_addr_);
  bool reachable = false;
  bool configured = false;
  unsigned attempts = 0;
  std::chrono::steady_clock::time_point retry_after{};
  uint64_t previous_packets = received_.load();
  while (running_.load()) {
    // Presence probes are control-plane only. No packet or timestamp is gated by them.
    try {
      const uint8_t target = control.ReadState(3);
      reachable = true;
      if (!configured && attempts < 3 && running_.load() &&
          std::chrono::steady_clock::now() >= retry_after) {
        ++attempts;
        try {
          control.Configure(target, options_.unlock_360, options_.set_work_mode_1, running_);
          configured = true;
          std::fprintf(stderr, "Agras online: requested scan settings verified (full view=%d, mode 1=%d)\n",
                       options_.unlock_360, options_.set_work_mode_1);
        } catch (const std::exception& e) {
          retry_after = std::chrono::steady_clock::now() + std::chrono::seconds(2 * attempts);
          std::fprintf(stderr, "Agras configuration attempt %u/3 failed: %s\n", attempts, e.what());
        }
      }
    } catch (const std::exception& e) {
      if (reachable && received_.load() == previous_packets) {
        reachable = false;
        configured = false;
        attempts = 0;
        retry_after = {};
        std::fprintf(stderr, "Agras offline (%s); listening for its return\n", e.what());
      }
    }
    previous_packets = received_.load();
    std::unique_lock<std::mutex> lock(wait_mutex_);
    wake_.wait_for(lock, std::chrono::seconds(1), [this] { return !running_.load(); });
  }
}
}  // namespace livox_ros
