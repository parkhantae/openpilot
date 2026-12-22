"""Run the Porter sync against local Git refs with no network or vehicle access."""
import json
import subprocess

import pytest

from tools.porter_sync import merge  # noqa: TID251 - repository maintenance script outside the device package


def commit(message):
  subprocess.run(["git", "add", "."], check=True)
  subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", message], check=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
  monkeypatch.chdir(tmp_path)
  monkeypatch.setattr(merge, "CARROT", str(tmp_path))
  monkeypatch.setattr(merge, "PORTER", str(tmp_path))
  merge.git("init", "-q", "-b", "carrot-wip")
  merge.WIKI_TESTS.mkdir(parents=True)
  path = merge.WIKI_TESTS / "test_ci_check.py"
  path.write_text('  self.assertEqual(stored["result"]["settings"], 233)\n\n\n# end\n')
  control = tmp_path / "controlsd.py"
  control.write_text("original\n")
  commit("base")
  merge.git("switch", "-qc", "c3-pht-porter")
  path.write_text(path.read_text().replace("233", "len(params)"))
  control.write_text("porter\n")
  commit("porter")
  merge.git("switch", "-q", "carrot-wip")
  return path, control


def test_count_change_keeps_new_tests_and_does_not_push(repo):
  path, _ = repo
  path.write_text(path.read_text().replace("233", "234") + "  self.assertTrue(new_check)\n")
  commit("upstream")
  merge.git("switch", "-q", "c3-pht-porter")
  merge.prepare()
  assert not merge.git("ls-files", "-u")
  assert "len(params)" in path.read_text() and "new_check" in path.read_text()
  assert merge.git("rev-parse", "MERGE_HEAD") == merge.git("rev-parse", "carrot-wip")
  assert merge.git("rev-parse", "HEAD") == merge.git("rev-parse", "c3-pht-porter")


def test_competing_logic_is_left_for_review(repo):
  path, control = repo
  path.write_text(path.read_text().replace("233", "other_check()"))
  control.write_text("upstream\n")
  commit("logic")
  merge.git("switch", "-q", "c3-pht-porter")
  with pytest.raises(SystemExit, match="Manual review"):
    merge.prepare()
  assert set(merge.git("diff", "--name-only", "--diff-filter=U").splitlines()) == {str(path), control.name}


def test_local_edits_block_sync(repo):
  path, _ = repo
  path.write_text("unsaved edits\n")
  with pytest.raises(SystemExit, match="clean repository"):
    merge.prepare()
  assert path.read_text() == "unsaved edits\n"


def test_generator_counts_preserve_other_numbers():
  lines = merge.ASSERTIONS["test_generate.py"]
  base = "".join("    " + template.format(233) + "\n" for template, _ in lines)
  ours = "".join("    " + template.format(expr) + "\n" for template, expr in lines)
  extra = "    self.assertEqual(other, 234)\n"
  assert merge.adapt_counts("test_generate.py", base, ours, base.replace("233", "234") + extra) == base + extra


@pytest.mark.parametrize("change", ["style", "compact", "threshold", "porter", "default"])
def test_korean_description_merge(repo, change):
  path = merge.CATALOG
  path.parent.mkdir(parents=True, exist_ok=True)
  def write(description, default):
    data = {"params": [{"name": "CarrotCruiseMode", "descr": description, "default": default}]}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

  prefix = "30km/h 이상에서 기본 조향을 사용"
  write(prefix + "합니다.\n다음 줄", 0)
  commit("common catalogue")
  merge.git("switch", "-qc", "porter-fixture")
  write(prefix + "함.\n다음 줄" + (" 포터 전용" if change == "porter" else ""), int(change == "default"))
  commit("porter wording")
  merge.git("branch", "-f", "c3-pht-porter", "HEAD")
  merge.git("switch", "-q", "carrot-wip")
  upstream_text = prefix.replace("조향을", "조향") if change == "compact" else prefix
  write(("40" + prefix[2:] if change == "threshold" else upstream_text) + "\n다음 줄", 2 if change == "default" else 0)
  commit("upstream wording")
  upstream = path.read_bytes()
  merge.git("switch", "-q", "c3-pht-porter")
  if change in ("style", "compact"):
    merge.prepare()
    assert path.read_bytes() == upstream
    assert not merge.git("ls-files", "-u")
  else:
    with pytest.raises(SystemExit, match="Manual review"):
      merge.prepare()
    assert merge.git("diff", "--name-only", "--diff-filter=U").strip() == str(path)


def test_description_style_keeps_research_conditions_and_consent():
  def catalog(text):
    return json.dumps({"params": [{"name": "CarrotResearchMode", "descr": text}]}, ensure_ascii=False, indent=2)

  base = catalog("기본 꺼짐. 두 기기를 재시작하세요. 3.6~36km/h에서 비교합니다. 자동 전송은 없습니다.")
  local = catalog("기본 꺼짐. 두 기기 재시작 필요. 3.6~36km/h에서 비교함. 자동 전송은 없음.")
  incoming = local.replace("비교함.", "비교")
  assert merge.align_descriptions(base, local, incoming) == base
  for old, new in (("꺼짐", "켜짐"), ("없음", "있음"), ("36km/h", "60km/h"), ("재시작 필요", "재시작 불필요")):
    assert merge.align_descriptions(base, local, incoming.replace(old, new)) == local
  porter = local.replace("기본", "포터 기본")
  assert merge.align_descriptions(base, porter, incoming) == porter
