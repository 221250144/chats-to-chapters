"""Bundle a small, deterministic skill from reviewed sources, never a directory walk."""

from __future__ import annotations

import argparse
import hashlib
import io
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "chats-to-chapters"
SAMPLES = {
    "chat_yearbook/samples/couple.book.json": "99e89f671e08b03f873f263ff241b2ddbb3a61783ab79b878dab5c800cab55ec",
    "chat_yearbook/samples/duo.json": "41aac497c6d27ce7b43d28389e5bc6a2fe0e9cf320a6b666bc55c99dcc633695",
    "chat_yearbook/samples/duo.jsonl": "8ba842735850bf811d0cba3f6c801baddd9c43c8d3e1469b26147efb7f2f49fb",
    "chat_yearbook/samples/friendship.json": "22680bcea1536940af2808237b2f5f52dbaf3cb729fad8505b465201b9428199",
    "chat_yearbook/samples/friendship.jsonl": "0e641df6f3d4485ac0dff5371a968aae7bd4fdcddf176e52dfed21d8af4bd127",
    "chat_yearbook/samples/group.book.json": "86fe2c34a848a4f5f9359618d63dd7f02af82e196da54cf9307638f674ae00b1",
    "chat_yearbook/samples/group.json": "02ad11adebfc5eb12f22c240cd7bd019f96f528ee732148e5844026037fc8647",
    "chat_yearbook/samples/group.jsonl": "7fbbee38077fd7e624de70709fbd1519812434f58ecf1f1411e6ddad66b48c78",
}

FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "LICENSE",
    "README.md",
    "SECURITY.md",
    "pyproject.toml",
    "scripts/chapters.py",
    *(
        f"references/{name}.md"
        for name in ("couple", "friendship", "group", "storytelling", "visualization")
    ),
    *(f"docs/{name}.md" for name in ("editions", "export", "formats", "methods", "reading")),
    *(f"examples/{name}.py" for name in ("__init__", "discover", "extension")),
    *(
        f"chat_yearbook/{name}.py"
        for name in (
            "__init__",
            "__main__",
            "adapters",
            "album",
            "analysis",
            "cli",
            "commands",
            "discovery",
            "edition",
            "extract",
            "figures",
            "insights",
            "manuscript",
            "model",
            "notes",
            "plates",
            "progress",
            "report",
            "research",
            "scenes",
            "semantic",
            "wechat",
        )
    ),
    *(
        f"chat_yearbook/assets/{name}"
        for name in (
            "couple.svg",
            "friendship.svg",
            "group.svg",
            "book.css",
            "album.css",
            "book.js",
        )
    ),
    *SAMPLES,
)


def read_source(root, name):
    path = root / name
    if path.resolve() != root.resolve() / name or not path.is_file():
        raise ValueError(f"缺失文件或符号链接，拒绝打包 {name}")
    data = path.read_bytes()
    if name in SAMPLES and hashlib.sha256(data).hexdigest() != SAMPLES[name]:
        raise ValueError(f"虚构样本与审阅版本不一致，拒绝发布 {name}")
    return data


def check_samples(root=ROOT):
    for name in SAMPLES:
        read_source(root, name)


def _manual(data):
    # Keep local links to bundled instructions. Link omitted previews to the repository.
    def target(m):
        caption, href = m.groups()
        if href.split("#")[0] in FILES or href.startswith(("https://", "#")):
            return m.group(0)
        return f"[{caption}](https://github.com/221250144/{NAME}/blob/main/{href})"

    return re.sub(r"!?\[([^\]\n]+)\]\(([^)\n]+)\)", target, data.decode()).encode()


def pack(output, *, root=ROOT):
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, "w") as bundle:
        for name in sorted(FILES):
            data = read_source(root, name)
            if name == "README.md":
                data = _manual(data)
            info = zipfile.ZipInfo(f"{NAME}/{name}")
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data)
    blob = memory.getvalue()
    output = Path(output)
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if output.is_symlink() or (
        output.exists() and (not output.is_file() or output.read_bytes() != blob)
    ):
        raise ValueError("目标文件已存在且不同，或为符号链接。请指定新文件。")
    if not output.exists():
        with output.open("xb") as handle:
            handle.write(blob)
    return hashlib.sha256(blob).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("dist/chats-to-chapters-skill.zip")
    )
    args = parser.parse_args()
    try:
        digest = pack(args.output)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"{len(FILES)} files · sha256 {digest}")


if __name__ == "__main__":
    main()
