// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
// Only the verified Agras scan and work-state operations are exposed here.
#include "agras_control.h"
#include <poll.h>
#include <sys/socket.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <stdexcept>
#include <thread>

namespace livox_ros {
namespace {
constexpr uint32_t kRoiUid = 0x00010023;
uint16_t U16(const uint8_t* p) { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); }
uint32_t U32(const uint8_t* p) { return U16(p) | (uint32_t(U16(p+2)) << 16); }
void Append32(std::vector<uint8_t>& v, uint32_t x) {
  for (unsigned i = 0; i < 4; ++i) v.push_back(static_cast<uint8_t>(x >> (8*i)));
}
uint8_t Crc8(const uint8_t* p, size_t n) {
  uint8_t c = 0x77;
  for (size_t i = 0; i < n; ++i) {
    c ^= p[i];
    for (int j = 0; j < 8; ++j) c = (c >> 1) ^ ((c & 1) ? 0x8c : 0);
  }
  return c;
}
uint16_t Crc16(const uint8_t* p, size_t n) {
  uint16_t c = 0x3692;
  for (size_t i = 0; i < n; ++i) {
    c ^= p[i];
    for (int j = 0; j < 8; ++j) c = (c >> 1) ^ ((c & 1) ? 0x8408 : 0);
  }
  return c;
}
}  // namespace

AgrasControl::AgrasControl(int socket_fd, uint32_t address) : fd_(socket_fd) {
  destination_.sin_family = AF_INET;
  destination_.sin_port = htons(60000);
  destination_.sin_addr.s_addr = address;
}

std::vector<uint8_t> AgrasControl::Request(uint8_t id, const std::vector<uint8_t>& payload) {
  // Agras DUML: host 0x28 -> lidar 0xad, command set 0x32. No automatic write retries.
  const size_t length = 13 + payload.size();
  const uint16_t seq = sequence_++;
  std::vector<uint8_t> frame = {0x55, uint8_t(length), 4, 0, 0x28, 0xad,
                               uint8_t(seq), uint8_t(seq >> 8), 0x40, 0x32, id};
  frame[3] = Crc8(frame.data(), 3);
  frame.insert(frame.end(), payload.begin(), payload.end());
  const uint16_t crc = Crc16(frame.data(), frame.size());
  frame.push_back(uint8_t(crc));
  frame.push_back(uint8_t(crc >> 8));
  const auto dest = reinterpret_cast<const sockaddr*>(&destination_);
  if (sendto(fd_, frame.data(), frame.size(), 0, dest, sizeof(destination_)) != ssize_t(frame.size())) {
    throw std::runtime_error("Agras control send failed");
  }
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(800);
  std::array<uint8_t, 1024> buf;
  pollfd p{fd_, POLLIN, 0};
  for (;;) {
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        deadline - std::chrono::steady_clock::now()).count();
    if (ms <= 0) break;
    if (poll(&p, 1, static_cast<int>(ms)) <= 0 || !(p.revents & POLLIN)) continue;
    sockaddr_in peer{};
    socklen_t addrlen = sizeof(peer);
    const ssize_t n = recvfrom(fd_, buf.data(), buf.size(), MSG_TRUNC,
                               reinterpret_cast<sockaddr*>(&peer), &addrlen);
    if (n < 13 || size_t(n) > buf.size() || peer.sin_addr.s_addr != destination_.sin_addr.s_addr ||
        peer.sin_port != destination_.sin_port) continue;
    if (buf[0] != 0x55 || (U16(buf.data()+1) & 0x3ff) != n || (buf[2] >> 2) != 1 ||
        buf[3] != Crc8(buf.data(), 3) || U16(buf.data()+n-2) != Crc16(buf.data(), n-2)) continue;
    if (buf[4] != 0xad || buf[5] != 0x28 || U16(buf.data()+6) != seq || !(buf[8] & 0x80) ||
        buf[9] != 0x32 || buf[10] != id) continue;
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
  std::vector<uint8_t> query;
  Append32(query, kRoiUid);
  Append32(query, 1);
  const auto r = Request(0x12, query);
  if (r.size() != 10 || r[0] != 0 || U32(&r[1]) != kRoiUid || U32(&r[5]) != 1 ||
      r[9] > 3) throw std::runtime_error("Invalid Agras ROI reply");
  return r[9];
}

void AgrasControl::SetRoi(uint8_t mask) {
  std::vector<uint8_t> v;
  Append32(v, kRoiUid);
  Append32(v, 1);
  v.push_back(mask);
  if (Request(0x13, v) != std::vector<uint8_t>{0} || ReadRoi() != mask)
    throw std::runtime_error("Agras ROI write/readback failed");
}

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
