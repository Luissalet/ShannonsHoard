"""The page asks the Hub with this app's own token from its first request, before anything else has been sent."""
import os
import subprocess
import sys
from pathlib import Path


def test_the_way_to_the_hub_carries_the_token_of_the_app_from_the_start(tmp_path):
    code = ("from shannon.app import app; from shannon.hoard_link import family; "
            "print(family.status()['app'], family._headers().get('Authorization', '')[:7])")
    env = {**os.environ, "SHANNON_DATA": str(tmp_path), "HOARD_HUB_URL": "http://127.0.0.1:9"}
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).parents[1], env=env, capture_output=True, text=True, timeout=120)
    assert out.stdout.split() == ["shannon", "Bearer"], out.stderr[-800:]
