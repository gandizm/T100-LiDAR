// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#include "agras_input.h"
#include "agras_control.h"

#include <arpa/inet.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#include <algorithm>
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
constexpr uint16_t kPointsPort = 60001, kImuPort = 60003;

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
  if (buffer_size > 0) {
    setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &buffer_size, sizeof(buffer_size));
    const int enabled = 1;
    if (setsockopt(fd, IPPROTO_IP, IP_PKTINFO, &enabled, sizeof(enabled)) != 0) {
      const std::string error = std::strerror(errno);
      close(fd);
      throw std::runtime_error("Agras UDP receive metadata: " + error);
    }
  }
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
    points_ = OpenSocket(addr, kPointsPort, 8*1024*1024);
    imu_ = OpenSocket(addr, kImuPort, 2*1024*1024);
    if (!options_.passive) {
      control_ = OpenSocket(addr, 0, 0);
    }
    running_ = true;
    rx_thread_ = std::thread(&AgrasInput::Receive, this);
    control_thread_ = std::thread(&AgrasInput::MonitorDevice, this);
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
      iovec io{data.data(), data.size()};
      alignas(cmsghdr) char ancillary[CMSG_SPACE(sizeof(in_pktinfo))];
      msghdr msg{};
      msg.msg_name = &source;
      msg.msg_namelen = sizeof(source);
      msg.msg_iov = &io;
      msg.msg_iovlen = 1;
      msg.msg_control = ancillary;
      msg.msg_controllen = sizeof(ancillary);
      const ssize_t n = recvmsg(p.fd, &msg, MSG_TRUNC);
      if (n < 0 || size_t(n) > data.size() || source.sin_addr.s_addr != device_addr_) continue;
      const bool is_imu = p.fd == imu_;
      if (!ValidPacket(data.data(), size_t(n), is_imu)) continue;
      for (auto* cmsg = CMSG_FIRSTHDR(&msg); cmsg; cmsg = CMSG_NXTHDR(&msg, cmsg)) {
        if (cmsg->cmsg_level != IPPROTO_IP || cmsg->cmsg_type != IP_PKTINFO ||
            cmsg->cmsg_len < CMSG_LEN(sizeof(in_pktinfo))) continue;
        in_pktinfo info;
        std::memcpy(&info, CMSG_DATA(cmsg), sizeof(info));
        auto& observation = observed_[is_imu];
        observation.endpoint.store(uint64_t(info.ipi_addr.s_addr) << 16 | ntohs(source.sin_port),
                                   std::memory_order_relaxed);
        observation.last_packet.store(std::chrono::steady_clock::now().time_since_epoch().count(),
                                      std::memory_order_release);
        break;
      }
      ++received_;
      callback_(device_addr_, reinterpret_cast<LivoxLidarEthernetPacket*>(data.data()));
    }
  }
}

std::optional<AgrasInput::StreamEndpoint> AgrasInput::ObservedStream(bool imu) const {
  using Clock = std::chrono::steady_clock;
  const auto& observation = observed_[imu];
  const auto last = observation.last_packet.load(std::memory_order_acquire);
  if (!last || Clock::now() - Clock::time_point(Clock::duration(last)) > std::chrono::seconds(6))
    return std::nullopt;
  const auto endpoint = observation.endpoint.load(std::memory_order_relaxed);
  return StreamEndpoint{uint32_t(endpoint >> 16), uint16_t(endpoint), imu ? kImuPort : kPointsPort};
}

livox_status AgrasInput::Submit(Task task) {
  std::lock_guard<std::mutex> lock(wait_mutex_);
  if (!running_.load()) return kLivoxLidarStatusNotConnected;
  if (pending_.size() >= 32) return kLivoxLidarStatusNotEnoughMemory;
  pending_.push_back(std::move(task));
  wake_.notify_one();
  return kLivoxLidarStatusSuccess;
}

void AgrasInput::MonitorDevice() {
  using Clock = std::chrono::steady_clock;
  AgrasControl control(control_, device_addr_, options_.on_push);
  AgrasControl* channel = control_ >= 0 ? &control : nullptr;
  bool announced = false;
  bool reachable = false;
  uint64_t previous_packets = 0;
  auto next_probe = Clock::now();
  std::vector<uint8_t> serial;
  while (running_.load()) {
    if (Clock::now() >= next_probe) {
      const auto count = received_.load();
      reachable = count != previous_packets;
      if (channel) {
        try {
          const uint8_t target = control.ReadState(3);
          if (options_.on_target) options_.on_target(target);
          reachable = true;
          if (!announced && serial.empty()) {
            try { serial = control.Read(7, 14); } catch (const std::exception&) {}
          }
        } catch (const std::exception&) {}
      }
      if (reachable && !announced && options_.on_discovered) {
        announced = options_.on_discovered(serial);
      } else if (!reachable && announced) {
        announced = false;
        serial.clear();
        if (options_.on_disconnected) options_.on_disconnected();
      }
      previous_packets = received_.load();
      next_probe = Clock::now() + std::chrono::seconds(1);
    }
    Task task;
    {
      std::unique_lock<std::mutex> lock(wait_mutex_);
      if (!channel) wake_.wait_for(lock, std::chrono::milliseconds(30),
                                   [this] { return !pending_.empty() || !running_.load(); });
      if (running_.load() && !pending_.empty()) {
        task = std::move(pending_.front());
        pending_.pop_front();
      }
    }
    if (task) task(channel);
    else if (channel) control.ReceivePush(30);
  }
  std::deque<Task> cancelled;
  {
    std::lock_guard<std::mutex> lock(wait_mutex_);
    cancelled.swap(pending_);
  }
  for (auto& task : cancelled) task(nullptr);
}
}  // namespace livox_ros
