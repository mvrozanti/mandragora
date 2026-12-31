import math
import struct
import subprocess
import sys

RATE = 44100
CYCLE = 8
SECONDS = 2 * CYCLE
LOW, HIGH = 250.0, 460.0
RATIO = 1.2
ECHO_S = 0.31
N = RATE * SECONDS


def pitch(t: float) -> float:
    return LOW + (HIGH - LOW) * (0.5 - 0.5 * math.cos(2 * math.pi * t / CYCLE))


def horn(phase: float) -> float:
    return sum(math.sin(k * phase) / k for k in range(1, 9))


phase = 0.0
dry = []
for n in range(N):
    phase += 2 * math.pi * pitch(n / RATE) / RATE
    dry.append(math.tanh(1.1 * (horn(phase) + 0.8 * horn(RATIO * phase))))

# The echo wraps around the end, so the file loops without a seam.
delay = int(ECHO_S * RATE)
wet = [dry[n] + 0.3 * dry[(n - delay) % N] for n in range(N)]
peak = max(map(abs, wet))
pcm = struct.pack(f"<{N}h", *(int(30000 * v / peak) for v in wet))
subprocess.run(
    ["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-",
     "-af", "lowpass=f=5000", "-c:a", "libvorbis", "-q:a", "3", sys.argv[1]],
    input=pcm, check=True,
)
