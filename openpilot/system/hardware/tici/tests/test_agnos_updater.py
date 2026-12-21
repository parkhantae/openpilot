import json
import os
import pytest
import requests

TEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)))
XZ_MAGIC = b"\xfd7zXZ\x00"


class TestAgnosUpdater:

  @pytest.mark.parametrize("manifest", ["agnos.json", "agnos-tici.json"])
  def test_manifest(self, manifest):
    with open(os.path.join(TEST_DIR, "..", manifest)) as f:
      m = json.load(f)

    for img in m:
      # GitHub release assets redirect to a generic binary download. Check the
      # XZ signature and stop after the header even if the host ignores Range.
      with requests.get(img["url"], headers={"Range": "bytes=0-5"}, stream=True, timeout=15) as r:
        r.raise_for_status()
        assert r.raw.read(len(XZ_MAGIC)) == XZ_MAGIC, img["name"]
      if not img['sparse']:
        assert img['hash'] == img['hash_raw']
