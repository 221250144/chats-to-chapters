"""Commands used both by the installed Skill and the Python CLI."""

from __future__ import annotations

from pathlib import Path

from .adapters import load
from .analysis import _aggregate
from .edition import compose
from .manuscript import MODES, coverage, edition_draft, proofread, resolve, term_audit
from .model import InputError
from .notes import load_config
from .plates import select_plates
from .progress import attach_progress
from .research import passages, prepare

SAMPLES = {
    "couple": ("duo.jsonl", "couple.book.json"),
    "friendship": ("friendship.jsonl", "friendship.json"),
    "group": ("group.jsonl", "group.book.json"),
}


def add_commands(commands, source, dates):
    plan = commands.add_parser(
        "prepare", parents=[source, dates], help="生成不含正文的回读线索与绑定输入的空书稿"
    )
    plan.add_argument("-o", "--output", type=Path, required=True)
    plan.add_argument("--mode", choices=MODES, help="默认使用 group 或 friendship")
    plan.add_argument("--clusters", type=int, default=4, help="默认 4 组，0 跳过，最高 30")
    plan.add_argument("--model-dir", type=Path, help="用本机 ONNX 权重给片段分组")
    page = commands.add_parser(
        "read", parents=[source, dates], help="按顺序分批查看对话片段，可限定人物"
    )
    page.add_argument("--config", type=Path, help="使用书稿绑定的来源和日期范围")
    page.add_argument("--after", type=int, default=0, help="从上一批的 next_after 继续")
    page.add_argument(
        "--positions",
        type=int,
        nargs="+",
        help="一次定位 1 至 30 个编号所在的完整片段，按时间合并去重",
    )
    page.add_argument(
        "--context", action="store_true", help="给 --positions 增加前后各一个片段，最多 10 个编号"
    )
    page.add_argument("--track", type=int, help="按书稿中从 1 开始的选词序号，按时间回读命中片段")
    page.add_argument("--highlights", metavar="YYYY", help="选读这一年逐月挑出的候选片段")
    page.add_argument(
        "--spread", action="store_true", help="配合 --highlights 跨月份取样，每月最多一段"
    )
    page.add_argument("--progress", type=Path, help="有书稿时记录已输出的正文片段，不记录文字")
    page.add_argument("--unseen", action="store_true", help="跳过进度文件中已有的片段")
    page.add_argument("--person", help="只读该成员参与的片段，例如 P3")
    page.add_argument("--limit", type=int, default=5, help="每批 1 至 30 段")
    page.add_argument("--show-text", action="store_true", help="将命中片段原文打印到当前终端")
    progress = commands.add_parser(
        "progress", parents=[source], help="查看已输出的片段、月份和未回读的书稿证据"
    )
    progress.add_argument("--config", type=Path, required=True, help="使用书稿绑定的来源和日期范围")
    progress.add_argument("--progress", type=Path, required=True, help="本会话的回读进度路径")
    audit = commands.add_parser(
        "verify", parents=[source], help="核对书稿、引文位置、年代和成员覆盖"
    )
    audit.add_argument("--config", type=Path, required=True)
    audit.add_argument(
        "--show-text", action="store_true", help="并列显示正文与所引用的证据，请仅在获准时使用"
    )
    audit.add_argument("--strict", action="store_true", help="未覆盖年份或关键篇章时返回非零退出码")
    build = commands.add_parser("build", parents=[source], help="生成独立互动年鉴、Markdown 和图表")
    build.add_argument("--config", type=Path, help="已编辑的书稿，省略则生成统计版")
    build.add_argument("--mode", choices=MODES, help="统计版的模板，已有书稿时沿用书稿设置")
    build.add_argument("--strict", action="store_true")
    build.add_argument("-o", "--output", type=Path, required=True)
    quotes = build.add_mutually_exclusive_group()
    quotes.add_argument(
        "--html-quotes", action="store_true", help="只在 HTML 显示选定的原句，Markdown 不展示"
    )
    quotes.add_argument(
        "--include-quotes", action="store_true", help="在网页和 Markdown 中嵌入挑选过的原句"
    )
    build.add_argument("--album", action="store_true", help="另存九张 PNG、九页 PDF、预览和 ZIP")
    build.add_argument(
        "--story-album",
        action="store_true",
        help="用书稿 plate 的专属短文制作图册，包含 --album，原始引文不会自动入图",
    )
    demo = commands.add_parser("showcase", help="从虚构数据重建情侣、好友、群聊三套完整示例")
    demo.add_argument("-o", "--output", type=Path, default=Path("out/chapters"))
    demo.add_argument("--mode", choices=MODES)
    demo.add_argument("--album", action="store_true")


def showcase(dest, mode=None, album=False):
    samples = Path(__file__).parent / "samples"
    stats = {}
    for key, (source, config) in SAMPLES.items():
        if mode and mode != key:
            continue
        stats[key] = compose(
            load(samples / source),
            Path(dest) / key,
            config=load_config(samples / config),
            strict=True,
            include_quotes=True,
            album=album,
            story_album=album,
        )
    return stats


def edition_command(args):
    if args.action == "showcase":
        return showcase(args.output, args.mode, args.album)
    tx = load(args.file, fmt=args.format)
    if args.action == "prepare":
        return prepare(
            tx,
            args.output,
            mode=args.mode,
            since=args.since,
            until=args.until,
            clusters=args.clusters,
            model_dir=args.model_dir,
        )
    if args.action == "progress":
        book = resolve(tx, load_config(args.config))
        return attach_progress(args, tx, book.since, book.until).summary(book)
    if args.action == "read":
        book = resolve(tx, load_config(args.config)) if args.config is not None else None
        progress = attach_progress(args, tx, book.since if book else "", book.until if book else "")
        result = passages(
            tx,
            since=args.since,
            until=args.until,
            book=book,
            exclude=progress.seen if args.unseen else (),
            spread=args.spread,
            track=args.track,
            highlights=args.highlights,
            context=args.context,
            after=args.after,
            limit=args.limit,
            person=args.person,
            positions=args.positions,
            show_text=args.show_text,
        )
        if progress:
            if args.show_text:
                progress.record(result["passages"])
            result["progress"] = progress.summary(book)
        return result
    if args.action == "verify":
        book = resolve(tx, load_config(args.config))
        result = coverage(tx, book, strict=args.strict)
        messages = tx.select(book.since, book.until)
        data = _aggregate(tx, messages, book.notes.terms, book.exact_terms, book.term_exclusions)
        plates = select_plates(data, messages, book)
        result["term_audit"] = term_audit(messages, book)
        result["chart_plan"] = [
            {
                "page": i,
                "chart": p.key,
                "title": p.title,
                "metric": p.value,
                **({"detail": p.body} if args.show_text else {}),
            }
            for i, p in enumerate(plates, 1)
        ]
        if args.show_text:
            result["review"] = list(proofread(tx, book))
        return result
    if args.mode and args.config:
        raise InputError("请在书稿中指定 mode，使用 --config 时无需添加 --mode。")
    config = load_config(args.config) if args.config else edition_draft(tx, mode=args.mode)
    return compose(
        tx,
        args.output,
        config=config,
        strict=args.strict,
        album=args.album,
        story_album=args.story_album,
        include_quotes=args.include_quotes,
        html_quotes=args.html_quotes,
    )


def reading_scope(tx, args):
    if args.config is None:
        return args.since, args.until
    if args.since or args.until:
        raise InputError("使用书稿时请在书稿中设置日期范围。")
    book = resolve(tx, load_config(args.config))
    return book.since, book.until
