// Copyright (c) 2026 gandizm. Agras adapter: see LICENSE for non-commercial terms.
#include "agras_telemetry.h"
#include "agras_input.h"
#include <diagnostic_msgs/msg/diagnostic_array.hpp>
#include <sensor_msgs/msg/temperature.hpp>
#include <chrono>
#include <map>
#include <mutex>
#include <utility>

namespace livox_ros {
namespace {
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;
using Fields = std::map<uint32_t, std::vector<uint8_t>>;
using Diagnostic = diagnostic_msgs::msg::DiagnosticStatus;
using DiagnosticArray = diagnostic_msgs::msg::DiagnosticArray;
using Temperature = sensor_msgs::msg::Temperature;
constexpr auto kFresh = std::chrono::seconds(6);

uint64_t Unsigned(const uint8_t* p, size_t size) {
  uint64_t value = 0;
  for (size_t i = 0; i < size; ++i) value |= uint64_t(p[i]) << (8 * i);
  return value;
}

bool ParseFields(const uint8_t* p, size_t size, size_t key_width, Fields& fields) {
  if (size < 4) return false;
  const auto count = Unsigned(p, 2);
  size_t offset = 4;
  for (uint64_t i = 0; i < count; ++i) {
    if (size - offset < key_width + 2) return false;
    const auto key = static_cast<uint32_t>(Unsigned(p + offset, key_width));
    const auto bytes = Unsigned(p + offset + key_width, 2);
    offset += key_width + 2;
    if (bytes > size - offset || fields.count(key)) return false;
    fields[key].assign(p + offset, p + offset + bytes);
    offset += bytes;
  }
  return offset == size;
}

const uint8_t* Value(const Fields& fields, uint32_t key, size_t width) {
  auto it = fields.find(key);
  return it != fields.end() && it->second.size() == width ? it->second.data() : nullptr;
}

std::string Version(const uint8_t* p) {
  std::string text;
  for (size_t i = 0; i < 4; ++i) {
    if (i) text += ".";
    if (p[i] < 10) text += "0";
    text += std::to_string(p[i]);
  }
  return text;
}

std::string Text(const uint8_t* p, size_t size) {
  std::string out;
  for (size_t i = 0; i < size && p[i]; ++i) {
    if (p[i] < 32 || p[i] > 126) return {};
    out += static_cast<char>(p[i]);
  }
  return out;
}

double Celsius(const uint8_t* p) {
  int64_t units = static_cast<int64_t>(Unsigned(p, 4));
  if (units > INT32_MAX) units -= INT64_C(4294967296);
  return static_cast<double>(units) / 100.0;
}

void Add(Diagnostic& status, const std::string& key, const std::string& value) {
  diagnostic_msgs::msg::KeyValue field;
  field.key = key;
  field.value = value;
  status.values.push_back(std::move(field));
}

struct State {
  uint8_t value = 0;
  Time received{};
};

void AddState(Diagnostic& diag, const char* key, const char* age_key, const State& state, Time now) {
  if (state.received == Time{}) return;
  const auto age = now - state.received;
  Add(diag, age_key, std::to_string(std::chrono::duration<double>(age).count()));
  if (age < kFresh) Add(diag, key, std::to_string(state.value));
}

class Telemetry {
 public:
  Telemetry(rclcpp::Node& node, const AgrasOptions& options, const std::string& frame_id)
      : clock_(node.get_clock()), frame_(frame_id), device_(options.device_ip),
        monitored_(!options.passive && (options.unlock_360 || options.set_work_mode_1)),
        diagnostics_(node.create_publisher<DiagnosticArray>("/diagnostics", 10)),
        temperature_(node.create_publisher<Temperature>("agras/temperature", 10)) {}

  void ObserveTarget(uint8_t state) {
    std::lock_guard<std::mutex> lock(mutex_);
    target_ = {state, Clock::now()};
  }

  void Observe(uint8_t set, uint8_t id, const uint8_t* data, size_t size) {
    Fields fields;
    const auto now = Clock::now();
    if (set == 0x32 && id == 0x57) {
      if (!ParseFields(data, size, 4, fields)) return;
      std::lock_guard<std::mutex> lock(mutex_);
      if (auto p = Value(fields, 3, 1)) target_ = {*p, now};
      if (auto p = Value(fields, 0x80000000, 1)) actual_ = {*p, now};
      return;
    }
    if (set != 1 || id != 2 || !ParseFields(data, size, 2, fields)) return;
    if (auto p = Value(fields, 0x8007, 4)) {
      Temperature msg;
      msg.header.frame_id = frame_;
      msg.header.stamp = clock_->now();
      msg.temperature = Celsius(p);
      temperature_->publish(msg);
    }
    std::lock_guard<std::mutex> lock(mutex_);
    if (auto p = Value(fields, 0x8006, 1)) actual_ = {*p, now};
    fields_ = std::move(fields);
    received_ = now;
  }

  void Publish() {
    Diagnostic diag;
    diag.name = "Agras telemetry";
    diag.hardware_id = device_;
    Add(diag, "device_ip", device_);
    {
      std::lock_guard<std::mutex> lock(mutex_);
      const auto now = Clock::now();
      AddState(diag, "target_work_state", "target_state_age_s", target_, now);
      AddState(diag, "actual_work_state", "actual_state_age_s", actual_, now);
      if (received_ != Time{}) {
        Add(diag, "status_age_s", std::to_string(std::chrono::duration<double>(now - received_).count()));
      }
      if (received_ == Time{} || now - received_ >= kFresh) {
        diag.level = Diagnostic::STALE;
        diag.message = monitored_ ? "No fresh Agras status push" : "Agras control monitoring is disabled";
      } else {
        AddStatus(diag);
      }
    }
    DiagnosticArray msg;
    msg.header.stamp = clock_->now();
    msg.status.push_back(std::move(diag));
    diagnostics_->publish(msg);
  }

 private:
  void AddStatus(Diagnostic& diag) const {
    diag.level = Diagnostic::OK;
    diag.message = "Receiving Agras status";
    const auto temp = Value(fields_, 0x8007, 4);
    const auto sync = Value(fields_, 0x800c, 1);
    const auto work = Value(fields_, 0x8006, 1);
    if (!temp || !sync || !work) {
      diag.level = Diagnostic::WARN;
      diag.message = "Incomplete Agras status push";
    }
    if (temp) Add(diag, "core_temperature_c", std::to_string(Celsius(temp)));
    if (sync) Add(diag, "time_sync_type", std::to_string(*sync));
    if (work) Add(diag, "status_work_state", std::to_string(*work));
    if (auto p = Value(fields_, 0x8002, 4)) Add(diag, "app_version", Version(p));
    if (auto p = Value(fields_, 0x8003, 4)) Add(diag, "loader_version", Version(p));
    if (auto p = Value(fields_, 0x8004, 4)) Add(diag, "hardware_version", Version(p));
    if (auto p = Value(fields_, 0x8000, 16)) {
      const auto serial = Text(p, 16);
      if (!serial.empty()) Add(diag, "serial", serial);
    }
    if (auto p = Value(fields_, 0x0017, 1)) Add(diag, "roi_mask", std::to_string(*p));
    if (auto p = Value(fields_, 0x001c, 1)) Add(diag, "imu_enabled", std::to_string(*p));
    if (auto p = Value(fields_, 0x8008, 4)) Add(diag, "powerup_count", std::to_string(Unsigned(p, 4)));
    if (auto p = Value(fields_, 0x8009, 8)) Add(diag, "local_time_ns", std::to_string(Unsigned(p, 8)));
    if (auto p = Value(fields_, 0x800a, 8)) Add(diag, "last_sync_time_ns", std::to_string(Unsigned(p, 8)));
    if (auto p = Value(fields_, 0x800b, 8)) {
      const auto raw = Unsigned(p, 8);
      const int64_t offset = raw > INT64_MAX ? -1 - static_cast<int64_t>(~raw) : static_cast<int64_t>(raw);
      Add(diag, "time_offset_ns", std::to_string(offset));
    }
    if (auto p = Value(fields_, 0x800e, 2)) Add(diag, "device_diag_status", std::to_string(Unsigned(p, 2)));
  }

  rclcpp::Clock::SharedPtr clock_;
  std::string frame_;
  std::string device_;
  bool monitored_;
  rclcpp::Publisher<DiagnosticArray>::SharedPtr diagnostics_;
  rclcpp::Publisher<Temperature>::SharedPtr temperature_;
  std::mutex mutex_;
  Time received_{};
  Fields fields_;
  State actual_, target_;
};
}  // namespace

rclcpp::TimerBase::SharedPtr AttachAgrasTelemetry(rclcpp::Node& node, AgrasOptions& options,
                                                  const std::string& frame_id) {
  auto telemetry = std::make_shared<Telemetry>(node, options, frame_id);
  options.on_target = [telemetry](uint8_t state) { telemetry->ObserveTarget(state); };
  options.on_push = [telemetry](uint8_t set, uint8_t id, const uint8_t* p, size_t n) {
    telemetry->Observe(set, id, p, n);
  };
  return node.create_wall_timer(std::chrono::seconds(1), [telemetry] { telemetry->Publish(); });
}
}  // namespace livox_ros
