"""Run after sourcing Humble, in an isolated Linux network namespace.

python3 run.py UPSTREAM_WS INTEGRATED_WS SDK_PREFIX result.json
"""
import hashlib, json, os, resource, shlex, socket, statistics, subprocess, sys, tempfile, time
from pathlib import Path


def summary(x):
    x=sorted(x)
    def q(p):
        a=(len(x)-1)*p
        return x[int(a)]+(x[min(int(a)+1,len(x)-1)]-x[int(a)])*(a-int(a))
    return {k:round(v,4) for k,v in (("min",x[0]),("q25",q(.25)),("median",q(.5)),("q75",q(.75)),("max",x[-1]))}


root=Path(__file__).resolve().parent
up, integrated, sdk, output=map(Path,sys.argv[1:])
assert socket.if_nameindex()==[(1,"lo")]
temps=tempfile.TemporaryDirectory()
build=Path(temps.name)
children={}
meta={}
for version,ws in (("upstream",up),("agras_fork",integrated)):
    pkg=ws/"build/livox_ros_driver2"
    assert "CMAKE_BUILD_TYPE:STRING=Release" in (pkg/"CMakeCache.txt").read_text()
    flags=[]
    for s in (pkg/"CMakeFiles/livox_ros_driver2.dir/flags.make").read_text().splitlines():
        if s.startswith(("CXX_DEFINES = ","CXX_INCLUDES = ")): flags+=shlex.split(s.split(" = ",1)[1])
    libdir=ws/"install/livox_ros_driver2/lib"
    exe=build/version
    sources=[p for p in (ws/"src").iterdir() if (p/"src/comm/pub_handler.h").is_file()]
    assert len(sources)==1,sources
    env=dict(os.environ,LD_LIBRARY_PATH=f"{libdir}:{sdk/'lib'}:"+os.environ["LD_LIBRARY_PATH"])
    subprocess.run(["g++","-std=c++17","-O3",*flags,"-I"+str(sources[0]/"src"),"-I"+str(sdk/"include"),
                    str(root/"bench.cpp"),"-L"+str(libdir),"-llivox_ros_driver2","-L"+str(sdk/"lib"),
                    "-Wl,--as-needed","-llivox_lidar_sdk_shared","-pthread","-lz","-o",str(exe)],check=True,env=env)
    children[version]=exe,env
    meta[version]=hashlib.sha256((libdir/"liblivox_ros_driver2.so").read_bytes()).hexdigest()


def run(version,mode,n):
    exe,env=children[version]
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    t=time.monotonic()
    p=subprocess.run(["taskset","-c","2,3",str(exe),str(n),mode],env=env,check=True,capture_output=True,text=True)
    elapsed=time.monotonic()-t
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    r=json.loads(p.stdout.strip().splitlines()[-1])
    r["process_user_s"]=after.ru_utime-before.ru_utime
    r["process_system_s"]=after.ru_stime-before.ru_stime
    r["process_cpu_s"]=r["process_user_s"]+r["process_system_s"]
    r["process_wall_s"]=elapsed
    for meas in ("window","process"):
        r[meas+"_cpu_ms_per_Mpts"]=r[meas+"_cpu_s"]*1e9/r["points"]
    r["window_Mpts_per_s"]=r["points"]/r["window_wall_s"]/1e6
    return r


for v in children: run(v,"burst",2084)  # One separate preconditioning process per library.
rows={}; distributions={}; paired={}; truth={}
for mode,n in (("burst",41667),("realtime",6251)):
    runs=rows[mode]=[]
    for i in range(6):
        pair={}
        for v in list(children)[::1 if i%2==0 else -1]:
            pair[v]=run(v,mode,n)
            obs={k:pair[v][k] for k in ("points","frames","imu","point_crc32","imu_crc32")}
            assert obs==truth.setdefault(mode,obs) and obs["points"]==n*96
        runs.append(pair)
        print(mode,"pair",i+1,flush=True)
    keys=("window_Mpts_per_s","window_cpu_ms_per_Mpts","process_cpu_ms_per_Mpts",
          "process_user_s","process_system_s","process_wall_s")
    distributions[mode]={v:{k:summary([r[v][k] for r in runs]) for k in keys} for v in children}
    paired[mode]={k:summary([100*(r["agras_fork"][k]/r["upstream"][k]-1) for r in runs]) for k in keys}

output.write_text(json.dumps({"library_sha256":meta,"cpu_affinity":{"ingress":2,"frame_worker":3},
                "scope":"actual SDK observer to point/IMU callback with CRC32; no UDP, SDK discovery or DDS",
                "clock":"fixed type 1, 10 Hz frames; 96 points/packet, 200000 points/s nominal",
                "output_checks":truth,"distribution":distributions,"paired_delta_percent":paired,
                "observations":rows},indent=2)+"\n")
