#!/usr/bin/env python3
"""由 fixtures 生成登记表与两份 Markdown 镜像。

用法：
  python tools/build_template.py            在仓库根目录重新生成
  python tools/build_template.py --root DIR 生成到另一个检出目录

产物：
  docs/uat/defect-template.xlsx   三页：缺陷登记、状态流转、严重程度定义
  docs/uat/defect-template.md     登记表的 Markdown 镜像
  docs/uat/examples.md            五条虚构示例的 Markdown 镜像
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from uat_spec import (FIELDS, MODULES, PORTS, PRIORITIES, SEVERITIES,
                      SEVERITY_EXAMPLE, SEVERITY_RULE, STATES, STATE_MEANING)

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF")
THIN = Side(style="thin", color="A6A6A6")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
WIDTHS = {
    "编号": 12,
    "端口": 10,
    "模块": 12,
    "标题": 34,
    "复现步骤": 46,
    "预期结果": 32,
    "实际结果": 32,
    "截图或录屏": 26,
    "严重程度": 10,
    "优先级": 8,
    "提交人": 10,
    "负责人": 10,
    "状态": 10,
    "复验记录": 40,
    "发现版本/环境": 18,
}


def load_fixtures(root: Path) -> list[dict[str, str]]:
    data = json.loads((root / "tools" / "fixtures" / "defects-5.json").read_text(encoding="utf-8"))
    return data["缺陷"]


def style_header(ws, columns: list[str]) -> None:
    for idx, name in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=idx, value=name)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"


def build_register(wb: Workbook, records: list[dict[str, str]]) -> None:
    ws = wb.active
    ws.title = "缺陷登记"
    style_header(ws, FIELDS)
    for r, record in enumerate(records, start=2):
        for c, name in enumerate(FIELDS, start=1):
            cell = ws.cell(row=r, column=c, value=record[name])
            cell.alignment = WRAP
            cell.border = BORDER
        ws.row_dimensions[r].height = 96
    for idx, name in enumerate(FIELDS, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = WIDTHS[name]
    validations = [
        ("B", PORTS),
        ("C", MODULES),
        ("I", SEVERITIES),
        ("J", PRIORITIES),
        ("M", STATES),
    ]
    for column, values in validations:
        dv = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=False)
        dv.error = "取值必须在字典范围内"
        dv.errorTitle = "取值不合法"
        ws.add_data_validation(dv)
        dv.add(f"{column}2:{column}200")


def build_states(wb: Workbook) -> None:
    ws = wb.create_sheet("状态流转")
    columns = ["状态", "含义", "进入条件摘要", "可操作角色", "允许流出状态"]
    style_header(ws, columns)
    roles = {
        "新建": "测试执行人（登记）、缺陷管理员（判定）",
        "已确认": "缺陷管理员（定级指派）、模块开发（认领）、产品负责人（会签不修复）",
        "修复中": "模块开发（修复并提交复验）、缺陷管理员（建议放弃并会签）",
        "待复验": "测试执行人（复验并决定关闭或退回）、缺陷管理员（核对记录）",
        "已关闭": "缺陷管理员（重开）、测试负责人（抽检签署）",
        "不修复": "缺陷管理员（登记理由与重开）、产品负责人（会签）",
    }
    outflow = {
        "新建": "已确认、不修复",
        "已确认": "修复中、不修复",
        "修复中": "待复验、不修复",
        "待复验": "已关闭、修复中",
        "已关闭": "已确认",
        "不修复": "已确认",
    }
    entry = {
        "新建": "测试执行人登记，十五字段完整，复现步骤不少于 3 步",
        "已确认": "缺陷管理员复现成功并定档严重程度与优先级，负责人已指派",
        "修复中": "模块开发认领并记录修复分支或提交号",
        "待复验": "模块开发登记修复版本与自测结论，修复已部署到联调环境",
        "已关闭": "复验记录以通过开头，写明复验版本与复验人",
        "不修复": "产品负责人与缺陷管理员会签，写明不修复理由与替代方案",
    }
    for r, state in enumerate(STATES, start=2):
        values = [state, STATE_MEANING[state], entry[state], roles[state], outflow[state]]
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.alignment = WRAP
            cell.border = BORDER
    for idx, width in enumerate([10, 34, 52, 56, 22], start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.row_dimensions[1].height = 30


def build_severity(wb: Workbook) -> None:
    ws = wb.create_sheet("严重程度定义")
    columns = ["严重程度", "判定标准", "响应时限", "示意场景", "优先级建议"]
    style_header(ws, columns)
    priority_hint = {"致命": "P0", "严重": "P1", "一般": "P2", "轻微": "P3"}
    for r, level in enumerate(SEVERITIES, start=2):
        rule, hours = SEVERITY_RULE[level]
        values = [level, rule, hours, SEVERITY_EXAMPLE[level], priority_hint[level]]
        for c, value in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.alignment = WRAP
            cell.border = BORDER
    for idx, width in enumerate([12, 56, 14, 44, 14], start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.row_dimensions[1].height = 30


def md_cell(value: str) -> str:
    return value.replace("\\", "\\\\").replace("|", "\\|").replace("\n", "<br>")


def build_register_md(records: list[dict[str, str]]) -> str:
    lines = [
        "# UAT 缺陷登记表（Markdown 镜像）",
        "",
        "本文件由 tools/build_template.py 从 tools/fixtures/defects-5.json 生成，",
        "与 docs/uat/defect-template.xlsx 的缺陷登记页内容一致。修改示例请改 fixtures 后重新生成。",
        "",
        "字段字典见 docs/uat/field-dictionary.md，状态流转见 docs/uat/defect-workflow.md。",
        "",
        "| " + " | ".join(FIELDS) + " |",
        "| " + " | ".join(["---"] * len(FIELDS)) + " |",
    ]
    for record in records:
        lines.append("| " + " | ".join(md_cell(record[name]) for name in FIELDS) + " |")
    lines.append("")
    return "\n".join(lines)


def build_examples_md(records: list[dict[str, str]]) -> str:
    lines = [
        "# 五条虚构缺陷示例",
        "",
        "以下五条示例全部为虚构数据：企业名、人名、会员编号与截图文件名均为示意，",
        "不对应任何真实客户、真实企业或真实个人信息。截图与录屏为登记时填写的文件名，",
        "仓库不附带真实截图文件。",
        "",
        "覆盖情况：严重程度覆盖四档（致命、严重、一般、轻微），状态覆盖五个（新建、已确认、",
        "修复中、待复验、已关闭），五条编号连续为 DEF-0001 至 DEF-0005。",
        "",
    ]
    for record in records:
        lines.append(f"## {record['编号']} {record['标题']}")
        lines.append("")
        lines.append("| 字段 | 内容 |")
        lines.append("| --- | --- |")
        for name in FIELDS:
            lines.append(f"| {name} | {md_cell(record[name])} |")
        lines.append("")
    return "\n".join(lines)


def build_stamp() -> datetime:
    """构建时间戳：默认固定值，可用环境变量 SOURCE_DATE_EPOCH 覆盖。

    固定值让仓库里的产物可复现；需要按构建时刻打戳的场景（例如接 CI）
    通过环境变量注入秒级时间，遵守可复现构建的通用约定。
    """
    raw = os.environ.get("SOURCE_DATE_EPOCH")
    if raw:
        return datetime.fromtimestamp(int(raw), tz=timezone.utc).replace(tzinfo=None)
    return datetime(2026, 12, 1, 9, 0, 0)


def save_workbook(workbook: Workbook, target: Path) -> None:
    """保存工作簿，并把 core.xml 的修改时间与 zip 成员时间戳固定下来。

    openpyxl 的 Workbook.save 会无条件把 properties.modified 改成当前时刻，
    同一份 fixtures 连续生成两次得到的字节不同，评审复跑就无法比对产物。
    这里先写入内存，再把修改时间与每个成员的时间戳改回同一个构建时间戳，保证可重复生成。
    """
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    built = workbook.properties.created or build_stamp()
    stamp = built.strftime("%Y-%m-%dT%H:%M:%SZ")
    member_time = (built.year, built.month, built.day, built.hour, built.minute, built.second)
    with zipfile.ZipFile(buffer) as source:
        members = [(info.filename, source.read(info.filename)) for info in source.infolist()]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, payload in members:
            if name == "docProps/core.xml":
                text = payload.decode("utf-8")
                text = re.sub(r"(<dcterms:modified[^>]*>)[^<]*(</dcterms:modified>)",
                              lambda match: match.group(1) + stamp + match.group(2), text)
                payload = text.encode("utf-8")
            info = zipfile.ZipInfo(name, date_time=member_time)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o600 << 16
            archive.writestr(info, payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 UAT 缺陷登记表与 Markdown 镜像")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]))
    args = parser.parse_args()
    root = Path(args.root).resolve()

    records = load_fixtures(root)
    wb = Workbook()
    build_register(wb, records)
    build_states(wb)
    build_severity(wb)
    stamp = build_stamp()
    wb.properties.creator = "UAT Delivery Team"
    wb.properties.title = "UAT 缺陷登记模板"
    wb.properties.created = stamp
    wb.properties.modified = stamp

    out_dir = root / "docs" / "uat"
    out_dir.mkdir(parents=True, exist_ok=True)
    xlsx = out_dir / "defect-template.xlsx"
    save_workbook(wb, xlsx)
    (out_dir / "defect-template.md").write_text(build_register_md(records), encoding="utf-8")
    (out_dir / "examples.md").write_text(build_examples_md(records), encoding="utf-8")

    print(f"generated: {xlsx.relative_to(root).as_posix()}")
    print(f"generated: {(out_dir / 'defect-template.md').relative_to(root).as_posix()}")
    print(f"generated: {(out_dir / 'examples.md').relative_to(root).as_posix()}")
    print(f"fields: {len(FIELDS)}  records: {len(records)}  states: {len(STATES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
