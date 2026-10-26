#!/usr/bin/env bash
# =============================================================================
# jetson_capabilities.sh — full capability profile of this Jetson
#
# Read-only inventory of hardware, JetPack/AI stack, peripherals and installed
# models, written as an organized report you can reuse when planning projects.
#
# Output: ~/JETSON_PROFILE/<hostname>_<YYYYMMDD-HHMM>/
#           REPORT.md        human-readable summary (start here)
#           summary.json     machine-readable key facts
#           raw/*.txt        full command outputs
#         and a .tar.gz of that folder.
#
# Usage:
#   bash jetson_capabilities.sh            # inventory only (~1 min)
#   bash jetson_capabilities.sh --bench    # + short GPU/memory/disk/LLM benchmarks (~3-5 min)
#
# It asks for the sudo password once (for nvpmodel / jetson_clocks / tegrastats).
# =============================================================================
set -u
BENCH=0; [ "${1:-}" = "--bench" ] && BENCH=1

OUT="$HOME/JETSON_PROFILE/$(hostname)_$(date +%Y%m%d-%H%M)"
RAW="$OUT/raw"; mkdir -p "$RAW"
REPORT="$OUT/REPORT.md"
PYV="$HOME/Downloads/ascl-voice-agent/.venv/bin/python"   # has torch (L4T wheel)
[ -x "$PYV" ] || PYV="$(command -v python3)"

say()  { printf '%s\n' "$*" >> "$REPORT"; }
cap()  { local name="$1"; shift; { echo "\$ $*"; bash -c "$*" 2>&1; } > "$RAW/$name.txt"; }
val()  { bash -c "$*" 2>/dev/null | head -1 | tr -d '\0' | sed 's/[[:space:]]*$//'; }
row()  { say "| $1 | ${2:-n/a} |"; }

echo "Profiling $(hostname) -> $OUT"
sudo -v && SUDO="sudo -n" || { SUDO=""; echo "(no sudo: power/clock details will be partial)"; }

# ----------------------------------------------------------------- raw captures
echo "[1/6] platform"
cap model        "cat /proc/device-tree/model; echo; cat /proc/device-tree/serial-number 2>/dev/null | head -c 4; echo '…(serial truncated)'"
cap l4t          "cat /etc/nv_tegra_release"
cap jetpack      "dpkg-query --show nvidia-jetpack nvidia-l4t-core 2>/dev/null; apt-cache show nvidia-jetpack 2>/dev/null | grep -E '^(Version|Depends)' | head -3"
cap os           "lsb_release -a; uname -a"
cap cpu          "lscpu"
cap memory       "free -h; echo; cat /proc/meminfo | head -5; echo; swapon --show; echo; zramctl 2>/dev/null"
cap storage      "lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL; echo; df -hT -x tmpfs -x devtmpfs -x squashfs"
cap nvpmodel     "$SUDO nvpmodel -q --verbose 2>/dev/null || nvpmodel -q; echo; grep -E 'POWER_MODEL ID' /etc/nvpmodel.conf"
cap clocks       "$SUDO jetson_clocks --show"
cap tegrastats   "timeout 4 $SUDO tegrastats --interval 1000"
cap thermal      "for z in /sys/devices/virtual/thermal/thermal_zone*; do printf '%-18s %s C\n' \"\$(cat \$z/type)\" \"\$(( \$(cat \$z/temp) / 1000 ))\"; done"
cap fan          "cat /sys/devices/platform/pwm-fan/hwmon/hwmon*/pwm1 2>/dev/null || ls /sys/class/hwmon/*/ 2>/dev/null"

echo "[2/6] AI / GPU software stack"
cap cuda         "ls -d /usr/local/cuda*; /usr/local/cuda/bin/nvcc --version"
cap cudnn_trt    "dpkg -l | grep -Ei 'cudnn|tensorrt|nvinfer|vpi|deepstream|libnvvpi|opencv|vulkan|multimedia-api' | awk '{print \$2, \$3}'"
cap trt_python   "python3 -c 'import tensorrt as t; print(\"tensorrt\", t.__version__)'"
cap opencv       "python3 -c 'import cv2; print(\"opencv\", cv2.__version__); print(\"cuda devices:\", cv2.cuda.getCudaEnabledDeviceCount() if hasattr(cv2, \"cuda\") else 0)'; python3 -c 'import cv2; print(cv2.getBuildInformation())' | grep -Ei 'CUDA|cuDNN|GStreamer|NVIDIA' | head -15"
cap torch        "$PYV -c 'import torch,sys; print(\"python\", sys.version.split()[0]); print(\"torch\", torch.__version__); print(\"cuda_available\", torch.cuda.is_available()); print(\"device\", torch.cuda.get_device_name(0) if torch.cuda.is_available() else \"-\"); p=torch.cuda.get_device_properties(0) if torch.cuda.is_available() else None; print(\"sm\", f\"{p.major}.{p.minor}\" if p else \"-\"); print(\"multiprocessors\", p.multi_processor_count if p else \"-\"); print(\"gpu_mem_GB\", round(p.total_memory/1e9,1) if p else \"-\"); import torch.backends.cudnn as c; print(\"cudnn\", c.version())'"
cap ctranslate2  "$PYV -c 'import ctranslate2 as c; print(\"ctranslate2\", c.__version__, \"cuda_devices:\", c.get_cuda_device_count())'"
cap onnxruntime  "$PYV -c 'import onnxruntime as o; print(\"onnxruntime\", o.__version__, o.get_available_providers())'"
cap dla          "ls /dev | grep -Ei 'nvdla|dla'; ls /sys/devices/platform 2>/dev/null | grep -i dla"
cap pva          "ls /dev | grep -i pva"
cap docker       "docker --version; docker info 2>/dev/null | grep -Ei 'runtime|storage driver|server version'; dpkg -l | grep -i nvidia-container | awk '{print \$2, \$3}'"
cap jtop         "pip3 show jetson-stats 2>/dev/null | head -2"
cap pip_venv     "$PYV -m pip list --format=freeze"
cap pip_system   "python3 -m pip list --format=freeze"

echo "[3/6] models and services"
cap ollama       "ollama --version; ollama list; echo; ollama ps"
cap ollama_store "du -sh /usr/share/ollama/.ollama/models ~/.ollama/models 2>/dev/null"
cap hf_cache     "du -sh ~/.cache/huggingface 2>/dev/null; ls ~/.cache/huggingface/hub 2>/dev/null"
cap piper        "ls -l /opt/piper/voices 2>/dev/null; /opt/piper/piper --version 2>/dev/null"
cap services     "systemctl list-unit-files --state=enabled --no-pager | grep -Ei 'ollama|ascl|docker|nvargus|jtop|ssh|amanah' ; systemctl --failed --no-pager"
cap ports        "ss -ltnp 2>/dev/null | head -40"

echo "[4/6] peripherals"
cap cameras      "v4l2-ctl --list-devices 2>/dev/null; ls -l /dev/video* 2>/dev/null; for d in /dev/video*; do echo \"== \$d\"; v4l2-ctl -d \$d --list-formats-ext 2>/dev/null | head -20; done"
cap csi          "ls /dev | grep -Ei 'nvhost-vi|nvcsi|argus'; systemctl is-active nvargus-daemon"
cap audio        "arecord -l; echo; aplay -l; echo; pactl list short sinks 2>/dev/null; pactl list short sources 2>/dev/null"
cap usb          "lsusb; echo; lsusb -t"
cap pci          "lspci 2>/dev/null"
cap network      "ip -br addr; echo; ip route | head -5; echo; nmcli -t -f DEVICE,TYPE,STATE,CONNECTION dev 2>/dev/null; iw dev 2>/dev/null | grep -E 'Interface|type|channel'"
cap bluetooth    "hciconfig -a 2>/dev/null || bluetoothctl list 2>/dev/null"
cap gpio_i2c_spi "ls /dev | grep -Ei '^i2c|^spidev|^gpiochip|ttyTHS|ttyUSB|ttyACM|can'; ip -br link | grep -i can"
cap ros          "printenv | grep -i ros; ls /opt/ros 2>/dev/null"

# ----------------------------------------------------------------- benchmarks
if [ "$BENCH" = 1 ]; then
  echo "[5/6] benchmarks (GPU fp16/fp32 matmul, memory copy, disk, LLM tokens/s)"
  cap bench_gpu "$PYV - <<'PY'
import torch, time
if not torch.cuda.is_available():
    print('no CUDA'); raise SystemExit
d='cuda'
for dt,name in ((torch.float16,'fp16'),(torch.float32,'fp32')):
    n=4096; a=torch.randn(n,n,device=d,dtype=dt); b=torch.randn(n,n,device=d,dtype=dt)
    for _ in range(3): a@b
    torch.cuda.synchronize(); t=time.time(); it=20
    for _ in range(it): a@b
    torch.cuda.synchronize(); dtm=time.time()-t
    print(f'matmul {name}: {2*n**3*it/dtm/1e12:.2f} TFLOPS')
x=torch.empty(int(256e6),dtype=torch.uint8,device=d); y=torch.empty_like(x)
for _ in range(3): y.copy_(x)
torch.cuda.synchronize(); t=time.time()
for _ in range(20): y.copy_(x)
torch.cuda.synchronize(); print(f'device memory copy: {2*x.numel()*20/(time.time()-t)/1e9:.1f} GB/s')
PY"
  cap bench_disk "cd \$HOME && dd if=/dev/zero of=.jp_ddtest bs=1M count=1024 oflag=direct 2>&1 | tail -1; dd if=.jp_ddtest of=/dev/null bs=1M iflag=direct 2>&1 | tail -1; rm -f .jp_ddtest"
  if command -v ollama >/dev/null && ollama list 2>/dev/null | grep -q 'qwen2.5:7b-instruct-q4_K_M'; then
    cap bench_llm "curl -s http://127.0.0.1:11434/api/generate -d '{\"model\":\"qwen2.5:7b-instruct-q4_K_M\",\"prompt\":\"Explain edge AI in 120 words.\",\"stream\":false,\"options\":{\"num_predict\":160}}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(\"eval tokens/s:\", round(d[\"eval_count\"]/(d[\"eval_duration\"]/1e9),1)); print(\"prompt tokens/s:\", round(d.get(\"prompt_eval_count\",0)/max(d.get(\"prompt_eval_duration\",1)/1e9,1e-9),1)); print(\"load s:\", round(d.get(\"load_duration\",0)/1e9,2))'"
  fi
  cap tegrastats_load "timeout 4 $SUDO tegrastats --interval 1000"
else
  echo "[5/6] benchmarks skipped (use --bench)"
fi

# ----------------------------------------------------------------- report
echo "[6/6] writing report"
G() { grep -m1 -E "^$2" "$RAW/$1.txt" 2>/dev/null | sed -E "s/^$2[[:space:]]*//" ; }

MODEL="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null)"
L4T="$(val "head -1 /etc/nv_tegra_release | sed 's/# //;s/, GCID.*//'")"
JP="$(val "dpkg-query -W -f='\${Version}' nvidia-jetpack")"
CPUS="$(nproc) cores — $(val "lscpu | grep 'Model name' | sed 's/Model name:[[:space:]]*//'")"
MEM="$(val "free -h | awk '/Mem:/{print \$2\" total, \"\$7\" available\"}'")"
DISK="$(val "df -h / | awk 'NR==2{print \$2\" total, \"\$4\" free on /\"}'")"
PMODE="$(grep -m1 -iE 'Power Mode' "$RAW/nvpmodel.txt" 2>/dev/null | sed 's/.*: *//')"
CUDA="$(grep -m1 -oE 'release [0-9.]+' "$RAW/cuda.txt" 2>/dev/null | sed 's/release //')"
TRT="$(grep -m1 -E '^tensorrt ' "$RAW/trt_python.txt" 2>/dev/null | cut -d' ' -f2)"
[ -z "$TRT" ] && TRT="$(grep -m1 -E '^(tensorrt|libnvinfer[0-9]+) ' "$RAW/cudnn_trt.txt" 2>/dev/null | cut -d' ' -f2)"
CUDNN="$(grep -m1 -E '^libcudnn[0-9]+ ' "$RAW/cudnn_trt.txt" 2>/dev/null | cut -d' ' -f2)"
VPI="$(grep -m1 -E '^(libnvvpi[0-9]+|vpi[0-9]+-dev|nvidia-vpi) ' "$RAW/cudnn_trt.txt" 2>/dev/null | cut -d' ' -f2)"
OCV="$(G opencv 'opencv')"; OCVC="$(G opencv 'cuda devices:')"
TORCH="$(G torch 'torch')"; TCUDA="$(G torch 'cuda_available')"; GPUN="$(G torch 'device')"
SM="$(G torch 'sm')"; SMS="$(G torch 'multiprocessors')"; GMEM="$(G torch 'gpu_mem_GB')"
CT2="$(grep -m1 '^ctranslate2' "$RAW/ctranslate2.txt" 2>/dev/null)"
ORT="$(grep -m1 '^onnxruntime' "$RAW/onnxruntime.txt" 2>/dev/null)"
DLA="$(grep -v '^\$ ' "$RAW/dla.txt" 2>/dev/null | grep -ci dla)"
DOCK="$(grep -m1 -E 'Docker version' "$RAW/docker.txt" 2>/dev/null)"
NVRT="$(grep -qi 'nvidia' "$RAW/docker.txt" 2>/dev/null && echo yes || echo no)"
CAMS="$(ls /dev/video* 2>/dev/null | wc -l)"
NMODELS="$(ollama list 2>/dev/null | tail -n +2 | wc -l)"
MAXT="$(grep -v '^\$ ' "$RAW/thermal.txt" 2>/dev/null | awk '$NF=="C" && $(NF-1)~/^-?[0-9]+$/{print $(NF-1)" C ("$1")"}' | sort -n | tail -1)"

: > "$REPORT"
say "# Jetson Capability Profile — $(hostname)"
say ""
say "Generated $(date '+%Y-%m-%d %H:%M %Z') by \`jetson_capabilities.sh\`. Raw outputs are in \`raw/\`."
say ""
say "## 1. Platform"
say "| Item | Value |"; say "|---|---|"
row "Board" "$MODEL"; row "L4T" "$L4T"; row "JetPack" "$JP"
row "OS" "$(val "lsb_release -ds") / kernel $(uname -r)"
row "CPU" "$CPUS"; row "Memory (unified CPU+GPU)" "$MEM"; row "Root storage" "$DISK"
row "Power mode" "$PMODE"
say ""
say "## 2. GPU and accelerators"
say "| Item | Value |"; say "|---|---|"
row "GPU (from torch)" "$GPUN"; row "Compute capability" "$SM"; row "Streaming multiprocessors" "$SMS"
row "GPU-visible memory" "${GMEM:+$GMEM GB}"; row "DLA device nodes found" "$DLA"
row "PVA nodes" "$(grep -v '^\$ ' "$RAW/pva.txt" 2>/dev/null | grep -c .)"
say ""
say "## 3. AI software stack"
say "| Component | Version / status |"; say "|---|---|"
row "CUDA" "$CUDA"; row "cuDNN" "$CUDNN"; row "TensorRT" "$TRT"; row "VPI" "$VPI"
row "OpenCV" "$OCV (CUDA devices: ${OCVC:-0})"
row "PyTorch (project venv)" "$TORCH, CUDA available: $TCUDA"
row "CTranslate2" "$CT2"; row "ONNX Runtime" "$ORT"
row "Docker" "${DOCK:-not installed} (NVIDIA runtime: $NVRT)"
row "Ollama models" "$NMODELS installed (see raw/ollama.txt)"
say ""
say "## 4. Peripherals"
say "| Item | Value |"; say "|---|---|"
row "USB/V4L2 video devices" "$CAMS"; row "CSI / Argus" "$(tail -1 "$RAW/csi.txt" 2>/dev/null)"
row "Audio capture cards" "$(grep -c '^card' <(arecord -l 2>/dev/null))"
row "Audio playback cards" "$(grep -c '^card' <(aplay -l 2>/dev/null))"
row "Network interfaces" "$(ip -br link | awk '$1!="lo"{printf "%s(%s) ", $1, $2}')"
row "Serial / I2C / SPI / CAN" "$(grep -v '^\$ ' "$RAW/gpio_i2c_spi.txt" 2>/dev/null | grep -c .) device nodes"
row "Hottest zone now" "$MAXT"
say ""
if [ "$BENCH" = 1 ]; then
  say "## 5. Benchmarks"
  say '```'; cat "$RAW/bench_gpu.txt" "$RAW/bench_disk.txt" "$RAW/bench_llm.txt" 2>/dev/null | grep -v '^\$' >> "$REPORT"; say '```'
  say ""
fi
say "## 6. Installed Ollama models"
say '```'; ollama list 2>/dev/null >> "$REPORT"; say '```'
say ""
say "## 7. Raw files"
for f in "$RAW"/*.txt; do say "- \`raw/$(basename "$f")\`"; done

# summary.json (key facts only)
python3 - "$OUT" <<PY
import json, sys
d = {
 "hostname": "$(hostname)", "board": """$MODEL""", "l4t": """$L4T""", "jetpack": "$JP",
 "cpu": """$CPUS""", "memory": "$MEM", "disk_root": "$DISK", "power_mode": "$PMODE",
 "gpu": "$GPUN", "compute_capability": "$SM", "sms": "$SMS",
 "cuda": "$CUDA", "cudnn": "$CUDNN", "tensorrt": "$TRT", "vpi": "$VPI",
 "opencv": "$OCV", "torch": "$TORCH", "torch_cuda": "$TCUDA",
 "dla_nodes": "$DLA", "video_devices": "$CAMS", "ollama_models": "$NMODELS",
 "benchmarked": bool($BENCH),
}
json.dump(d, open(sys.argv[1] + "/summary.json", "w"), indent=2)
PY

tar -C "$(dirname "$OUT")" -czf "$OUT.tar.gz" "$(basename "$OUT")"
echo
echo "Report : $REPORT"
echo "Archive: $OUT.tar.gz"
echo
sed -n '1,60p' "$REPORT"
