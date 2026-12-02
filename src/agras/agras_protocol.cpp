// Copyright (c) 2026 gandizm. See LICENSE for non-commercial terms.
#include "agras_protocol.h"

#include <stdexcept>

namespace livox_ros {

uint8_t AgrasCrc8(const uint8_t* data, std::size_t length) {
  uint8_t crc = 0x77;
  for (std::size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc >> 1) ^ ((crc & 1u) ? 0x8c : 0);
    }
  }
  return crc;
}

uint16_t AgrasCrc16(const uint8_t* data, std::size_t length) {
  uint16_t crc = 0x3692;
  for (std::size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; ++bit) {
      crc = (crc >> 1) ^ ((crc & 1u) ? 0x8408 : 0);
    }
  }
  return crc;
}

std::vector<uint8_t> EncodeAgrasFrame(uint8_t command_set, uint8_t command_id,
                                      uint16_t sequence, const std::vector<uint8_t>& payload) {
  constexpr std::size_t overhead = 13;
  if (payload.size() > 0x3ff - overhead) {
    throw std::length_error("Agras DUML payload exceeds its 10-bit length field");
  }
  const auto length = static_cast<uint16_t>(overhead + payload.size());
  // DUML v1, host 0x28 to Agras 0xad, as used by the bench's control and PPS reports.
  std::vector<uint8_t> frame{0x55, static_cast<uint8_t>(length),
                             static_cast<uint8_t>(0x04 | (length >> 8)), 0, 0x28, 0xad,
                             static_cast<uint8_t>(sequence), static_cast<uint8_t>(sequence >> 8),
                             0x40, command_set, command_id};
  frame.reserve(length);
  frame[3] = AgrasCrc8(frame.data(), 3);
  frame.insert(frame.end(), payload.begin(), payload.end());
  const uint16_t crc = AgrasCrc16(frame.data(), frame.size());
  frame.push_back(static_cast<uint8_t>(crc));
  frame.push_back(static_cast<uint8_t>(crc >> 8));
  return frame;
}

std::vector<uint8_t> EncodeAgrasPpsUtc(uint16_t sequence, uint64_t rising_edge_unix_utc_us) {
  if (rising_edge_unix_utc_us == 0 || rising_edge_unix_utc_us % 1000000 != 0) {
    throw std::invalid_argument("Agras PPS UTC must identify the rising edge's Unix whole second in microseconds");
  }
  std::vector<uint8_t> payload{0};
  for (unsigned i = 0; i < 8; ++i) {
    payload.push_back(static_cast<uint8_t>(rising_edge_unix_utc_us >> (8 * i)));
  }
  return EncodeAgrasFrame(0x00, 0x68, sequence, payload);
}

}  // namespace livox_ros
