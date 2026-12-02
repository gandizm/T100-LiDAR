// Same calls into each unmodified Release DSO. Directly link the SDK observer symbol.
#include "comm/pub_handler.h"
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iomanip>
#include <iostream>
#include <mutex>
#include <sched.h>
#include <sys/resource.h>
#include <thread>
#include <zlib.h>

using namespace livox_ros;
using Clock = std::chrono::steady_clock;
constexpr unsigned slots = 96;
constexpr uint32_t handle = 0x0200007fU;
constexpr uint64_t base = 1700000000000000000ULL;
constexpr uint64_t packet_dt = 480000, slot_dt = 5000, imu_dt = 5000000;
extern void ingress(uint32_t, uint8_t, LivoxLidarEthernetPacket*, void*)
    asm("_ZN9livox_ros10PubHandler30OnLivoxLidarPointCloudCallbackEjhP24LivoxLidarEthernetPacketPv");

static_assert(sizeof(PointXyzlt)==26 && sizeof(LivoxLidarEthernetPacket)==37);
constexpr unsigned header_size = offsetof(LivoxLidarEthernetPacket, data);
unsigned packets, points = 0, frames = 0, imus = 0;
uLong point_crc=0, imu_crc=0;
std::mutex done_mutex;
std::condition_variable done;
bool complete = false;

void require(bool ok) { if (!ok) std::abort(); }
void pin(int cpu) {
  cpu_set_t mask; CPU_ZERO(&mask); CPU_SET(cpu, &mask);
  require(sched_setaffinity(0, sizeof(mask), &mask)==0);
}
double cpu_seconds() {
  rusage r{}; require(getrusage(RUSAGE_SELF, &r)==0);
  return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec)*1e-6;
}
void consume_cloud(PointFrame* frame, void*) {
  require(frame->lidar_num==1 && sched_getcpu()==3);
  const auto& p=frame->lidar_point[0];
  require(p.handle==handle && p.points_num && p.points_num%slots==0);
  require(frame->base_time[0]==base+points*slot_dt);
  require(p.points[0].line==0 && p.points[p.points_num-1].line==3);
  require(p.points[p.points_num-1].offset_time==base+(points+p.points_num-1ULL)*slot_dt);
  ++frames;
  point_crc=crc32(point_crc,reinterpret_cast<const Bytef*>(&frame->base_time[0]),8);
  point_crc=crc32(point_crc,reinterpret_cast<const Bytef*>(&p.points_num),4);
  point_crc=crc32(point_crc,reinterpret_cast<const Bytef*>(p.points),p.points_num*sizeof(PointXyzlt));
  points+=p.points_num;
  if (points==packets*slots) {
    std::lock_guard<std::mutex> lock(done_mutex); complete=true; done.notify_one();
  }
}
void consume_imu(ImuData* p, void*) {
  require(p->handle==handle && p->time_stamp==base+imus*imu_dt);
  require(p->acc_z==1 && p->gyro_y==-.5f);
  const float axes[]={p->gyro_x,p->gyro_y,p->gyro_z,p->acc_x,p->acc_y,p->acc_z};
  imu_crc=crc32(imu_crc,reinterpret_cast<const Bytef*>(&p->time_stamp),8);
  imu_crc=crc32(imu_crc,reinterpret_cast<const Bytef*>(axes),sizeof(axes));
  ++imus;
}

int main(int argc,char** argv) {
  require(argc==3);
  packets=static_cast<unsigned>(std::stoul(argv[1]));
  const bool paced=std::string(argv[2])=="realtime";
  alignas(16) std::array<std::array<uint8_t,header_size+14*slots>,32> pkt{};
  for(unsigned k=0;k<pkt.size();++k) {
    auto* p=reinterpret_cast<LivoxLidarEthernetPacket*>(pkt[k].data());
    p->version=1; p->length=pkt[k].size(); p->dot_num=slots; p->time_interval=4800;
    p->data_type=kLivoxLidarCartesianCoordinateHighData; p->time_type=1;
    for (unsigned j=0;j<slots;++j) {
      auto* rec=p->data+14*j;
      const int32_t xyz[]={5000+int(k*7+j),-1500-int(3*j),375+int(11*k+2*j)};
      std::memcpy(rec,xyz,12); rec[12]=1+(k+3*j)%251; rec[13]=(k+5*j)&255;
    }
  }
  alignas(16) std::array<uint8_t,header_size+24> imu{};
  auto* m=reinterpret_cast<LivoxLidarEthernetPacket*>(imu.data());
  m->version=1; m->length=imu.size(); m->dot_num=1; m->data_type=kLivoxLidarImuData; m->time_type=1;

  auto& handler=pub_handler();
  LidarExtParameter identity{}; identity.handle=handle; identity.lidar_type=kLivoxLidarType;
  handler.AddLidarsExtParam(identity);
  handler.SetPointCloudsCallback(consume_cloud,nullptr);
  handler.SetImuDataCallback(consume_imu,nullptr);
  pin(3); handler.SetPointCloudConfig(10); pin(2); // worker inherits CPU 3
  const auto start=Clock::now(); const auto cpu0=cpu_seconds();
  unsigned sent_imu=0;
  for(unsigned n=0;n<packets;++n) {
    const uint64_t ts=base+n*packet_dt;
    if(paced) std::this_thread::sleep_until(start+std::chrono::nanoseconds(n*packet_dt));
    auto* p=reinterpret_cast<LivoxLidarEthernetPacket*>(pkt[n%pkt.size()].data());
    std::memcpy(p->timestamp,&ts,8); p->udp_cnt=n;
    ingress(handle,kLivoxLidarTypeMid360,p,&handler);
    if(sent_imu*imu_dt<=n*packet_dt) {
      const uint64_t t=base+sent_imu*imu_dt; std::memcpy(m->timestamp,&t,8);
      const float axes[]={float(sent_imu%7)/8,-.5f,.125f,.25f,-.75f,1.f};
      std::memcpy(m->data,axes,sizeof(axes)); m->udp_cnt=sent_imu++;
      ingress(handle,kLivoxLidarTypeMid360,m,&handler);
    }
  }
  std::unique_lock<std::mutex> lock(done_mutex);
  require(done.wait_for(lock,std::chrono::seconds(30),[]{return complete;}));
  lock.unlock();
  const auto wall=std::chrono::duration<double>(Clock::now()-start).count(), cpu=cpu_seconds()-cpu0;
  require(imus==(packets-1)*packet_dt/imu_dt+1);
  handler.Uninit();
  std::cout<<std::setprecision(9)<<"{\"points\":"<<points<<",\"frames\":"<<frames
           <<",\"imu\":"<<imus<<",\"point_crc32\":"<<point_crc<<",\"imu_crc32\":"<<imu_crc
           <<",\"window_wall_s\":"<<wall<<",\"window_cpu_s\":"<<cpu<<"}\n";
}
