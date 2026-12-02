// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
// Only the verified Agras scan and work-state operations are exposed here.
#include "agras_control.h"
#include "agras_protocol.h"
#include <poll.h>
#include <sys/socket.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <stdexcept>
#include <thread>
#include <utility>

namespace livox_ros {
namespace {
constexpr uint32_t kRoiUid = 0x00010023;
uint16_t U16(const uint8_t* p) { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); }
uint32_t U32(const uint8_t* p) { return U16(p) | (uint32_t(U16(p+2)) << 16); }
void Append32(std::vector<uint8_t>& v, uint32_t x) {
  for (unsigned i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>(x >> (8*i)));
}
}  // namespace

AgrasControl::AgrasControl(int socket_fd, uint32_t address, AgrasPushObserver on_push)
    : fd_(socket_fd), on_push_(std::move(on_push)) {
  destination_.sin_family = AF_INET;
  destination_.sin_port = htons(60000);
  destination_.sin_addr.s_addr = address;
}

size_t AgrasControl::ReceiveFrame(Buffer& buf, int timeout_ms) {
  pollfd p{fd_, POLLIN, 0};
  if (poll(&p, 1, timeout_ms) <= 0 || !(p.revents & POLLIN)) return 0;
  sockaddr_in peer{};
  socklen_t addrlen = sizeof(peer);
  const ssize_t n = recvfrom(fd_, buf.data(), buf.size(), MSG_TRUNC,
                             reinterpret_cast<sockaddr*>(&peer), &addrlen);
  if (n < 13 || size_t(n) > buf.size() || peer.sin_addr.s_addr != destination_.sin_addr.s_addr ||
      peer.sin_port != destination_.sin_port || buf[4] != 0xad) return 0;
  if (buf[0] != 0x55 || (U16(buf.data()+1) & 0x3ff) != n || (buf[2] >> 2) != 1 ||
      buf[3] != AgrasCrc8(buf.data(), 3) ||
      U16(buf.data()+n-2) != AgrasCrc16(buf.data(), n-2)) return 0;
  if (buf[8] & 0x80) return size_t(n);
  const bool status = buf[9] == 0x01 && buf[10] == 0x02 && buf[5] == 0x4d;
  const bool work = buf[9] == 0x32 && buf[10] == 0x57 && (buf[5] == 0x28 || buf[5] == 0x92);
  if (on_push_ && (status || work)) on_push_(buf[9], buf[10], buf.data()+11, size_t(n)-13);
  return 0;
}

void AgrasControl::ReceivePush(int timeout_ms) {
  Buffer buf;
  ReceiveFrame(buf, timeout_ms);
}

void AgrasControl::Send(const std::vector<uint8_t>& frame) {
  const auto dest = reinterpret_cast<const sockaddr*>(&destination_);
  if (sendto(fd_, frame.data(), frame.size(), 0, dest, sizeof(destination_)) != ssize_t(frame.size())) {
    throw std::runtime_error("Agras control send failed");
  }
}

std::vector<uint8_t> AgrasControl::Request(uint8_t id, const std::vector<uint8_t>& payload, uint8_t command_set) {
  const uint16_t seq = sequence_++;
  Send(EncodeAgrasFrame(command_set, id, seq, payload));
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(800);
  Buffer buf;
  for (;;) {
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        deadline - std::chrono::steady_clock::now()).count();
    if (ms <= 0) break;
    const size_t n = ReceiveFrame(buf, static_cast<int>(ms));
    if (!n || buf[5] != 0x28 || U16(buf.data()+6) != seq ||
        buf[9] != command_set || buf[10] != id) continue;
    return {buf.begin()+11, buf.begin()+n-2};
  }
  throw std::runtime_error("Agras control response timed out");
}

uint8_t AgrasControl::ReadState(uint32_t key) {
  std::vector<uint8_t> query{1, 0};
  Append32(query, key);
  const auto r = Request(0x51, query);
  if (r.size() != 14 || r[0] != 0 || U32(&r[1]) != 0 || U16(&r[5]) != 1 ||
      U32(&r[7]) != key || U16(&r[11]) != 1) throw std::runtime_error("Invalid Agras state reply");
  return r[13];
}

uint8_t AgrasControl::ReadRoi() {
  const auto value = Read(kRoiUid, 1).front();
  if (value > 3) throw std::runtime_error("Invalid Agras ROI value");
  return value;
}

std::vector<uint8_t> AgrasControl::Read(uint32_t uid, unsigned size) {
  std::vector<uint8_t> query;
  Append32(query, uid);
  Append32(query, size);
  const auto r = Request(0x12, query);
  if (r.size() != 9 + size || r[0] != 0 || U32(&r[1]) != uid || U32(&r[5]) != size)
    throw std::runtime_error("Invalid Agras parameter reply");
  return {r.begin()+9, r.end()};
}

std::array<AgrasDestination, 2> AgrasControl::ReadStreamDestinations() {
  constexpr uint32_t first_uid = 0x0001001b;
  constexpr std::array<uint16_t, 4> sizes{4, 2, 4, 2};
  std::vector<uint8_t> request{4, 0};
  for (uint32_t i = 0; i < sizes.size(); ++i) Append32(request, first_uid + i);
  const auto reply = Request(0x42, request);
  if (reply.size() != 43 || reply[0] != 0 || U32(&reply[1]) != 0 || U16(&reply[5]) != sizes.size())
    throw std::runtime_error("Invalid Agras stream destination reply");

  std::array<AgrasDestination, 2> destinations{};
  unsigned seen = 0;
  size_t offset = 7;
  while (offset + 6 <= reply.size()) {
    const auto index = U32(&reply[offset]) - first_uid;
    const auto length = U16(&reply[offset + 4]);
    offset += 6;
    if (index >= sizes.size() || (seen & (1u << index)) || length != sizes[index] ||
        offset + length > reply.size())
      throw std::runtime_error("Invalid Agras stream destination field");
    auto& destination = destinations[index / 2];
    if (index % 2 == 0) std::reverse_copy(reply.data() + offset, reply.data() + offset + length,
                                         destination.ip.begin());
    else destination.port = U16(reply.data() + offset);
    seen |= 1u << index;
    offset += length;
  }
  if (seen != 0x0f || offset != reply.size())
    throw std::runtime_error("Incomplete Agras stream destination reply");
  return destinations;
}

void AgrasControl::SetRoi(uint8_t mask) {
  if (mask > 3) throw std::invalid_argument("Agras ROI mask must be 0..3");
  Write(kRoiUid, {mask});
}

void AgrasControl::Write(uint32_t uid, const std::vector<uint8_t>& value) {
  std::vector<uint8_t> v;
  Append32(v, uid);
  Append32(v, value.size());
  v.insert(v.end(), value.begin(), value.end());
  if (Request(0x13, v) != std::vector<uint8_t>{0} || Read(uid, value.size()) != value)
    throw std::runtime_error("Agras parameter write/readback failed");
}

void AgrasControl::Reboot() {
  if (Request(0x0b, {}, 0) != std::vector<uint8_t>{0})
    throw std::runtime_error("Agras reboot rejected");
}

bool AgrasControl::VerifiedFirmware() {
  const auto info = Request(1, {}, 0);
  const std::array<uint8_t, 4> version{46, 1, 1, 26};
  return info.size() == 30 && info[0] == 0 &&
         std::equal(version.begin(), version.end(), info.begin() + 22);
}

void AgrasControl::ReportUtc(uint64_t edge_us) { Send(EncodeAgrasPpsUtc(sequence_++, edge_us)); }

void AgrasControl::SetTarget(uint8_t state) {
  if (Request(0x50, {1,0,3,0,0,0,1,0,state}) != std::vector<uint8_t>(5,0))
    throw std::runtime_error("Agras target state rejected");
}

void AgrasControl::Configure(uint8_t target, bool unlock, bool mode_one,
                             const std::atomic<bool>& running) {
  if (mode_one && target != 1 && target != 2) throw std::runtime_error("Unexpected Agras target state");
  const uint8_t old_roi = unlock ? ReadRoi() : 0;
  bool roi_attempted = false;
  bool target_attempted = false;
  try {
    if (unlock) {
      roi_attempted = true;
      SetRoi(0);  // The boot-time crop can be active while roi_en already reads zero.
    }
    if (!mode_one) return;
    if (target != 1) {
      target_attempted = true;
      SetTarget(1);
    }
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    while (running.load() && std::chrono::steady_clock::now() < deadline) {
      if (ReadState(3) == 1 && ReadState(0x80000000) == 1) return;
      std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
    throw std::runtime_error("Agras did not confirm work mode 1");
  } catch (...) {
    if (target_attempted) {
      try { SetTarget(target); }
      catch (const std::exception& e) { std::fprintf(stderr,"Agras target rollback: %s\n",e.what()); }
    }
    if (roi_attempted && old_roi != 0) {
      try { SetRoi(old_roi); }
      catch (const std::exception& e) { std::fprintf(stderr,"Agras ROI rollback: %s\n",e.what()); }
    }
    throw;
  }
}
}  // namespace livox_ros
