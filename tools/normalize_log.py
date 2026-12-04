#!/usr/bin/env python3
"""把运行日志里的执行机绝对路径归一化为仓库内相对写法。

日志入库前必须过一遍本脚本：pytest 的 rootdir、venv 的解释器路径、临时目录都会写入执行机路径，
直接提交会暴露本机目录结构。

用法：
  python tools/normalize_log.py --in raw.log --out docs/checks/pytest.log
  python tools/normalize_log.py --in raw.log --out out.log --map "D:/work=/work"

退出码：0 已写入且无本机路径残留，1 仍有残留，2 用法错误。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

DRIVE_PATH_RE = re.compile(r"[A-Za-z]:[\\/][^\s<>|]*")
UNIX_HOME_RE = re.compile(r"/(?:home|Users)/[^\s<>|/]+")
RESIDUAL = ("/home/", "/Users/", "AppData", "site-packages")


def read_text(path: Path) -> str:
    """按字节序标记判断编码：命令行重定向在 Windows 上可能写出 UTF-16。"""
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gbk", errors="replace")


def normalize(text: str, root: Path, extra: list[tuple[str, str]]) -> str:
    variants = {str(root), root.as_posix(), str(root).replace(chr(92), chr(92) * 2)}
    for variant in sorted(variants, key=len, reverse=True):
        if variant.strip():
            text = text.replace(variant, "<repo>")
    for old, new in extra:
        if old.strip():
            text = text.replace(old, new)
    text = DRIVE_PATH_RE.sub("<abs>", text)
    text = UNIX_HOME_RE.sub("<home>", text)
    return text


def residuals(text: str) -> list[str]:
    hits = [token for token in RESIDUAL if token in text]
    hits += sorted(set(DRIVE_PATH_RE.findall(text)))
    return hits


def main() -> int:
    parser = argparse.ArgumentParser(description="归一化日志里的执行机绝对路径")
    parser.add_argument("--in", dest="source", required=True)
    parser.add_argument("--out", dest="target", required=True)
    parser.add_argument("--root", default=str(REPO_ROOT))
    parser.add_argument("--map", action="append", default=[], metavar="OLD=NEW")
    parser.add_argument("--header", action="append", default=[], metavar="LINE")
    args = parser.parse_args()

    source = Path(args.source)
    if not source.is_file():
        print("找不到输入文件")
        return 2
    root = Path(args.root).resolve()
    extra: list[tuple[str, str]] = []
    for item in args.map:
        if "=" not in item:
            print("--map 需要 OLD=NEW 形式")
            return 2
        old, new = item.split("=", 1)
        extra.append((old, new))

    text = normalize(read_text(source), root, extra)
    # 子进程输出可能是 CRLF，写回时又会被文本模式再转一次，产生 CR CR LF，
    # 这里统一成 LF，并用 newline="" 落盘，保证入库日志的换行与行数稳定。
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if args.header:
        text = "\n".join(args.header) + "\n\n" + text
    target = Path(args.target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)

    hits = residuals(text)
    if "\x00" in text:
        hits.append("NUL 字节残留，说明源文件编码未被正确识别")
    print(f"written: {target.name}")
    print(f"lines: {text.count(chr(10)) + 1}")
    print(f"residual_local_paths: {len(hits)}")
    for hit in hits[:10]:
        print(f"  residual: {hit}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
