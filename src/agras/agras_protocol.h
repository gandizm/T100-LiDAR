// Copyright (c) 2026 gandizm. See LICENSE for non-commercial terms.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace livox_ros {

uint8_t AgrasCrc8(const uint8_t* data, std::size_t length);
uint16_t AgrasCrc16(const uint8_t* data, std::size_t length);

std::vector<uint8_t> EncodeAgrasFrame(uint8_t command_set, uint8_t command_id,
                                      uint16_t sequence, const std::vector<uint8_t>& payload);

// Label of the most recent physical PPS rising edge; send once on channel zero.
std::vector<uint8_t> EncodeAgrasPpsUtc(uint16_t sequence, uint64_t rising_edge_unix_utc_us);

}  // namespace livox_ros
