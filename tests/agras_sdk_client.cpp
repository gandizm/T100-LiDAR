#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>

#include "livox_lidar_api.h"
#include "livox_lidar_agras.h"

namespace {
std::atomic<uint32_t> handle;
std::atomic<unsigned> seen_points, seen_imu, discoveries, status_updates, completions;
std::atomic<int> result;
LivoxAgrasImuBias bias;

void Point(uint32_t, uint8_t type, LivoxLidarEthernetPacket* data, void*) {
  assert(type == kLivoxLidarTypeMid360 && data->data_type == kLivoxLidarCartesianCoordinateHighData);
  ++seen_points;
}
void Imu(uint32_t, uint8_t, LivoxLidarEthernetPacket* data, void*) {
  assert(data->data_type == kLivoxLidarImuData);
  ++seen_imu;
}
void Discover(uint32_t id, const LivoxLidarInfo* info, void*) {
  assert(info->dev_type == kLivoxLidarTypeMid360);
  assert(std::strcmp(info->sn, "BENCH-SDK2-001") == 0);
  handle = id;
  ++discoveries;
}
void Status(uint32_t, uint8_t, const char* json, void*) {
  if (std::strstr(json, "\"core_temp\":6250") &&
      std::strstr(json, "\"configured_destination\":{\"ip\":\"192.168.1.5\",\"port\":56301}") &&
      std::strstr(json, "\"configured_destination\":{\"ip\":\"192.168.1.5\",\"port\":56401}") &&
      std::strstr(json, "\"observed_source\":{\"ip\":\"127.0.0.2\",\"port\":60101}") &&
      std::strstr(json, "\"observed_source\":{\"ip\":\"127.0.0.2\",\"port\":60103}") &&
      std::strstr(json, "\"observed_destination\":{\"ip\":\"127.0.0.4\",\"port\":60001}") &&
      std::strstr(json, "\"observed_destination\":{\"ip\":\"127.0.0.4\",\"port\":60003}")) ++status_updates;
}
void Done(livox_status s, uint32_t, LivoxLidarAsyncControlResponse* response, void*) {
  assert(response && (s == 0) == (response->ret_code == 0));
  result = s;
  ++completions;
}
void Info(livox_status s, uint32_t, LivoxLidarDiagInternalInfoResponse* response, void*) {
  assert(s == 0 && response && response->ret_code == 0 && response->param_num >= 2);
  const uint8_t point[]{192, 168, 1, 5, 0xed, 0xdb, 0xc5, 0xea};
  const uint8_t imu[]{192, 168, 1, 5, 0x51, 0xdc, 0xc7, 0xea};
  const uint8_t* field = response->data;
  unsigned matched = 0;
  for (unsigned i = 0; i < response->param_num; ++i) {
    const auto key = field[0] | (unsigned(field[1]) << 8);
    const auto length = field[2] | (unsigned(field[3]) << 8);
    if (key == kKeyLidarPointDataHostIpCfg || key == kKeyLidarImuHostIpCfg) {
      assert(length == sizeof(point));
      assert(std::memcmp(field + 4, key == kKeyLidarPointDataHostIpCfg ? point : imu, length) == 0);
      ++matched;
    }
    field += 4 + length;
  }
  assert(matched == 2);
  ++completions;
}
void Rmc(livox_status s, uint32_t, LivoxLidarRmcSyncTimeResponse* response, void*) {
  assert(response && (s == 0) == (response->ret == 0));
  result = s;
  ++completions;
}
void Bias(livox_status s, uint32_t, const LivoxAgrasImuBias* value, void*) {
  if (value) bias = *value;
  result = s;
  ++completions;
}
void Reboot(livox_status s, uint32_t, LivoxLidarRebootResponse* response, void*) {
  assert(s == 0 && response && response->ret_code == 0);
  ++completions;
}

template <class Predicate>
void Wait(Predicate done) {
  const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(10);
  while (!done()) {
    assert(std::chrono::steady_clock::now() < until);
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
  }
}
template <class Function>
void Call(Function send, livox_status expected = kLivoxLidarStatusSuccess) {
  const auto last = completions.load();
  result = 0;
  assert(send() == 0);
  Wait([last] { return completions.load() == last + 1; });
  assert(result == expected);
}
}  // namespace

int main(int argc, char** argv) {
  assert(argc == 2 && LivoxLidarSdkInit(argv[1]));
  SetLivoxLidarPointCloudCallBack(Point, nullptr);
  SetLivoxLidarImuDataCallback(Imu, nullptr);
  SetLivoxLidarInfoChangeCallback(Discover, nullptr);
  SetLivoxLidarInfoCallback(Status, nullptr);
  Wait([] { return discoveries && seen_points && seen_imu; });
  const auto id = handle.load();
  assert(!status_updates);
  Call([&] { return QueryLivoxLidarInternalInfo(id, Info, nullptr); });
  Wait([] { return status_updates > 0; });
  Call([&] { return SetLivoxLidarWorkMode(id, kLivoxLidarNormal, Done, nullptr); });
  Call([&] { return SetLivoxLidarPclDataType(id, kLivoxLidarCartesianCoordinateHighData, Done, nullptr); });
  Call([&] { return SetLivoxLidarScanPattern(id, kLivoxLidarScanPatternNoneRepetive, Done, nullptr); });
  Call([&] { return EnableLivoxLidarImuData(id, Done, nullptr); });
  Call([&] { return SetLivoxLidarPclDataType(id, kLivoxLidarCartesianCoordinateLowData, Done, nullptr); },
       kLivoxLidarStatusNotSupported);
  Call([&] { return DisableLivoxLidarImuData(id, Done, nullptr); }, kLivoxLidarStatusNotSupported);
  Call([&] { return SetLivoxLidarWorkMode(id, kLivoxLidarWakeUp, Done, nullptr); },
       kLivoxLidarStatusNotSupported);
  Call([&] { return QueryLivoxLidarInternalInfo(id, Info, nullptr); });
  FovCfg window{10, 210, -6, 49, 0};
  Call([&] { return SetLivoxLidarFovCfg0(id, &window, Done, nullptr); });
  Call([&] { return EnableLivoxLidarFov(id, 1, Done, nullptr); });
  Call([&] { return DisableLivoxLidarFov(id, Done, nullptr); });
  Call([&] { return LivoxAgrasSetWorkState(id, 2, Done, nullptr); });
  Call([&] { return LivoxAgrasReadImuBias(id, Bias, nullptr); });
  const float residual[3]{0.01f, -0.012f, 0.001f};
  uint8_t expected[12];
  std::memcpy(expected, bias.gyro_rad_s_le, 12);
  Call([&] { return LivoxAgrasApplyGyroResidual(id, 2, expected, residual, Bias, nullptr); });
  Call([&] { return LivoxAgrasApplyGyroResidual(id, 2, expected, residual, Bias, nullptr); },
       kLivoxLidarStatusFailure);
  const std::string content = "GPRMC,000000.00,A,3100.000,N,12100.000,E,0,0,031226,,";
  unsigned csum = 0;
  for (unsigned char ch : content) csum ^= ch;
  char hex[3];
  std::snprintf(hex, sizeof(hex), "%02X", csum);
  const auto rmc = "$" + content + "*" + hex;
  Call([&] { return SetLivoxLidarRmcSyncTime(id, rmc.c_str(), rmc.size(), Rmc, nullptr); });
  Call([&] { return SetLivoxLidarRmcSyncTime(id, rmc.c_str(), rmc.size(), Rmc, nullptr); },
       kLivoxLidarStatusFailure);
  Call([&] { return LivoxLidarRequestReboot(id, Reboot, nullptr); });
  Wait([] { return discoveries >= 2; });
  Call([&] { return SetLivoxLidarWorkMode(id, kLivoxLidarNormal, Done, nullptr); });
  LivoxLidarSdkUninit();
  std::printf("SDK2 callbacks: %u point packets, %u IMU, %u discoveries, %u completions\n",
              seen_points.load(), seen_imu.load(), discoveries.load(), completions.load());
}
