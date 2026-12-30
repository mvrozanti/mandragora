"""An always-on service that starts heavy work when asked, as a build daemon or a model server does."""

import os
import subprocess
import sys
import time

while not os.path.exists("/run/go"):
    time.sleep(0.5)
code = subprocess.run([sys.executable, sys.argv[1], "4000", "150"]).returncode
print("worker ended", code, flush=True)
while True:
    time.sleep(5)
