"""对 UAT 缺陷登记模板与流转规则的验收测试。

覆盖三条验收标准：十五个字段、六个状态的进入条件与可操作角色、五条虚构示例，
并对每一类断言都补一条反向用例，证明规则被破坏时校验脚本会失败。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

import check_defects as cd

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "tools" / "check_defects.py"

EXPECTED_FIELDS = (
    "编号",
    "端口",
    "模块",
    "标题",
    "复现步骤",
    "预期结果",
    "实际结果",
    "截图或录屏",
    "严重程度",
    "优先级",
    "提交人",
    "负责人",
    "状态",
    "复验记录",
    "发现版本/环境",
)
EXPECTED_STATES = ("新建", "已确认", "修复中", "待复验", "已关闭", "不修复")


def run_cli(root: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(SPEC), *flags, "--root", str(root)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )


def sandbox(tmp_path: Path) -> Path:
    shutil.copytree(ROOT / "docs" / "uat", tmp_path / "docs" / "uat")
    shutil.copytree(ROOT / "tools" / "fixtures", tmp_path / "tools" / "fixtures")
    return tmp_path


def patch_text(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"待替换片段不存在: {old}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def load_examples(root: Path) -> dict:
    return json.loads((root / "tools" / "fixtures" / "defects-5.json").read_text(encoding="utf-8"))


def save_examples(root: Path, payload: dict) -> None:
    (root / "tools" / "fixtures" / "defects-5.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def report() -> cd.Report:
    rep = cd.Report()
    cd.check_columns(ROOT, rep)
    cd.check_workflow(ROOT, rep)
    cd.check_examples(ROOT, rep)
    return rep


# ---------- 验收标准 1：模板包含 15 个字段 ----------

def test_register_sheet_has_exactly_fifteen_columns():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    header = [cell.value for cell in next(wb["缺陷登记"].iter_rows(min_row=1, max_row=1))]
    wb.close()
    assert len([value for value in header if value is not None]) == 15


def test_register_columns_equal_expected_verbatim():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    header = tuple(cell.value for cell in next(wb["缺陷登记"].iter_rows(min_row=1, max_row=1)))
    wb.close()
    assert header == EXPECTED_FIELDS


def test_workbook_has_three_expected_sheets():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    assert wb.sheetnames == ["缺陷登记", "状态流转", "严重程度定义"]
    wb.close()


def test_register_sheet_has_five_example_rows():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    rows = [row for row in wb["缺陷登记"].iter_rows(min_row=2, values_only=True)
            if row and any(value not in (None, "") for value in row)]
    wb.close()
    assert len(rows) == 5


def test_state_sheet_rows_equal_six_states():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    states = [row[0] for row in wb["状态流转"].iter_rows(min_row=2, values_only=True) if row and row[0]]
    wb.close()
    assert tuple(states) == EXPECTED_STATES


def test_severity_sheet_rows_equal_four_levels():
    wb = load_workbook(ROOT / "docs" / "uat" / "defect-template.xlsx", read_only=True)
    levels = [row[0] for row in wb["严重程度定义"].iter_rows(min_row=2, values_only=True) if row and row[0]]
    wb.close()
    assert tuple(levels) == ("致命", "严重", "一般", "轻微")


def test_field_dictionary_lists_fifteen_fields():
    rows = cd.table_rows((ROOT / "docs" / "uat" / "field-dictionary.md").read_text(encoding="utf-8").splitlines())
    assert len(rows) - 1 == 15
    assert tuple(row[1] for row in rows[1:]) == EXPECTED_FIELDS


def test_sixteenth_column_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    path = root / "docs" / "uat" / "defect-template.xlsx"
    wb = load_workbook(path)
    wb["缺陷登记"].cell(row=1, column=16, value="备注")
    wb.save(path)
    wb.close()
    result = run_cli(root, "--columns")
    assert result.returncode == 1
    assert "表头列数等于 15" in result.stdout


def test_renamed_column_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    path = root / "docs" / "uat" / "defect-template.xlsx"
    wb = load_workbook(path)
    wb["缺陷登记"].cell(row=1, column=15, value="备注")
    wb.save(path)
    wb.close()
    result = run_cli(root, "--columns")
    assert result.returncode == 1
    assert "表头十五列与字段字典逐字一致" in result.stdout


def test_seventh_state_row_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    path = root / "docs" / "uat" / "defect-template.xlsx"
    wb = load_workbook(path)
    wb["状态流转"].cell(row=8, column=1, value="处理中")
    wb.save(path)
    wb.close()
    result = run_cli(root, "--columns")
    assert result.returncode == 1
    assert "状态流转页六行与六状态逐字一致" in result.stdout


# ---------- 验收标准 2：六个状态的进入条件与可操作角色 ----------

def test_workflow_has_six_state_sections():
    sections = cd.read_sections((ROOT / "docs" / "uat" / "defect-workflow.md").read_text(encoding="utf-8"))
    names = []
    for name, _ in sections:
        match = cd.STATE_HEAD_RE.match(name)
        if match:
            names.append(match.group(2))
    assert tuple(names) == EXPECTED_STATES


def test_each_state_has_entry_roles_and_exit():
    text = (ROOT / "docs" / "uat" / "defect-workflow.md").read_text(encoding="utf-8")
    for name, body in cd.read_sections(text):
        if not cd.STATE_HEAD_RE.match(name):
            continue
        subs = dict(cd.read_subsections(body))
        assert cd.bullets(subs["进入条件"]), name
        assert cd.bullets(subs["可操作角色"]), name
        assert cd.bullets(subs["出口"]), name


def test_state_roles_stay_in_five_post_whitelist():
    text = (ROOT / "docs" / "uat" / "defect-workflow.md").read_text(encoding="utf-8")
    allowed = {"测试执行人", "缺陷管理员", "模块开发", "测试负责人", "产品负责人"}
    for name, body in cd.read_sections(text):
        if not cd.STATE_HEAD_RE.match(name):
            continue
        for line in cd.bullets(dict(cd.read_subsections(body))["可操作角色"]):
            assert line.split("：")[0].strip() in allowed


def test_legal_edges_at_least_six_and_illegal_at_least_four():
    text = (ROOT / "docs" / "uat" / "defect-workflow.md").read_text(encoding="utf-8")
    sections = cd.read_sections(text)
    legal = cd.table_rows(cd.section_named(sections, "合法流转"))[1:]
    illegal = cd.table_rows(cd.section_named(sections, "非法流转"))[1:]
    assert len(legal) >= 6
    assert len(illegal) >= 4
    legal_pairs = {(row[0], row[1]) for row in legal}
    illegal_pairs = {(row[0], row[1]) for row in illegal}
    assert not legal_pairs & illegal_pairs


def test_anyone_role_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    patch_text(
        root / "docs" / "uat" / "defect-workflow.md",
        "- 缺陷管理员：按复现步骤在本环境复现并判定",
        "- 任何人：按复现步骤在本环境复现并判定",
    )
    result = run_cli(root, "--workflow")
    assert result.returncode == 1
    assert "任何人" in result.stdout or "白名单" in result.stdout


def test_deleted_state_section_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    path = root / "docs" / "uat" / "defect-workflow.md"
    text = path.read_text(encoding="utf-8")
    start = text.index("## 状态 6 不修复")
    end = text.index("## 合法流转")
    path.write_text(text[:start] + text[end:], encoding="utf-8")
    result = run_cli(root, "--workflow")
    assert result.returncode == 1
    assert "状态小节数等于 6" in result.stdout


def test_conflicting_edge_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    patch_text(
        root / "docs" / "uat" / "defect-workflow.md",
        "| 已关闭 | 已确认 | 缺陷管理员 | 线上回归再次出现，重开并登记新的发现版本 |",
        "| 已关闭 | 已确认 | 缺陷管理员 | 线上回归再次出现，重开并登记新的发现版本 |\n"
        "| 新建 | 已关闭 | 缺陷管理员 | 与非法流转表的同一对状态冲突 |",
    )
    result = run_cli(root, "--workflow")
    assert result.returncode == 1
    assert "既合法又非法" in result.stdout


# ---------- 验收标准 3：五条虚构示例 ----------

def test_examples_are_exactly_five():
    payload = load_examples(ROOT)
    assert len(payload["缺陷"]) == 5


def test_examples_ids_are_contiguous():
    payload = load_examples(ROOT)
    assert [record["编号"] for record in payload["缺陷"]] == ["DEF-0001", "DEF-0002", "DEF-0003", "DEF-0004", "DEF-0005"]


def test_examples_cover_four_severity_levels():
    payload = load_examples(ROOT)
    assert {record["严重程度"] for record in payload["缺陷"]} == {"致命", "严重", "一般", "轻微"}


def test_examples_cover_at_least_four_states():
    payload = load_examples(ROOT)
    assert len({record["状态"] for record in payload["缺陷"]}) >= 4


def test_examples_all_fields_non_empty():
    payload = load_examples(ROOT)
    for record in payload["缺陷"]:
        assert set(record) == set(EXPECTED_FIELDS)
        assert all(str(record[name]).strip() for name in EXPECTED_FIELDS)


def test_examples_steps_at_least_three():
    payload = load_examples(ROOT)
    for record in payload["缺陷"]:
        steps = [line for line in record["复现步骤"].split("\n") if line.strip()]
        assert len(steps) >= 3
        assert all(cd.STEP_RE.match(step) for step in steps)


def test_examples_expected_differs_from_actual():
    payload = load_examples(ROOT)
    assert all(record["预期结果"] != record["实际结果"] for record in payload["缺陷"])


def test_examples_retest_record_matches_state():
    payload = load_examples(ROOT)
    for record in payload["缺陷"]:
        assert record["复验记录"].startswith(cd.RETEST_RULE[record["状态"]])


def test_example_screenshot_paths_are_schematic():
    payload = load_examples(ROOT)
    assert all(cd.SHOT_RE.match(record["截图或录屏"]) for record in payload["缺陷"])


def test_examples_carry_no_personal_contact():
    payload = load_examples(ROOT)
    blob = json.dumps(payload, ensure_ascii=False)
    assert not cd.PHONE_RE.search(blob)
    assert not cd.MAIL_RE.search(blob)


def test_removing_one_example_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    payload = load_examples(root)
    payload["缺陷"] = payload["缺陷"][:4]
    save_examples(root, payload)
    result = run_cli(root, "--examples")
    assert result.returncode == 1
    assert "虚构示例恰为 5 条" in result.stdout


def test_seventh_state_in_example_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    payload = load_examples(root)
    payload["缺陷"][0]["状态"] = "处理中"
    save_examples(root, payload)
    result = run_cli(root, "--examples")
    assert result.returncode == 1
    assert "状态取值属于六状态" in result.stdout


def test_two_step_reproduction_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    payload = load_examples(root)
    payload["缺陷"][1]["复现步骤"] = "1. 打开会员端\n2. 提交申请"
    save_examples(root, payload)
    result = run_cli(root, "--examples")
    assert result.returncode == 1
    assert "复现步骤不少于 3 步" in result.stdout


def test_identical_expected_and_actual_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    payload = load_examples(root)
    payload["缺陷"][2]["实际结果"] = payload["缺陷"][2]["预期结果"]
    save_examples(root, payload)
    result = run_cli(root, "--examples")
    assert result.returncode == 1
    assert "预期结果与实际结果不同" in result.stdout


def test_real_phone_number_is_rejected(tmp_path):
    root = sandbox(tmp_path)
    payload = load_examples(root)
    payload["缺陷"][3]["提交人"] = "13800000000"
    save_examples(root, payload)
    result = run_cli(root, "--examples")
    assert result.returncode == 1
    assert "手机号" in result.stdout


# ---------- 整体 ----------

def test_full_check_passes_on_committed_tree():
    rep = report()
    assert rep.fails == []
    assert any(line.startswith("[PASS] 表头列数等于 15") for line in rep.lines)
    assert any(line.startswith("[PASS] 六个状态各写了可操作角色") for line in rep.lines)
    assert any(line.startswith("[PASS] 虚构示例恰为 5 条") for line in rep.lines)


def test_cli_all_exits_zero():
    result = run_cli(ROOT, "--all")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "结果: PASS" in result.stdout
    assert "不通过项: 0" in result.stdout

# ---------- 可重复生成 ----------

def build_into(target: Path, epoch: str | None = None) -> Path:
    """在临时目录里跑一遍生成脚本，返回产出的 xlsx 路径。"""
    shutil.copytree(ROOT / "tools" / "fixtures", target / "tools" / "fixtures")
    env = dict(os.environ)
    env.pop("SOURCE_DATE_EPOCH", None)
    if epoch is not None:
        env["SOURCE_DATE_EPOCH"] = epoch
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_template.py"), "--root", str(target)],
        check=True, capture_output=True, env=env,
    )
    return target / "docs" / "uat" / "defect-template.xlsx"


def test_generation_is_byte_identical_across_runs():
    with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
        left = build_into(Path(first)).read_bytes()
        right = build_into(Path(second)).read_bytes()
    assert left == right


def test_source_date_epoch_overrides_the_stamp():
    with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as pinned:
        default_bytes = build_into(Path(plain)).read_bytes()
        pinned_bytes = build_into(Path(pinned), epoch="1799000000").read_bytes()
    assert default_bytes != pinned_bytes
