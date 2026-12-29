"""Validate a daily digest, export CSV, and track explicitly confirmed imports."""
import argparse
import csv
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from urllib.parse import urlsplit

HISTORY = Path(__file__).with_name("seen_ids.json")
TYPES = {"paper": "Paper", "article": "Blog"}
STATUSES = {"unread": "Unread", "skimmed": "Skimmed", "deep_read": "Deep Read", "skip": "Skip"}
HEADER = ["Title", "Date", "Type", "Source", "Topics", "Rationale", "Takeaway",
          "URL", "PDF", "Status", "Item ID"]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def valid_url(value):
    if not text(value) or any(c.isspace() for c in value):
        return False
    parts = urlsplit(value)
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def check_date(value, name):
    try:
        require(text(value) and date.fromisoformat(value).isoformat() == value, name)
    except ValueError:
        raise ValueError(f"{name} 应为 YYYY-MM-DD") from None


def validate_digest(data):
    require(isinstance(data, dict), "顶层应为对象")
    check_date(data.get("digest_date"), "digest_date")
    stamp = data.get("generated_at")
    require(text(stamp) and "T" in stamp and stamp.endswith("+08:00")
            and datetime.fromisoformat(stamp).utcoffset() == timedelta(hours=8),
            "generated_at 应为带 +08:00 的 ISO 8601 时间")
    items = data.get("items")
    require(isinstance(items, list), "items 应为数组")
    actual = {"papers": 0, "articles": 0}
    ids, urls = set(), set()
    for index, item in enumerate(items):
        loc = f"items[{index}]"
        require(isinstance(item, dict), f"{loc} 应为对象")
        for field in ("id", "type", "title", "source", "rationale", "key_takeaway", "read_status"):
            require(text(item.get(field)), f"{loc}.{field} 应为非空字符串")
        kind = item["type"]
        require(kind in TYPES, f"{loc}.type 应为 paper 或 article")
        actual[kind + "s"] += 1
        require(item["read_status"] in STATUSES, f"{loc}.read_status 无效")
        check_date(item.get("published_date"), f"{loc}.published_date")
        tags = item.get("tags")
        require(isinstance(tags, list) and all(map(text, tags)), f"{loc}.tags 应为字符串数组")
        require(valid_url(item.get("url")), f"{loc}.url 需要 HTTP(S) 链接")
        require("pdf_url" in item, f"{loc} 缺少 pdf_url")
        pdf = item["pdf_url"]
        require(valid_url(pdf) if kind == "paper" else pdf is None,
                f"{loc}.pdf_url 论文应为链接，文章应为 null")
        for field, seen in (("id", ids), ("url", urls)):
            value = item[field].strip()
            require(value not in seen, f"{loc}.{field} 重复：{value}")
            seen.add(value)
    counts = data.get("counts")
    require(isinstance(counts, dict) and all(type(counts.get(k)) is int for k in actual)
            and counts == actual, f"counts 应与实际数量一致：{actual}")


def load_digest(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    validate_digest(data)
    return data


def export_csv(data, path):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(HEADER)
        for item in data["items"]:
            writer.writerow([item["title"], data["digest_date"], TYPES[item["type"]],
                             item["source"], ",".join(item["tags"]), item["rationale"],
                             item["key_takeaway"], item["url"], item["pdf_url"],
                             STATUSES[item["read_status"]], item["id"]])


def load_seen(path=HISTORY):
    path = Path(path)
    if not path.exists():
        return {"ids": set(), "urls": set()}
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(raw, dict) and all(isinstance(raw.get(k), list) and all(map(text, raw[k]))
            for k in ("ids", "urls")), "历史文件需要 ids 和 urls 字符串数组")
    return {k: set(raw[k]) for k in ("ids", "urls")}


def is_seen(item, seen):
    return item["id"].strip() in seen["ids"] or item["url"] in seen["urls"]


def mark_seen(items, path=HISTORY):
    """Call only after successful import. Preserve existing entries on repeat runs."""
    path = Path(path)
    seen = load_seen(path)
    for item in items:
        seen["ids"].add(item["id"].strip())
        seen["urls"].add(item["url"])
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({k: sorted(v) for k, v in seen.items()},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def main():
    parser = argparse.ArgumentParser(description="校验推荐 JSON 并导出 CSV")
    parser.add_argument("digest", type=Path)
    parser.add_argument("--history", type=Path, default=HISTORY)
    parser.add_argument("--confirm-import", action="store_true", help="确认整份已入库，更新历史")
    args = parser.parse_args()
    try:
        csv_path = args.digest.with_suffix(".csv")
        require(args.digest.suffix.lower() == ".json", "输入文件应为 .json")
        require(args.history.resolve() not in (args.digest.resolve(), csv_path.resolve()),
                "历史文件不能与输入或输出文件相同")
        data = load_digest(args.digest)
        seen = load_seen(args.history)
        items = data["items"]
        repeated = [i["id"] for i in items if is_seen(i, seen)]
        export_csv(data, csv_path)
        print(f"校验通过，共 {len(items)} 条，已导出 {csv_path}")
        print(f"历史重复 {len(repeated)} 条", *repeated)
        if args.confirm_import:
            mark_seen(items, args.history)
            print(f"已更新 {args.history}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
