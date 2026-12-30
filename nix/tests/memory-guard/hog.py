"""Take argv[1] MB at argv[2] MB a second, then keep all of it in use."""

import os
import sys
import time

STEP = 20
size, rate = int(sys.argv[1]), int(sys.argv[2])
held = []
for _ in range(size // STEP):
    held.append(os.urandom(STEP << 20))
    time.sleep(STEP / rate)
while True:
    for block in held:
        block[::4096]
    time.sleep(0.2)
