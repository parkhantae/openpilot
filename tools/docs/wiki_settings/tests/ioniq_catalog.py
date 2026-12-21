"""Build a temporary catalog for the unchanged carrot-wip count assertions."""
import json
from pathlib import Path


def write_shared_catalog(source: Path, directory: Path) -> Path:
  catalog = json.loads(source.read_text(encoding="utf-8"))
  catalog["params"] = [p for p in catalog["params"] if p["name"] != "CarrotNaviOnroad"]
  groups = list(catalog["menu"])
  while groups:
    group = groups.pop()
    groups.extend(group.get("groups", []))
    if "CarrotNaviOnroad" in group.get("params", []):
      group["params"].remove("CarrotNaviOnroad")
  path = directory / "shared_settings.json"
  path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
  return path
