# 每日 AI 推荐

只编辑 `digests/YYYY-MM-DD.json`。CSV 是可覆盖的导出文件，`seen_ids.json` 只保存已确认入库的 ID 和原文 URL。校验、导出和状态筛选均可离线运行。

## PowerShell 快速验证

在项目根目录逐条运行。校验和导出只用 Python 标准库。新电脑要用阅读脚本时先安装已有依赖。

```powershell
py -m pip install -r requirements-reader.txt
```

用 [2026-12-29 示例](digests/2026-12-29.json) 校验并导出同目录的 UTF-8 BOM CSV。示例为手选的 3 篇论文和 3 篇文章，日期和阅读状态用于演示。

```powershell
py digest_schema.py digests/2026-12-29.json
Import-Csv digests/2026-12-29.csv -Encoding UTF8 | Format-Table Type, Status, Title
py reader_agent.py --digest digests/2026-12-29.json --status deep_read
py -m unittest -v test_digest
```

示例应导出 6 行数据。筛选命令只输出链接，每行一条记录，论文的原文和 PDF 之间用制表符分隔。省略 `--status` 可列出全部，支持 `unread`、`skimmed`、`deep_read`、`skip`。原有联网精读和 Notion 同步见 [READER.md](READER.md)。

## 全量深度导读

在项目根目录的 `.env` 中配置 `GEMINI_API_KEY`。默认模型与 chat.py 一致，为 `gemini-3.5-flash-lite`，可用 `GEMINI_MODEL` 覆盖。确认清单中都是可信、允许发送给 Gemini 的公开资料后，在 PowerShell 中运行：

```powershell
py reader_agent.py --digest digests/2026-12-29.json --deep-brief-all
Get-Content .\digests\2026-12-29_briefs\INDEX.md -Encoding UTF8
```

按 JSON 顺序处理全部条目，包括 `skip`。每篇目标约 800–1200 个汉字，涵盖背景、机制或论点、术语、局限、实践启发和精读建议。每篇抓取成功后调用一次 Gemini，首稿不足 750 个汉字时再请求一次扩写。实际篇幅可能浮动。

输出在 JSON 同目录的 `YYYY-MM-DD_briefs/`。例如 `01_arxiv_1706.03762.md`，文件名中的特殊字符会替换为下划线。打开 `INDEX.md` 可查看来源、原文、PDF、精读建议和相对链接。

抓取或生成失败时，分文件记录原因，目录标记失败，其余条目继续。全部成功时退出码为 0，有失败时为 1。重复运行会重新请求全部文章并覆盖同名文件，请先备份手动修改过的内容。此模式不与 `--status` 或 `--sync` 同用，不更新阅读状态、去重记录或 Notion。

### 断点续跑和重试

中途关闭窗口或部分生成失败后，在 PowerShell 中运行：

```powershell
py reader_agent.py --digest digests/2026-12-29.json --deep-brief-all --only-failed
```

脚本按序号和 ID 匹配分文件，只生成缺失文件或包含 `## 生成失败` 的文件。已有成功文件会原样保留，精读建议从正文恢复。即使全部跳过，也会重建完整的 `INDEX.md`。首次运行时若没有任何分文件，会处理全部条目。续跑前请保持清单顺序和 ID 不变。

实际处理的两篇之间暂停 1.5 秒，跳过条目和批次末尾无需等待。首稿和扩写遇到 Gemini 503、429 或 UNAVAILABLE 时，每次请求最多追加 3 次重试，依次等待 2、4、8 秒，每次另加 0–1 秒随机延迟。

默认不切换模型。需要兜底时，在 `.env` 中设置 `GEMINI_FALLBACK_MODEL`，也可在命令行指定可用的模型 ID，命令行优先：

```powershell
py reader_agent.py --digest digests/2026-12-29.json --deep-brief-all --only-failed --fallback-model "替换为备选模型ID"
```

最后一次重试仍为 503 或 UNAVAILABLE 时，备选模型只请求一次。429 不触发切换。备选模型生成首稿后不再扩写，下一篇仍从主模型开始。成功文件顶部标注最终采用的模型。备选请求也可能产生费用。

运行离线测试（模拟抓取和模型调用，不消耗 API 额度）：

```powershell
py -m unittest -v test_digest test_reader test_briefs
```

## 每天怎么用

1. 复制示例为新日期的 JSON，更新日期、带 +08:00 的生成时间、内容和 counts。保持相同来源的同一篇文章使用稳定 ID。论文提供 pdf_url，文章明确填 null。
2. 运行校验命令。文件内重复 ID 或 URL 会报错，校验失败时不会覆盖旧 CSV。历史命中任一项会显示对应的 ID，CSV 仍保留完整清单。导入前请在 JSON 中替换不想重复导入的条目，重新导出。CSV 的 Date 取推荐日期，Topics 用逗号拼接。
3. 仅当整份清单已成功入库，才加 `--confirm-import` 更新历史。此命令本身不会上传到 Notion。部分入库时，可在 Python 中调用 `mark_seen(已成功入库的条目列表)`。

```powershell
py digest_schema.py digests/2026-12-29.json --confirm-import
```

想演练去重时，用以下命令指定临时历史文件。第二次应提示重复 6 条，不会污染项目历史。

```powershell
$historyFile = Join-Path $env:TEMP ("digest-" + [guid]::NewGuid() + ".json")
py digest_schema.py digests/2026-12-29.json --history $historyFile --confirm-import
py digest_schema.py digests/2026-12-29.json --history $historyFile
```

当前 GitHub 仓库公开。提交前请检查推荐清单、CSV 和去重历史中是否包含私人链接。
