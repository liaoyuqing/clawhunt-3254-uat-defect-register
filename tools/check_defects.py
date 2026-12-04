#!/usr/bin/env python3
"""校验 UAT 缺陷登记模板与流转规则三个交付物的一致性。

用法：
  python tools/check_defects.py --columns    校验登记表十五列与逐列取值
  python tools/check_defects.py --workflow   校验六个状态的进入条件与可操作角色
  python tools/check_defects.py --examples   校验五条虚构示例
  python tools/check_defects.py --all        三项全跑（默认）
  python tools/check_defects.py --all --root DIR   校验另一个检出目录

退出码：0 全部通过，1 存在不通过项，2 用法错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from uat_spec import (FIELDS, MODULES, PORTS, PRIORITIES, RETEST_RULE, ROLES,
                      SEVERITIES, STATES)

ID_RE = re.compile(r"^DEF-\d{4}$")
VERSION_RE = re.compile(r"^v\d+\.\d+\.\d+ \S+环境$")
STEP_RE = re.compile(r"^\d+\.\s*\S")
SHOT_RE = re.compile(r"^evidence/[A-Za-z0-9._-]+\.(png|jpg|mp4)$")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
FORBIDDEN_ROLE_WORDS = ("任何人", "全员", "所有成员")
STATE_HEAD_RE = re.compile(r"^状态\s*(\d+)\s*(\S+)$")


class Report:
    def __init__(self) -> None:
        self.fails: list[str] = []
        self.lines: list[str] = []

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        tail = f" -> {detail}" if detail else ""
        if ok:
            self.lines.append(f"[PASS] {label}{tail}")
        else:
            self.lines.append(f"[FAIL] {label}{tail}")
            self.fails.append(f"{label}{tail}")
        return ok

    def note(self, text: str) -> None:
        self.lines.append(text)


def read_sections(text: str) -> list[tuple[str, list[str]]]:
    sections: list[tuple[str, list[str]]] = []
    name = "__preamble__"
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            sections.append((name, buf))
            name = line[3:].strip()
            buf = []
        else:
            buf.append(line)
    sections.append((name, buf))
    return sections


def read_subsections(lines: list[str]) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    name: str | None = None
    buf: list[str] = []
    for line in lines:
        if line.startswith("### "):
            if name is not None:
                out.append((name, buf))
            name = line[4:].strip()
            buf = []
        elif name is not None:
            buf.append(line)
    if name is not None:
        out.append((name, buf))
    return out


def table_rows(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        text = line.strip()
        if not text.startswith("|"):
            continue
        cells = [cell.strip() for cell in text.strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def bullets(lines: list[str]) -> list[str]:
    return [line[2:].strip() for line in lines if line.startswith("- ")]


def section_named(sections: list[tuple[str, list[str]]], prefix: str) -> list[str] | None:
    for name, body in sections:
        if name.startswith(prefix):
            return body
    return None


def validate_records(records: list[dict[str, str]], rep: Report, scope: str) -> None:
    total = len(records)
    empty = []
    for record in records:
        for name in FIELDS:
            if not str(record.get(name, "")).strip():
                empty.append(f"{record.get('编号', '?')}.{name}")
    rep.check(not empty, f"{scope} 十五字段无空值", f"{total * len(FIELDS) - len(empty)}/{total * len(FIELDS)} 非空")

    ids = [str(record["编号"]) for record in records]
    rep.check(all(ID_RE.match(value) for value in ids), f"{scope} 编号形如 DEF-四位数字", " ".join(ids))
    rep.check(len(set(ids)) == total, f"{scope} 编号唯一", f"{len(set(ids))}/{total}")
    expected_ids = [f"DEF-{i:04d}" for i in range(1, total + 1)]
    rep.check(sorted(ids) == expected_ids, f"{scope} 编号从 DEF-0001 连续", f"{ids[0]}..{ids[-1]}")

    def all_in(field: str, allowed: list[str]) -> bool:
        return all(str(record[field]) in allowed for record in records)

    def distinct(field: str) -> set[str]:
        return {str(record[field]) for record in records}

    rep.check(all_in("端口", PORTS), f"{scope} 端口取值属于 {len(PORTS)} 个合法值", "、".join(PORTS))
    rep.check(all_in("模块", MODULES), f"{scope} 模块取值属于 {len(MODULES)} 个合法值",
              f"{len(distinct('模块'))} 个模块被使用")
    rep.check(all_in("严重程度", SEVERITIES), f"{scope} 严重程度取值属于四档",
              f"覆盖 {len(distinct('严重程度'))}/4 档")
    rep.check(all_in("优先级", PRIORITIES), f"{scope} 优先级取值属于四档",
              f"覆盖 {len(distinct('优先级'))} 档")
    rep.check(all_in("状态", STATES), f"{scope} 状态取值属于六状态",
              f"覆盖 {len(distinct('状态'))}/6 个状态")

    bad_retest = [
        f"{record['编号']}:{record['状态']}={record['复验记录']}"
        for record in records
        if not str(record["复验记录"]).startswith(RETEST_RULE.get(str(record["状态"]), ""))
    ]
    rep.check(not bad_retest, f"{scope} 复验记录与状态匹配", f"{total}/{total} 匹配")

    rep.check(all(VERSION_RE.match(str(record["发现版本/环境"])) for record in records),
              f"{scope} 发现版本/环境形如 vX.Y.Z 环境名",
              "、".join(sorted(distinct("发现版本/环境"))))

    step_counts = []
    for record in records:
        steps = [line for line in str(record["复现步骤"]).split("\n") if line.strip()]
        step_counts.append(len(steps))
    rep.check(min(step_counts) >= 3, f"{scope} 复现步骤不少于 3 步", f"最少 {min(step_counts)} 步，最多 {max(step_counts)} 步")
    bad_steps = [
        f"{record['编号']}:{line}"
        for record in records
        for line in str(record["复现步骤"]).split("\n")
        if line.strip() and not STEP_RE.match(line.strip())
    ]
    rep.check(not bad_steps, f"{scope} 复现步骤逐行编号", f"{sum(step_counts)} 行全部以序号开头")

    diff = sum(1 for record in records if str(record["预期结果"]) != str(record["实际结果"]))
    rep.check(diff == total, f"{scope} 预期结果与实际结果不同", f"{diff}/{total}")

    rep.check(all(SHOT_RE.match(str(record["截图或录屏"])) for record in records),
              f"{scope} 截图或录屏为 evidence/ 下的示意路径", f"{total}/{total}")

    blob = "\n".join(" ".join(str(v) for v in record.values()) for record in records)
    rep.check(not PHONE_RE.search(blob), f"{scope} 无手机号形态的字符串", "0 命中")
    rep.check(not MAIL_RE.search(blob), f"{scope} 无邮箱形态的字符串", "0 命中")


def check_columns(root: Path, rep: Report) -> None:
    from openpyxl import load_workbook

    xlsx = root / "docs" / "uat" / "defect-template.xlsx"
    mirror = root / "docs" / "uat" / "defect-template.md"
    dictionary = root / "docs" / "uat" / "field-dictionary.md"

    rep.check(xlsx.is_file(), "登记表文件存在", xlsx.relative_to(root).as_posix())
    rep.check(mirror.is_file(), "登记表 Markdown 镜像存在", mirror.relative_to(root).as_posix())
    rep.check(dictionary.is_file(), "字段字典文件存在", dictionary.relative_to(root).as_posix())
    if not xlsx.is_file():
        return

    wb = load_workbook(xlsx, read_only=True, data_only=True)
    rep.check(wb.sheetnames == ["缺陷登记", "状态流转", "严重程度定义"], "工作表为三页且顺序正确",
              "、".join(wb.sheetnames))
    ws = wb["缺陷登记"]
    header = [str(cell.value).strip() for cell in next(ws.iter_rows(min_row=1, max_row=1))
              if cell.value is not None]
    rep.check(len(header) == len(FIELDS), "表头列数等于 15", f"{len(header)} 列")
    rep.check(header == FIELDS, "表头十五列与字段字典逐字一致", " | ".join(header))
    rep.note("列名: " + " | ".join(header))

    records: list[dict[str, str]] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if all(value in (None, "") for value in row):
            continue
        cells = [(str(value) if value is not None else "") for value in row]
        cells += [""] * (len(FIELDS) - len(cells))
        records.append(dict(zip(FIELDS, cells)))
    rep.check(len(records) == 5, "登记页示例行数等于 5", f"{len(records)} 行")
    validate_records(records, rep, "登记页")

    state_rows = [row for row in wb["状态流转"].iter_rows(min_row=2, values_only=True)
                  if row and row[0] not in (None, "")]
    rep.check([str(row[0]).strip() for row in state_rows] == STATES,
              "状态流转页六行与六状态逐字一致", f"{len(state_rows)} 行")
    severity_rows = [row for row in wb["严重程度定义"].iter_rows(min_row=2, values_only=True)
                     if row and row[0] not in (None, "")]
    rep.check([str(row[0]).strip() for row in severity_rows] == SEVERITIES,
              "严重程度定义页四行与四档逐字一致", f"{len(severity_rows)} 行")
    wb.close()

    mirror_rows = table_rows(mirror.read_text(encoding="utf-8").splitlines())
    rep.check(bool(mirror_rows) and len(mirror_rows[0]) == len(FIELDS),
              "Markdown 镜像表头同样为 15 列", f"{len(mirror_rows[0]) if mirror_rows else 0} 列")
    rep.check(len(mirror_rows) - 1 == 5, "Markdown 镜像含 5 行示例", f"{len(mirror_rows) - 1} 行")

    dict_rows = table_rows(dictionary.read_text(encoding="utf-8").splitlines())
    dict_body = dict_rows[1:] if dict_rows else []
    rep.check(len(dict_body) == len(FIELDS), "字段字典数据行等于 15", f"{len(dict_body)} 行")
    rep.check([row[1] for row in dict_body if len(row) > 1] == FIELDS,
              "字段字典逐行字段名与表头一致", f"{len(dict_body)} 行")


def check_workflow(root: Path, rep: Report) -> None:
    path = root / "docs" / "uat" / "defect-workflow.md"
    rep.check(path.is_file(), "流转规则文件存在", path.relative_to(root).as_posix())
    if not path.is_file():
        return

    sections = read_sections(path.read_text(encoding="utf-8"))
    state_sections = []
    for name, body in sections:
        match = STATE_HEAD_RE.match(name)
        if match:
            state_sections.append((int(match.group(1)), match.group(2), body))
    state_sections.sort(key=lambda item: item[0])
    names = [item[1] for item in state_sections]
    rep.check(len(state_sections) == 6, "状态小节数等于 6", f"{len(state_sections)} 节")
    rep.check(names == STATES, "六个状态名与交付要求逐字一致", "、".join(names))

    entry_ok = role_ok = exit_ok = 0
    role_entries: list[str] = []
    whitelist_ok = True
    forbidden: list[str] = []
    for _, name, body in state_sections:
        subs = dict(read_subsections(body))
        entry = bullets(subs.get("进入条件", []))
        role_lines = bullets(subs.get("可操作角色", []))
        exits = bullets(subs.get("出口", []))
        entry_ok += 1 if entry else 0
        exit_ok += 1 if exits else 0
        if role_lines:
            role_ok += 1
        for line in role_lines:
            role = line.split("：")[0].strip()
            role_entries.append(f"{name}/{role}")
            if role not in ROLES:
                whitelist_ok = False
            for word in FORBIDDEN_ROLE_WORDS:
                if word in line:
                    forbidden.append(f"{name}:{word}")

    rep.check(entry_ok == 6, "六个状态各写了进入条件", f"{entry_ok}/6 节")
    rep.check(role_ok == 6, "六个状态各写了可操作角色", f"{role_ok}/6 节")
    rep.check(exit_ok == 6, "六个状态各写了出口", f"{exit_ok}/6 节")
    rep.check(len(role_entries) == 13, "角色条目总数", f"{len(role_entries)} 条")
    rep.check(whitelist_ok, "角色名全部落在五个岗位白名单内", "、".join(ROLES))
    rep.check(not forbidden, "没有把状态权限写成任何人可改", "0 命中")

    legal_body = section_named(sections, "合法流转")
    illegal_body = section_named(sections, "非法流转")
    rep.check(legal_body is not None, "存在合法流转表", "合法流转")
    rep.check(illegal_body is not None, "存在非法流转表", "非法流转")
    if legal_body is None or illegal_body is None:
        return

    legal_rows = table_rows(legal_body)[1:]
    illegal_rows = table_rows(illegal_body)[1:]
    rep.check(len(legal_rows) >= 6, "合法流转边不少于 6 条", f"{len(legal_rows)} 条")
    rep.check(len(illegal_rows) >= 4, "非法流转边不少于 4 条", f"{len(illegal_rows)} 条")

    legal_pairs = set()
    legal_bad = []
    for row in legal_rows:
        if len(row) < 4:
            legal_bad.append("列数不足:" + "|".join(row))
            continue
        source, target, roles_cell, condition = row[0], row[1], row[2], row[3]
        legal_pairs.add((source, target))
        if source not in STATES or target not in STATES:
            legal_bad.append(f"{source}->{target}")
        if source == target:
            legal_bad.append(f"自环 {source}")
        for role in [item.strip() for item in roles_cell.split("、") if item.strip()]:
            if role not in ROLES:
                legal_bad.append(f"角色越界 {role}")
        if not condition:
            legal_bad.append(f"缺触发条件 {source}->{target}")
    rep.check(not legal_bad, "合法流转的起止状态与角色均合法", "、".join(legal_bad) if legal_bad else f"{len(legal_pairs)} 条边")

    illegal_pairs = set()
    illegal_bad = []
    for row in illegal_rows:
        if len(row) < 3:
            illegal_bad.append("列数不足:" + "|".join(row))
            continue
        source, target, reason = row[0], row[1], row[2]
        illegal_pairs.add((source, target))
        if source not in STATES or target not in STATES:
            illegal_bad.append(f"{source}->{target}")
        if not reason:
            illegal_bad.append(f"缺拒绝理由 {source}->{target}")
    rep.check(not illegal_bad, "非法流转表只引用六状态且都写了拒绝理由",
              "、".join(illegal_bad) if illegal_bad else f"{len(illegal_pairs)} 条边")

    overlap = legal_pairs & illegal_pairs
    rep.check(not overlap, "同一对状态没有既合法又非法", "、".join(f"{a}->{b}" for a, b in sorted(overlap)) or "0 冲突")

    inbound = {target for _, target in legal_pairs}
    missing = [state for state in STATES[1:] if state not in inbound]
    rep.check(not missing, "除初始状态外每个状态都有合法入边", "、".join(missing) or "5/5 有入边")
    rep.note("合法流转边: " + "、".join(f"{a}->{b}" for a, b in sorted(legal_pairs)))
    rep.note("状态小节: " + "、".join(names))


def check_examples(root: Path, rep: Report) -> None:
    path = root / "tools" / "fixtures" / "defects-5.json"
    md = root / "docs" / "uat" / "examples.md"
    rep.check(path.is_file(), "示例数据文件存在", path.relative_to(root).as_posix())
    rep.check(md.is_file(), "示例说明文件存在", md.relative_to(root).as_posix())
    if not path.is_file():
        return

    payload = json.loads(path.read_text(encoding="utf-8"))
    records = payload.get("缺陷", [])
    rep.check(len(records) == 5, "虚构示例恰为 5 条", f"{len(records)} 条")
    rep.check(all(set(record) == set(FIELDS) for record in records), "每条示例的键与十五字段完全一致",
              f"{len(records)}/{len(records)} 条")

    validate_records(records, rep, "示例")
    severities = [record["严重程度"] for record in records]
    rep.check(set(severities) == set(SEVERITIES), "四条严重程度全部被覆盖",
              "，".join(f"{level}={severities.count(level)}" for level in SEVERITIES))
    statuses = {record["状态"] for record in records}
    rep.check(len(statuses) >= 4, "示例覆盖至少四个状态", "、".join(sorted(statuses)))

    text = md.read_text(encoding="utf-8")
    missing = [record["编号"] for record in records if record["编号"] not in text]
    rep.check(not missing, "五条示例都在说明文件里出现", "、".join(missing) or "5/5 命中")


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 UAT 缺陷登记模板与流转规则")
    parser.add_argument("--columns", action="store_true", help="只校验登记表十五列")
    parser.add_argument("--workflow", action="store_true", help="只校验六个状态与流转边")
    parser.add_argument("--examples", action="store_true", help="只校验五条虚构示例")
    parser.add_argument("--all", action="store_true", help="三项全跑")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()

    if not (args.columns or args.workflow or args.examples or args.all):
        parser.error("至少选择一个校验项：--columns、--workflow、--examples 或 --all")
    root = Path(args.root).resolve()
    rep = Report()
    if args.all:
        args.columns = args.workflow = args.examples = True

    if args.columns:
        rep.note("== 登记表十五列 ==")
        check_columns(root, rep)
    if args.workflow:
        rep.note("== 六状态流转规则 ==")
        check_workflow(root, rep)
    if args.examples:
        rep.note("== 五条虚构示例 ==")
        check_examples(root, rep)

    print("\n".join(rep.lines))
    print(f"不通过项: {len(rep.fails)}")
    if rep.fails:
        print("结果: FAIL")
        return 1
    print("结果: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
