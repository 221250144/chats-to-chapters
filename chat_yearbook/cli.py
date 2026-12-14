"""Thin CLI over the Python API. On success stdout is JSON, never a progress log."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adapters import FORMATS, load
from .commands import add_commands, edition_command, reading_scope
from .extract import extract_qq, inspect_transcript
from .model import InputError
from .notes import draft, load_config
from .progress import attach_progress
from .report import export
from .scenes import find_scenes


def _parser():
    parser = argparse.ArgumentParser(
        prog="chats-to-chapters", description="从单个会话复算统计、检索片段、生成静态年鉴。"
    )
    commands = parser.add_subparsers(dest="action", required=True)
    demo = commands.add_parser("demo", help="使用随包提供的两组虚构数据复现结果")
    demo.add_argument("-o", "--output", type=Path, default=Path("out/demo"), help="默认 out/demo")
    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("file", type=Path, help="单个会话文件")
    source.add_argument(
        "--format",
        choices=FORMATS,
        default="auto",
        help="默认按后缀和结构识别。微信合并转发只有一两位发言人的群请指定 wechat-group",
    )
    commands.add_parser("inspect", parents=[source], help="核对输入范围、跳过数和发言人编号")
    extract = commands.add_parser(
        "extract-qq", help="把已导出的 QQ 普通 JSON 分别整理为文字 JSONL 和检查清单"
    )
    extract.add_argument(
        "files", nargs="+", type=Path, help="一个或多个 QQ Chat Exporter 普通 JSON"
    )
    extract.add_argument(
        "-o", "--output", required=True, type=Path, help="新的私有目录，含聊天原文"
    )
    init = commands.add_parser("init", parents=[source], help="生成绑定当前输入的解读草稿")
    init.add_argument("-o", "--output", type=Path, required=True, help="写入新的 JSON 文件")

    dates = argparse.ArgumentParser(add_help=False)
    dates.add_argument("--since", default="", metavar="YYYY-MM-DD", help="起始日，包含当天")
    dates.add_argument("--until", default="", metavar="YYYY-MM-DD", help="截止日，包含当天")
    scenes = commands.add_parser(
        "scenes", parents=[source, dates], help="按话题、编号或引用定位片段"
    )
    scenes.add_argument("--config", type=Path, help="使用书稿绑定的来源和日期范围")
    scenes.add_argument("--progress", type=Path, help="有书稿时记录已输出的正文片段，不记录文字")
    scenes.add_argument("--unseen", action="store_true", help="跳过进度文件中已有的片段")
    modes = scenes.add_mutually_exclusive_group()
    modes.add_argument("--query", default="", help="输入检索词或一段描述")
    modes.add_argument("--similar", type=int, metavar="N", help="找与第 N 条所在片段相似的其他片段")
    modes.add_argument("--at", type=int, metavar="N", help="定位第 N 条文字所在片段")
    scenes.add_argument(
        "--pair",
        nargs=2,
        default=(),
        metavar=("P1", "P2"),
        help="两人均在场，配合 --quoted 限定相互间的引用",
    )
    scenes.add_argument("--quoted", action="store_true", help="只选有跨人引用的片段")
    scenes.add_argument("--show-text", action="store_true", help="在终端显示匹配片段的原文")
    scenes.add_argument("--one-per-year", action="store_true", help="每年取排序最高的一个片段")
    scenes.add_argument("--limit", type=int, default=8, help="默认返回 8 个片段")
    scenes.add_argument("--model-dir", type=Path, help="使用本地 ONNX 模型替代词项检索")
    analyze = commands.add_parser(
        "analyze", parents=[source, dates], help="输出 JSON、CSV、SVG、Markdown 和 HTML"
    )
    analyze.add_argument("-o", "--output", required=True, type=Path, help="新的报告目录")
    analyze.add_argument("--config", type=Path, help="本地编辑的 JSON 配置")
    analyze.add_argument(
        "--include-quotes", action="store_true", help="在两份报告中写入配置明确选中的原句"
    )
    add_commands(commands, source, dates)
    return parser


def _demo(root):
    source = Path(__file__).with_name("samples")
    result = {}
    for name in ("duo", "group"):
        tx = load(source / f"{name}.jsonl")
        data = export(
            tx, root / name, config=load_config(source / f"{name}.json"), include_quotes=True
        )
        result[name] = data["summary"]
    return result


def _run(args):
    if args.action in ("prepare", "verify", "read", "build", "showcase", "progress"):
        return edition_command(args)
    if args.action == "demo":
        return _demo(args.output)
    if args.action == "extract-qq":
        return extract_qq(args.files, args.output)
    tx = load(args.file, fmt=args.format)
    if args.action == "inspect":
        return inspect_transcript(tx)
    if args.action == "init":
        text = json.dumps(draft(tx), ensure_ascii=False, indent=2) + "\n"
        args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with args.output.open("x", encoding="utf-8", newline="\n") as fp:
                fp.write(text)
        except FileExistsError:
            raise InputError("草稿已存在，请指定新文件。") from None
        return {"created": True, "messages": len(tx.messages)}
    if args.action == "analyze":
        config = load_config(args.config) if args.config is not None else None
        return export(
            tx,
            args.output,
            config=config,
            since=args.since,
            until=args.until,
            include_quotes=args.include_quotes,
        )["summary"]
    since, until = reading_scope(tx, args)
    progress = attach_progress(args, tx, since, until)
    matches = find_scenes(
        tx,
        exclude=progress.seen if args.unseen else (),
        query=args.query,
        similar=args.similar,
        at=args.at,
        pair=args.pair,
        quoted=args.quoted,
        since=since,
        until=until,
        one_per_year=args.one_per_year,
        limit=args.limit,
        model_dir=args.model_dir,
    )
    result = [s.as_dict(show_text=args.show_text) for s in matches]
    if progress and args.show_text:
        progress.record(result)
    return result


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = _run(args)
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), flush=True)
        if getattr(args, "receipt", None):
            args.receipt.save()
    except InputError as error:
        print(f"输入错误 · {error}", file=sys.stderr)
        return 2
    except OSError:
        print("读写失败，请检查输入、输出及目录权限。", file=sys.stderr)
        return 1
    return 0
