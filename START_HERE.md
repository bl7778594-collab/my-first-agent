# 换台电脑继续开发

在 VS Code 或 Codex 中打开包含 reader_agent.py 的文件夹。可以直接告诉助手「先读 START_HERE.md 和 READER.md，接着做 Gemini 每日推荐的自动接收」。

## 接续进度

目标是保留 Gemini 对话实际选出的每日 3 篇论文和 3 篇文章，自动获取原始链接，精读后写入已有 Notion 数据库。重新搜索可能改变选文。下一步先验证哪个渠道能拿到原有推荐的六条正文链接。目前尚未接通自动接收、定时执行或真实数据库联调。

reader_agent.py 已支持读取链接列表、解析网页和 PDF、按行摘录、双语对照、总结、知识架构、本地缓存及可选 Notion 写入。test_reader.py 使用模拟数据，不需要密钥。read_today.cmd 是 Windows 剪贴板入口。

## 在项目目录运行

Windows PowerShell

```powershell
py -m pip install -r requirements-reader.txt
py -X utf8 test_reader.py
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path urls.txt)) { New-Item urls.txt -ItemType File }
```

macOS 或 Linux

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-reader.txt
python test_reader.py
cp -n .env.example .env
touch urls.txt
```

开发和离线测试可直接进行。真实试读时在本机 .env 填入 Gemini 密钥，同步时再配置 Notion。密钥、历史笔记和私人链接不随代码迁移。详见 READER.md，macOS 或 Linux 激活虚拟环境后请把其中的 py 替换为 python。
