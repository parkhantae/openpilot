"""Prepare a local Porter merge for review. Never commit or push."""
from pathlib import Path
import re
import subprocess
import tempfile

PORTER = "https://github.com/parkhantae/openpilot.git"
CARROT = "https://github.com/ajouatom/openpilot.git"
WIKI_TESTS = Path("tools/docs/wiki_settings/tests")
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
    if indent + template.format(expression) in ours.splitlines():
      incoming = pattern.sub(indent + template.format(old[0][1]), incoming)
  return incoming


def resolve_counts(path):
  entries = git("ls-files", "-u", "--", str(path)).splitlines()
  # Skip renames, deletions, symlinks and mode changes.
  stages = [(parts[0], parts[2]) for parts in (line.split() for line in entries)]
  if stages != [("100644", str(i)) for i in (1, 2, 3)]:
    return
  base, ours, incoming = (git("show", f":{i}:{path}") for i in (1, 2, 3))
  adapted = adapt_counts(path.name, base, ours, incoming)
  if adapted == incoming:
    return
  with tempfile.TemporaryDirectory() as temp:
    files = [Path(temp) / name for name in ("porter", "base", "carrot")]
    for file, content in zip(files, (ours, base, adapted), strict=True):
      file.write_text(content, encoding="utf-8")
    merged = subprocess.run(["git", "merge-file", "-p", *files], stdout=subprocess.PIPE)
  if merged.returncode == 0:
    path.write_bytes(merged.stdout)
    subprocess.run(["git", "add", "--", str(path)], check=True)
    print(f"Kept catalogue-based checks in {path}")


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
    for filename in ASSERTIONS:
      resolve_counts(WIKI_TESTS / filename)
  conflicts = git("diff", "--name-only", "--diff-filter=U")
  if conflicts:
    raise SystemExit(f"Manual review required on {branch}\n{conflicts}")
  subprocess.run(["git", "diff", "--cached", "--check"], check=True)
  print(f"Review and test the staged merge on {branch}. Nothing was pushed.")


if __name__ == "__main__":
  prepare()
