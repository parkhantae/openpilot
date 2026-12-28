"""Prepare a local Porter merge for review. Never commit or push."""
import json
from pathlib import Path
import re
import subprocess
import tempfile

PORTER = "https://github.com/parkhantae/openpilot.git"
CARROT = "https://github.com/ajouatom/openpilot.git"
CATALOG = Path("openpilot/selfdrive/carrot_settings.json")
WIKI_TESTS = Path("tools/docs/wiki_settings/tests")
GUIDES = {
  Path("docs/user/en/settings.md"): (
    "The current `carrot_settings.json` contains **{TOTAL} parameters**",
    "| Driving control | {DRIVING} |", "| ATC · Auto Turn | {ATC} |", "| Vehicle and hardware | {VEHICLE} |",
    "| Display | {DISPLAY} |", "| System | {SYSTEM} |",
    "These {TOP} top-level settings ({DRIVING} including detail and search-only entries)",
    "Display contains {DISPLAY} settings.",
  ),
  Path("docs/user/ko/settings.md"): (
    "현재 `carrot_settings.json`에는 **{TOTAL}개 파라미터**",
    "| 주행 제어 | {DRIVING} |", "| ATC · 자동회전 | {ATC} |", "| 차량·하드웨어 | {VEHICLE} |",
    "| 화면 표시 | {DISPLAY} |", "| 시스템 | {SYSTEM} |",
    "주행 제어는 주행 동작에 영향을 줄 수 있는 상위 {TOP}개(상세·검색 전용 포함 {DRIVING}개)",
    "차량·하드웨어에는 검색 전용 운전자 감시 예외 설정을 포함해 {VEHICLE}개가 있습니다.",
    "화면 표시에는 {DISPLAY}개 항목이 있습니다.",
  ),
}
# Only the catalogue size may change in these expressions. Keep all other edits.
ASSERTIONS = {
  "test_ci_check.py": (
    ('self.assertEqual(stored["result"]["settings"], {})', "len(params)"),
  ),
  "test_generate.py": (
    ("self.assertEqual(len(result.generated_settings), {})", "expected_count"),
    ('self.assertEqual(result.index["review"], {{"current": 0, "needs_review": {}}})', "expected_count"),
    ("self.assertEqual(len(result.pages), ({} * 3) + 2)", "expected_count"),
    ("self.assertEqual(len(setting_pages), {} * 3)", "expected_count"),
  ),
}


def git(*args):
  return subprocess.check_output(["git", *args], text=True)


def adapt_counts(filename, base, ours, incoming):
  """Replace upstream numeric assertions only when both sides still match the known test."""
  for template, expression in ASSERTIONS[filename]:
    pattern = re.compile(r"^( +)" + re.escape(template.format("COUNT")).replace("COUNT", r"([0-9]+)") + "$", re.MULTILINE)
    old, new = pattern.findall(base), pattern.findall(incoming)
    if len(old) != 1 or len(new) != 1 or old[0][0] != new[0][0]:
      continue
    indent = old[0][0]
    check = indent + template.format(expression)
    if ours.splitlines().count(check) != 1:
      continue
    # Use the same anchor on both sides so an upstream assertion immediately
    # after the count is an independent insertion, not a competing edit.
    names = indent + 'self.assertCountEqual(result.index["settings"], [param["name"] for param in params])'
    if "len(result.generated_settings)" in check and check + "\n" + names + "\n" in ours:
      check += "\n" + names
    base, incoming = (pattern.sub(check, text) for text in (base, incoming))
  return base, incoming


def align_guide_counts(path, base, ours, incoming):
  """Use only the staged, unambiguous catalogue. Let Git merge all prose."""
  if git("ls-files", "-u", "--", str(CATALOG)) or not git("ls-files", "--", str(CATALOG)):
    return None

  def names(node):
    if "groups" in node and "params" not in node:
      return [name for group in node["groups"] for name in names(group)]
    if "groups" not in node and isinstance(node["params"], list):
      return node["params"]
    raise ValueError("unexpected menu")

  try:
    data = json.loads(git("show", f":{CATALOG}"))
    menus = {section["id"]: names(section) for section in data["menu"]}
    keys = [key for menu in menus.values() for key in menu]
    params = {param["name"]: param for param in data["params"]}
    if (len(menus) != len(data["menu"]) or len(params) != len(data["params"]) or
        not keys or len(keys) != len(set(keys)) or set(keys) != set(params)):
      return None
    counts = {key: len(menu) for key, menu in menus.items()}
    counts["TOTAL"] = len(keys)
    counts["TOP"] = sum(not (params[key].get("detail_parent") or params[key].get("search_only")) for key in menus["DRIVING"])
  except (ValueError, TypeError, KeyError):
    return None
  texts = (base, ours, incoming)
  for template in GUIDES[path]:
    fields = re.findall(r"\{(\w+)\}", template)
    if not counts.keys() >= set(fields):
      return None
    prefix = template.format_map(dict.fromkeys(fields, "COUNT"))
    pattern = re.compile("^" + re.escape(prefix).replace("COUNT", r"[0-9]+"), re.MULTILINE)
    if all(len(pattern.findall(text)) <= 1 for text in texts):
      texts = tuple(pattern.sub(template.format_map(counts), text) for text in texts)
  return texts


def compact_description(text, ending="함.", *, omit_particle=False):
  """Change only known formal endings, retaining conditions, numbers and negation."""
  text = text.replace("두 기기를 재시작하세요.", "두 기기 재시작 필요.")
  text = text.replace("있습니다.", "있음.").replace("없습니다.", "없음.")
  if omit_particle:
    text = re.sub(r"(?<=[가-힣])[을를] 사용합니다[.](?=\s|$)", " 사용합니다.", text)
  return re.sub(r"(?<=[가-힣])합니다[.](?=\s|$)", ending, text)


def align_descriptions(base, ours, incoming):
  """Undo a fork-only style edit when upstream shortened the same Korean sentence."""
  # Compare the complete description, including all numbers, conditions and other lines.
  def descriptions(content):
    params = json.loads(content)["params"]
    by_name = {item["name"]: item.get("descr") for item in params}
    if len(by_name) != len(params):
      raise ValueError("duplicate setting name")
    return by_name

  try:
    before, local, remote = map(descriptions, (base, ours, incoming))
  except (ValueError, KeyError, TypeError, AttributeError):
    return ours
  for name, text in before.items():
    left, right = local.get(name), remote.get(name)
    if not all(isinstance(desc, str) for desc in (text, left, right)) or len({text, left, right}) != 3:
      continue
    if "니다." in right or "세요." in right:
      continue
    short = compact_description(text, ending="")
    if compact_description(text) != left or right not in (short, compact_description(text, ending="", omit_particle=True)):
      continue
    # A unique, standalone JSON field keeps titles, defaults and other settings untouched.
    field = '"descr": ' + json.dumps(local[name], ensure_ascii=False)
    original = '"descr": ' + json.dumps(text, ensure_ascii=False)
    if ours.count(field) == 1 and any(line.strip().rstrip(",") == field for line in ours.splitlines()):
      ours = ours.replace(field, original)
  return ours


def resolve_known_conflicts(path):
  entries = git("ls-files", "-u", "--", str(path)).splitlines()
  # Skip renames, deletions, symlinks and mode changes.
  stages = [(parts[0], parts[2]) for parts in (line.split() for line in entries)]
  if stages != [("100644", str(i)) for i in (1, 2, 3)]:
    return
  base, ours, incoming = (git("show", f":{i}:{path}") for i in (1, 2, 3))
  if path == CATALOG:
    aligned = align_descriptions(base, ours, incoming)
    if aligned == ours:
      return
    ours = aligned
  elif path in GUIDES:
    aligned = align_guide_counts(path, base, ours, incoming)
    if aligned is None:
      return
    base, ours, incoming = aligned
  else:
    adapted = adapt_counts(path.name, base, ours, incoming)
    if adapted == (base, incoming):
      return
    base, incoming = adapted
  with tempfile.TemporaryDirectory() as temp:
    files = [Path(temp) / name for name in ("porter", "base", "carrot")]
    for file, content in zip(files, (ours, base, incoming), strict=True):
      file.write_text(content, encoding="utf-8")
    merged = subprocess.run(["git", "merge-file", "-p", *files], stdout=subprocess.PIPE)
  if merged.returncode == 0:
    if path == CATALOG:
      json.loads(merged.stdout)
    path.write_bytes(merged.stdout)
    subprocess.run(["git", "add", "--", str(path)], check=True)
    print(f"Reconciled known catalogue differences in {path}")


def prepare():
  if git("rev-parse", "--show-prefix").strip() or git("status", "--porcelain"):
    raise SystemExit("Run from a clean repository root. Save local changes first.")
  if Path(git("rev-parse", "--git-path", "MERGE_HEAD").strip()).exists():
    raise SystemExit("Finish the existing merge first.")
  head = git("rev-parse", "HEAD").strip()
  if git("ls-remote", "--exit-code", PORTER, "refs/heads/c3-pht-porter").split()[0] != head:
    raise SystemExit("Start from the current parkhantae/openpilot c3-pht-porter commit.")
  subprocess.run(["git", "fetch", "--no-tags", CARROT, "refs/heads/carrot-wip"], check=True)
  upstream = git("rev-parse", "FETCH_HEAD").strip()
  try:
    base = git("merge-base", head, upstream).strip()
  except subprocess.CalledProcessError:
    raise SystemExit("No shared history found. Check the repository and fetch missing history in shallow clones.") from None
  if base == upstream:
    print("Already up to date.")
    return
  branch = f"sync/porter-{head[:8]}-{upstream[:8]}"
  subprocess.run(["git", "switch", "-c", branch], check=True)
  merge = subprocess.run(["git", "-c", "rerere.enabled=false", "merge", "--no-commit", "--no-ff", upstream],
                         stdout=subprocess.PIPE, text=True)
  if merge.returncode:
    if merge.returncode != 1 or not git("ls-files", "-u"):
      print(merge.stdout)
      raise SystemExit(merge.returncode)
    resolve_known_conflicts(CATALOG)
    for path in GUIDES:
      resolve_known_conflicts(path)
    for filename in ASSERTIONS:
      resolve_known_conflicts(WIKI_TESTS / filename)
  conflicts = git("diff", "--name-only", "--diff-filter=U")
  if conflicts:
    raise SystemExit(f"Manual review required on {branch}\n{conflicts}")
  # Upstream Rust dependencies include whitespace in their vendored sources.
  subprocess.run(["git", "diff", "--cached", "--check", "--", ".", ":(exclude)openpilot/selfdrive/ui/onroad_native/vendor/**"], check=True)
  print(f"Review and test the staged merge on {branch}. Nothing was pushed.")


if __name__ == "__main__":
  prepare()
