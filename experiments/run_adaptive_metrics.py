"""12 adaptif kosuyu Spark ile (INPUT_MODE=metrics) kosar. Her kosudan once Spark yeniden kurulur,
cunku --speed 30 ile olay zamani gercek zamandan hizli akar ve Spark'in watermark'i sonraki kosularin
verisini 'gec gelen' sayip atar."""
import subprocess
import sys
import time

for scn in ("normal", "surge", "lane_drop", "direction_shift"):
    for seed in (1, 2, 3):
        subprocess.run(["docker", "compose", "up", "-d", "--force-recreate", "spark"], check=True)
        time.sleep(45)
        subprocess.run([sys.executable, "experiments/run_all.py", "--scenarios", scn, "--seeds", str(seed),
                        "--modes", "adaptive", "--force", "--input-mode", "metrics"], check=True)
