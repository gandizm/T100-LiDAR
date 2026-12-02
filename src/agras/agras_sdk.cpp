// Copyright (c) 2026 gandizm. See LICENSE for non-commercial terms.
#include "agras_sdk.h"
#include "agras_input.h"
#include "livox_lidar_agras.h"

#include <arpa/inet.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <utility>

#include "comm/define.h"
#include "data_handler/data_handler.h"
#include "rapidjson/document.h"
#include "rapidjson/stringbuffer.h"
#include "rapidjson/writer.h"

namespace livox::lidar::agras {
namespace {
using livox_ros::AgrasControl;
using livox_ros::AgrasDestination;
using livox_ros::AgrasInput;
using livox_ros::AgrasOptions;
using Bytes = std::vector<uint8_t>;
using Clock = std::chrono::steady_clock;
constexpr uint8_t kCompatibleType = kLivoxLidarTypeMid360;
constexpr uint32_t kRoi = 0x00010023;

uint16_t U16(const uint8_t* p) { return p[0] | (uint16_t(p[1]) << 8); }
void Append16(Bytes& result, uint16_t n) {
  result.push_back(n & 255);
  result.push_back(n >> 8);
}
template <class T>
T Load(const uint8_t* p) {
  T value;
  std::memcpy(&value, p, sizeof(T));
  return value;
}

struct Device {
  explicit Device(const AgrasOptions& settings) : options(settings) {}
  AgrasOptions options;
  uint32_t handle{};
  LivoxLidarInfo info{};
  std::atomic<bool> online{false};
  std::atomic<bool> stopping{false};
  std::mutex callbacks_mutex;
  LivoxLidarInfoChangeCallback discovery{};
  void* discovery_context{};
  LivoxLidarInfoCallback status{};
  void* status_context{};
  // The following members are confined to the Agras command worker.
  std::map<uint16_t, Bytes> fields;
  Bytes serial;
  Clock::time_point last_status{};
  uint8_t target{};
  bool startup_applied = false;
  uint64_t last_utc_us{};
  std::unique_ptr<AgrasInput> input;
};

std::mutex sdk_mutex;
std::shared_ptr<Device> device;
std::optional<AgrasOptions> selected;
bool retail_selected = false;

std::shared_ptr<Device> Current() {
  std::lock_guard<std::mutex> lock(sdk_mutex);
  return device;
}

bool Announce(Device& d, const Bytes& serial) {
  LivoxLidarInfoChangeCallback callback;
  void* context;
  {
    std::lock_guard<std::mutex> lock(d.callbacks_mutex);
    callback = d.discovery;
    context = d.discovery_context;
  }
  d.online = true;
  if (!callback) return false;
  if (serial.size() == 14) {
    std::memcpy(d.info.sn, serial.data(), serial.size());
    d.serial = serial;
    d.serial.resize(16, 0);
  }
  callback(d.handle, &d.info, context);
  return true;
}

std::optional<AgrasDestination> PushedDestination(const Device& d, uint16_t key) {
  const auto item = d.fields.find(key);
  if (item == d.fields.end() || item->second.size() != 8) return std::nullopt;
  const auto& bytes = item->second;
  // Agras reserves the last two bytes. The sender's UDP port is observed separately.
  return AgrasDestination{{bytes[0], bytes[1], bytes[2], bytes[3]}, U16(bytes.data() + 4)};
}

void WriteEndpoint(rapidjson::Writer<rapidjson::StringBuffer>& json, const char* name,
                   uint32_t ip, uint16_t port) {
  char address[INET_ADDRSTRLEN];
  if (!inet_ntop(AF_INET, &ip, address, sizeof(address))) return;
  json.Key(name);
  json.StartObject();
  json.Key("ip");
  json.String(address);
  json.Key("port");
  json.Uint(port);
  json.EndObject();
}

void Status(Device& d, uint8_t set, uint8_t command, const uint8_t* p, size_t size) {
  if (d.options.on_push) d.options.on_push(set, command, p, size);
  if (set != 1 || command != 2 || size < 4) return;
  const auto count = U16(p);
  std::map<uint16_t, Bytes> fields;
  size_t offset = 4;
  for (unsigned i = 0; i < count; ++i) {
    if (size - offset < 4) return;
    const auto key = U16(p + offset);
    const auto length = U16(p + offset + 2);
    offset += 4;
    if (length > size - offset ||
        !fields.emplace(key, Bytes(p + offset, p + offset + length)).second) return;
    offset += length;
  }
  if (offset != size) return;
  // The push's 0x001a is not the current target on this Agras firmware.
  fields.erase(kKeyWorkMode);
  if (d.target == 1) fields.emplace(kKeyWorkMode, Bytes{1});
  d.fields = std::move(fields);
  d.last_status = Clock::now();

  LivoxLidarInfoCallback callback;
  void* context;
  {
    std::lock_guard<std::mutex> lock(d.callbacks_mutex);
    callback = d.status;
    context = d.status_context;
  }
  if (!callback) return;
  using namespace rapidjson;
  StringBuffer output;
  Writer<StringBuffer> json(output);
  json.StartObject();
  auto number = [&](const char* name, uint16_t key, size_t size) {
    const auto item = d.fields.find(key);
    if (item == d.fields.end() || item->second.size() != size) return;
    json.Key(name);
    if (size == 1) json.Uint(item->second[0]);
    else json.Int(Load<int32_t>(item->second.data()));
  };
  number("pcl_data_type", kKeyPclDataType, 1);
  number("pattern_mode", kKeyPatternMode, 1);
  number("fov_cfg_en", kKeyFovCfgEn, 1);
  number("imu_data_en", kKeyImuDataEn, 1);
  number("work_tgt_mode", kKeyWorkMode, 1);
  number("cur_work_state", kKeyCurWorkState, 1);
  number("core_temp", kKeyCoreTemp, 4);
  number("time_sync_type", kKeyTimeSyncType, 1);
  json.Key("agras_streams");
  json.StartObject();
  for (bool imu : {false, true}) {
    json.Key(imu ? "imu" : "point_cloud");
    json.StartObject();
    if (const auto configured = PushedDestination(d, imu ? kKeyLidarImuHostIpCfg :
                                                          kKeyLidarPointDataHostIpCfg)) {
      WriteEndpoint(json, "configured_destination", Load<uint32_t>(configured->ip.data()),
                    configured->port);
    }
    if (const auto actual = d.input->ObservedStream(imu)) {
      WriteEndpoint(json, "observed_source", d.handle, actual->source_port);
      WriteEndpoint(json, "observed_destination", actual->destination_ip, actual->destination_port);
    }
    json.EndObject();
  }
  json.EndObject();
  json.EndObject();
  callback(d.handle, kCompatibleType, output.GetString(), context);
}

livox_status Fov(AgrasControl& control, uint16_t key, const Bytes& value) {
  if (value.size() != sizeof(FovCfg)) return kLivoxLidarStatusFailure;
  const auto fov = Load<FovCfg>(value.data());
  if (fov.yaw_start < 0 || fov.yaw_stop > 360 || fov.yaw_start >= fov.yaw_stop ||
      fov.pitch_start < -7 || fov.pitch_stop > 52 || fov.pitch_start >= fov.pitch_stop)
    return kLivoxLidarStatusFailure;
  const uint32_t base = 0x00010024 + (key == kKeyFovCfg0 ? 0 : 5);
  const auto mask = control.Read(kRoi, 1).front();
  std::array<Bytes, 4> before;
  for (size_t i = 0; i < before.size(); ++i) before[i] = control.Read(base + i, 4);
  size_t attempted = 0;
  try {
    if (mask) control.SetRoi(0);
    while (attempted < before.size()) {
      const size_t i = attempted++;
      control.Write(base + i, Bytes(value.begin() + i * 4, value.begin() + (i + 1) * 4));
    }
    if (mask) control.SetRoi(mask);
  } catch (...) {
    bool restored = true;
    while (attempted) {
      const auto i = --attempted;
      try { control.Write(base + i, before[i]); } catch (...) { restored = false; }
    }
    if (mask && restored) {
      try { control.SetRoi(mask); } catch (...) { restored = false; }
    }
    if (!restored) std::fprintf(stderr, "Agras: previous ROI could not be verified after a failed update\n");
    throw;
  }
  return kLivoxLidarStatusSuccess;
}

livox_status WriteDestination(AgrasControl& control, uint16_t key, const Bytes& value) {
  if (value.size() != 8 || U16(value.data() + 4) == 0 || value[0] == 0 ||
      value[0] >= 224 || value[0] == 127) return kLivoxLidarStatusFailure;
  const uint32_t uid = key == kKeyStateInfoHostIpCfg ? 0x10019 :
                       key == kKeyLidarPointDataHostIpCfg ? 0x1001b : 0x1001d;
  const auto previous_ip = control.Read(uid, 4);
  const auto previous_port = control.Read(uid + 1, 2);
  const Bytes ip{value[3], value[2], value[1], value[0]};
  const Bytes port{value[4], value[5]};
  const bool ip_changed = ip != previous_ip;
  const bool port_changed = port != previous_port;
  bool port_attempted = false;
  try {
    if (ip_changed) control.Write(uid, ip);
    if (port_changed) {
      port_attempted = true;
      control.Write(uid + 1, port);
    }
  } catch (...) {
    try {
      if (port_attempted) control.Write(uid + 1, previous_port);
      if (ip_changed) control.Write(uid, previous_ip);
    } catch (...) {
      std::fprintf(stderr, "Agras: previous stream destination could not be verified\n");
    }
    throw;
  }
  return kLivoxLidarStatusSuccess;
}

livox_status Configure(Device& d, AgrasControl* control, uint16_t key, const Bytes& value) {
  if (value.size() == 1) {
    const uint8_t requested = value[0];
    // These settings describe the supported stream. Agras has no verified
    // firmware switch for the other retail encodings, patterns or IMU modes.
    if (key == kKeyPclDataType || key == kKeyPatternMode || key == kKeyImuDataEn) {
      const auto expected = key == kKeyPatternMode ? 0 : 1;
      if (requested != expected) return kLivoxLidarStatusNotSupported;
      if (!control) return kLivoxLidarStatusSuccess;
      const uint32_t uid = key == kKeyPclDataType ? 0x10021 :
                           key == kKeyPatternMode ? 0x10020 : 0x10014;
      return control->Read(uid, 1).front() == expected ?
          kLivoxLidarStatusSuccess : kLivoxLidarStatusNotSupported;
    }
    if (key == kKeyWorkMode && requested == kLivoxLidarNormal) {
      if (control && (d.options.set_work_mode_1 || !d.startup_applied)) {
        const auto target = control->ReadState(3);
        // Configure polls actual state and rolls back a partially applied change.
        control->Configure(target, !d.startup_applied && d.options.unlock_360,
                           d.options.set_work_mode_1, d.online);
      }
      d.startup_applied = true;
      return kLivoxLidarStatusSuccess;
    }
    if (key == kKeyFovCfgEn && control) {
      control->SetRoi(requested);
      return kLivoxLidarStatusSuccess;
    }
  }
  if (control && (key == kKeyFovCfg0 || key == kKeyFovCfg1)) return Fov(*control, key, value);
  if (control && (key == kKeyStateInfoHostIpCfg || key == kKeyLidarPointDataHostIpCfg ||
                  key == kKeyLidarImuHostIpCfg)) return WriteDestination(*control, key, value);
  if (key == kKeyInstallAttitude && value.size() == sizeof(LivoxLidarInstallAttitude) &&
      std::all_of(value.begin(), value.end(), [](uint8_t n) { return n == 0; }))
    return kLivoxLidarStatusSuccess;
  return kLivoxLidarStatusNotSupported;
}

Bytes Query(Device& d, AgrasControl* control, const Bytes& request) {
  Bytes response{0, 0, 0};
  if (request.size() < 4 || request.size() != 4u + 2 * U16(request.data())) return {};
  const bool fresh = Clock::now() - d.last_status <= std::chrono::seconds(6);
  std::optional<std::array<AgrasDestination, 2>> destinations;
  uint16_t count = 0;
  for (size_t offset = 4; offset < request.size(); offset += 2) {
    const auto key = U16(request.data() + offset);
    const auto found = d.fields.find(key);
    const Bytes* value = fresh && found != d.fields.end() ? &found->second : nullptr;
    Bytes stream;
    if (key == kKeyLidarPointDataHostIpCfg || key == kKeyLidarImuHostIpCfg) {
      const bool imu = key == kKeyLidarImuHostIpCfg;
      if (control && !destinations) destinations = control->ReadStreamDestinations();
      const auto configured = destinations ? std::optional((*destinations)[imu]) :
                              fresh ? PushedDestination(d, key) : std::nullopt;
      // The standard host fields describe stored configuration even if the
      // firmware is currently sending to a different destination.
      if (!configured) return {};
      stream.assign(configured->ip.begin(), configured->ip.end());
      Append16(stream, configured->port);
      const auto observed = d.input->ObservedStream(imu);
      Append16(stream, observed ? observed->source_port : 0);
      value = &stream;
    }
    if (key == kKeySn && !value && !d.serial.empty()) value = &d.serial;
    if (!value) continue;
    Append16(response, key);
    Append16(response, value->size());
    response.insert(response.end(), value->begin(), value->end());
    ++count;
  }
  response[1] = count & 255;
  response[2] = count >> 8;
  return count ? response : Bytes{};
}

std::optional<uint64_t> RmcUtc(std::string_view nmea) {
  while (!nmea.empty() && (nmea.back() == '\r' || nmea.back() == '\n')) nmea.remove_suffix(1);
  const size_t end = nmea.find('*');
  if ((nmea.substr(0, 7) != "$GPRMC," && nmea.substr(0, 7) != "$GNRMC,") ||
      end == std::string_view::npos || nmea.size() != end + 3) return {};
  uint8_t checksum = 0;
  for (size_t i = 1; i < end; ++i) checksum ^= nmea[i];
  char expected[3];
  std::snprintf(expected, sizeof(expected), "%02X", checksum);
  if (nmea.substr(end + 1) != expected) return {};
  std::array<std::string_view, 10> field;
  nmea = nmea.substr(0, end);
  for (auto& entry : field) {
    const size_t sep = nmea.find(',');
    entry = nmea.substr(0, sep);
    nmea = sep == std::string_view::npos ? std::string_view{} : nmea.substr(sep + 1);
  }
  const auto time = field[1];
  const auto date = field[9];
  if (field[2] != "A" || date.size() != 6 || time.size() < 6 ||
      (time.size() > 6 && (time[6] != '.' || time.size() == 7 ||
                          time.substr(7).find_first_not_of('0') != std::string_view::npos)) ||
      date.find_first_not_of("0123456789") != std::string_view::npos ||
      time.substr(0, 6).find_first_not_of("0123456789") != std::string_view::npos) return {};
  const auto pair = [](std::string_view s, size_t i) { return (s[i] - '0') * 10 + s[i+1] - '0'; };
  std::tm utc{};
  utc.tm_sec = pair(time, 4);
  utc.tm_min = pair(time, 2);
  utc.tm_hour = pair(time, 0);
  utc.tm_mday = pair(date, 0);
  utc.tm_mon = pair(date, 2) - 1;
  utc.tm_year = 100 + pair(date, 4);
  const auto input = utc;
  const auto seconds = timegm(&utc);
  if (seconds <= 0 || utc.tm_mday != input.tm_mday || utc.tm_mon != input.tm_mon ||
      utc.tm_year != input.tm_year || utc.tm_hour != input.tm_hour ||
      utc.tm_min != input.tm_min || utc.tm_sec != input.tm_sec) return {};
  return uint64_t(seconds) * 1000000;
}
}  // namespace

bool Select(const AgrasOptions& options) {
  std::lock_guard<std::mutex> lock(sdk_mutex);
  if (device) return false;
  selected = options;
  retail_selected = false;
  return true;
}

bool Requested() {
  std::lock_guard<std::mutex> lock(sdk_mutex);
  const auto* environment = std::getenv("LIVOX_AGRAS_DEVICE_IP");
  return !retail_selected && (selected.has_value() || (environment && *environment));
}

bool Start(const char* host_ip) {
  std::lock_guard<std::mutex> lock(sdk_mutex);
  if (device) return false;
  const auto explicit_options = std::exchange(selected, std::nullopt);
  auto options = explicit_options.value_or(AgrasOptions{});
  if (!explicit_options) {
    if (const auto* ip = std::getenv("LIVOX_AGRAS_DEVICE_IP")) options.device_ip = ip;
    if (host_ip && *host_ip) options.bind_ip = host_ip;
    if (const auto* ip = std::getenv("LIVOX_AGRAS_BIND_IP")) options.bind_ip = ip;
  }
  auto d = std::make_shared<Device>(options);
  const auto address = inet_pton(AF_INET, options.device_ip.c_str(), &d->handle);
  if (address != 1) return false;
  d->info.dev_type = kCompatibleType;
  std::strncpy(d->info.lidar_ip, options.device_ip.c_str(), sizeof(d->info.lidar_ip) - 1);
  options.on_target = [raw = d.get()](uint8_t target) {
    raw->target = target;
    if (raw->options.on_target) raw->options.on_target(target);
  };
  options.on_discovered = [raw = d.get()](const Bytes& serial) { return Announce(*raw, serial); };
  options.on_disconnected = [raw = d.get()] {
    raw->online = false;
    raw->startup_applied = false;
    raw->last_status = {};
    raw->serial.clear();
    raw->last_utc_us = 0;
  };
  options.on_push = [raw = d.get()](uint8_t set, uint8_t cmd, const uint8_t* p, size_t length) {
    Status(*raw, set, cmd, p, length);
  };
  try {
    d->input = std::make_unique<AgrasInput>(options, [](uint32_t handle, LivoxLidarEthernetPacket* data) {
      DataHandler::GetInstance().Handle(kCompatibleType, handle,
                                         reinterpret_cast<uint8_t*>(data), data->length);
    });
    d->input->Start();
    device = std::move(d);
    return true;
  } catch (const std::exception& e) {
    std::fprintf(stderr, "Agras SDK initialization failed: %s\n", e.what());
    return false;
  }
}

bool Stop() {
  auto d = Current();
  if (!d) return false;
  d->stopping = true;
  d->online = false;
  d->input->Stop();
  std::lock_guard<std::mutex> lock(sdk_mutex);
  device.reset();
  return true;
}

bool Active() { return bool(Current()); }

void SelectRetail() {
  std::lock_guard<std::mutex> lock(sdk_mutex);
  selected.reset();
  retail_selected = true;
}

void SetDiscovery(LivoxLidarInfoChangeCallback cb, void* context) {
  if (auto d = Current()) {
    std::lock_guard<std::mutex> lock(d->callbacks_mutex);
    d->discovery = cb;
    d->discovery_context = context;
  }
}

void SetStatus(LivoxLidarInfoCallback cb, void* context) {
  if (auto d = Current()) {
    std::lock_guard<std::mutex> lock(d->callbacks_mutex);
    d->status = cb;
    d->status_context = context;
  }
}

livox_status SendCommand(uint32_t handle, uint16_t command, const uint8_t* data, uint16_t length,
                         const std::shared_ptr<CommandCallback>& cb) {
  auto d = Current();
  if (!d || d->handle != handle) return kLivoxLidarStatusInvalidHandle;
  if (d->stopping || !d->online) return kLivoxLidarStatusNotConnected;
  if (command != kCommandIDLidarWorkModeControl && command != kCommandIDLidarGetInternalInfo &&
      command != kCommandIDLidarRebootDevice) return kLivoxLidarStatusNotSupported;
  Bytes request;
  if (length) request.assign(data, data + length);
  return d->input->Submit([d, command, request = std::move(request), cb](AgrasControl* control) {
    livox_status result = kLivoxLidarStatusNotSupported;
    uint16_t key = 0;
    Bytes info;
    if (d->stopping) result = kLivoxLidarStatusNotConnected;
    else try {
      if (command == kCommandIDLidarGetInternalInfo) {
        info = Query(*d, control, request);
        result = info.empty() ? kLivoxLidarStatusTimeout : kLivoxLidarStatusSuccess;
      } else if (command == kCommandIDLidarRebootDevice && control) {
        control->Reboot();
        result = kLivoxLidarStatusSuccess;
      } else if (command == kCommandIDLidarWorkModeControl && request.size() >= 8 &&
                 U16(request.data()) == 1 && request.size() == 8u + U16(request.data() + 6)) {
        key = U16(request.data() + 4);
        result = Configure(*d, control, key, Bytes(request.begin() + 8, request.end()));
      }
    } catch (const std::exception& e) {
      std::fprintf(stderr, "Agras SDK command %04x/%04x: %s\n", command, key, e.what());
      result = kLivoxLidarStatusFailure;
    }
    if (!cb) return;
    const auto code = uint8_t(result == kLivoxLidarStatusSuccess ? 0 : 1);
    LivoxLidarAsyncControlResponse config{code, uint16_t(code ? key : 0)};
    LivoxLidarRebootResponse reboot{code};
    LivoxLidarDiagInternalInfoResponse unavailable{code, 0, {0}};
    if (command == kCommandIDLidarGetInternalInfo) {
      (*cb)(result, d->handle, info.empty() ? static_cast<void*>(&unavailable) : info.data());
    } else if (command == kCommandIDLidarRebootDevice) (*cb)(result, d->handle, &reboot);
    else (*cb)(result, d->handle, &config);
  });
}

livox_status ReportRmc(uint32_t handle, const char* rmc, uint16_t length,
                       LivoxLidarRmcSyncTimeCallBack cb, void* context) {
  auto d = Current();
  if (!d || d->handle != handle) return kLivoxLidarStatusInvalidHandle;
  if (d->stopping || !d->online) return kLivoxLidarStatusNotConnected;
  if (d->options.passive) return kLivoxLidarStatusNotSupported;
  const auto utc = rmc && length <= 128 ? RmcUtc(std::string_view(rmc, length)) : std::nullopt;
  if (!utc) return kLivoxLidarStatusFailure;
  const auto deadline = Clock::now() + std::chrono::milliseconds(400);
  return d->input->Submit([d, edge = *utc, cb, context, deadline](AgrasControl* control) {
    auto result = livox_status(kLivoxLidarStatusFailure);
    if (control && !d->stopping && Clock::now() <= deadline && edge > d->last_utc_us) {
      try {
        control->ReportUtc(edge);
        d->last_utc_us = edge;
        result = kLivoxLidarStatusSuccess;
      } catch (const std::exception&) { result = kLivoxLidarStatusSendFailed; }
    }
    // The device has no matching ACK. Success means UDP sent, not clock lock.
    LivoxLidarRmcSyncTimeResponse response{uint8_t(result != kLivoxLidarStatusSuccess)};
    if (cb) cb(result, d->handle, &response, context);
  });
}

livox_status Job(uint32_t handle, std::function<void(Device&, AgrasControl*)> task) {
  auto d = Current();
  if (!d || handle != d->handle) return kLivoxLidarStatusInvalidHandle;
  if (d->stopping || !d->online) return kLivoxLidarStatusNotConnected;
  if (d->options.passive) return kLivoxLidarStatusNotSupported;
  return d->input->Submit([d, task = std::move(task)](AgrasControl* control) {
    task(*d, d->stopping ? nullptr : control);
  });
}

LivoxAgrasImuBias ReadBias(AgrasControl& control) {
  LivoxAgrasImuBias bias{};
  const auto gyro = control.Read(0x00070004, 12);
  const auto accel = control.Read(0x00070005, 12);
  for (unsigned i = 0; i < 12; i += 4) {
    if (!std::isfinite(Load<float>(&gyro[i])) || !std::isfinite(Load<float>(&accel[i])))
      throw std::runtime_error("Agras IMU bias read returned a non-finite value");
  }
  std::copy(gyro.begin(), gyro.end(), bias.gyro_rad_s_le);
  std::copy(accel.begin(), accel.end(), bias.accel_g_le);
  return bias;
}
}  // namespace livox::lidar::agras

bool livox_ros::SelectAgrasSdk(const AgrasOptions& options) { return livox::lidar::agras::Select(options); }
void livox_ros::SelectRetailSdk() { livox::lidar::agras::SelectRetail(); }

livox_status LivoxAgrasReadImuBias(uint32_t handle, LivoxAgrasBiasCallback callback, void* context) {
  using namespace livox::lidar::agras;
  if (!callback) return kLivoxLidarStatusFailure;
  return Job(handle, [=](Device&, AgrasControl* control) {
    LivoxAgrasImuBias bias{};
    auto status = kLivoxLidarStatusNotConnected;
    if (control) try {
      bias = ReadBias(*control);
      status = kLivoxLidarStatusSuccess;
    } catch (const std::exception&) { status = kLivoxLidarStatusFailure; }
    callback(status, handle, status == kLivoxLidarStatusSuccess ? &bias : nullptr, context);
  });
}

livox_status LivoxAgrasApplyGyroResidual(uint32_t handle, uint8_t work_state,
    const uint8_t expected_gyro_le[12], const float residual_rad_s[3],
    LivoxAgrasBiasCallback callback, void* context) {
  using namespace livox::lidar::agras;
  if (!callback || !expected_gyro_le || !residual_rad_s || (work_state != 1 && work_state != 2))
    return kLivoxLidarStatusFailure;
  const Bytes expected(expected_gyro_le, expected_gyro_le + 12);
  const std::array<float, 3> residual{residual_rad_s[0], residual_rad_s[1], residual_rad_s[2]};
  // The bench tool bounds the residual to 1.5 degrees/s before merging.
  const auto magnitude = std::hypot(residual[0], residual[1], residual[2]);
  if (!std::isfinite(magnitude) || magnitude > 0.026179939f) return kLivoxLidarStatusFailure;
  return Job(handle, [=](Device&, AgrasControl* control) {
    LivoxAgrasImuBias bias{};
    auto status = kLivoxLidarStatusNotConnected;
    if (control) try {
      if (!control->VerifiedFirmware()) {
        status = kLivoxLidarStatusNotSupported;
      } else if (control->ReadState(3) != work_state || control->ReadState(0x80000000) != work_state) {
        status = kLivoxLidarStatusFailure;
      } else {
        bias = ReadBias(*control);
        status = kLivoxLidarStatusFailure;
        if (std::equal(expected.begin(), expected.end(), bias.gyro_rad_s_le)) {
          Bytes merged(12);
          for (size_t i = 0; i < residual.size(); ++i) {
            const float value = Load<float>(&expected[4*i]) + residual[i];
            std::memcpy(&merged[4*i], &value, sizeof(value));
          }
          control->Write(0x00070004, merged);
          std::copy(merged.begin(), merged.end(), bias.gyro_rad_s_le);
          status = kLivoxLidarStatusSuccess;
        }
      }
    } catch (const std::exception&) { status = kLivoxLidarStatusFailure; }
    callback(status, handle, status == kLivoxLidarStatusSuccess ? &bias : nullptr, context);
  });
}

livox_status LivoxAgrasSetWorkState(uint32_t handle, uint8_t work_state,
    LivoxLidarAsyncControlCallback callback, void* context) {
  using namespace livox::lidar::agras;
  if (work_state != 1 && work_state != 2) return kLivoxLidarStatusFailure;
  return Job(handle, [=](Device& d, AgrasControl* control) {
    auto status = kLivoxLidarStatusNotConnected;
    if (control) try {
      control->SetTarget(work_state);
      status = kLivoxLidarStatusTimeout;
      const auto limit = Clock::now() + std::chrono::seconds(4);
      while (!d.stopping && Clock::now() < limit) {
        if (control->ReadState(3) == work_state && control->ReadState(0x80000000) == work_state) {
          status = kLivoxLidarStatusSuccess;
          break;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
      }
    } catch (const std::exception&) { status = kLivoxLidarStatusFailure; }
    LivoxLidarAsyncControlResponse response{uint8_t(status != kLivoxLidarStatusSuccess), kKeyWorkMode};
    if (callback) callback(status, handle, &response, context);
  });
}
