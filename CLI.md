# Portal CLI

在实例目录运行 `python3 portal_cli.py --help`。CLI 默认使用 7576；实例使用其他端口时加 `--port`。全局选项放在 `services` 或 `shares` 前面。

```bash
python3 portal_cli.py services list --query workbench
python3 portal_cli.py shares show 'https://example.com/reading'
python3 portal_cli.py --port 7576 --browser chrome services add --name 'Workbench' --url 'https://example.com/workbench' --category '工具' --alias workbench
python3 portal_cli.py --port 7576 --browser chrome shares update 'https://example.com/reading' --name '阅读资料' --alias reading
python3 portal_cli.py --port 7576 --browser chrome services delete 'https://example.com/workbench'
python3 portal_cli.py --port 7576 --browser chrome shares status
```

- 两个空间都支持 `list`、`show`、`add`、`update`、`delete` 和 `status`。`list --query` 按名称、地址、分类、别名或说明筛选。`show`、`update` 和 `delete` 接受 ID 或完整 URL。查询参数和锚点会保留。新增服务连接串时加 `--non-web`。
- `list`、`show` 直接读文件，Portal 停止时也可用。增删改要求启用[本机写入模式](CONFIGURATION.md#保存导入与备份)。CLI 自动打开系统默认浏览器中的 Portal 标签页完成保存。macOS 可用 `--browser chrome` 指定 Chrome。请使用日常访问 Portal 的同一个浏览器配置文件和来源。
- CLI 成功返回 `inSync: true` 表示文件和该浏览器的收藏均已保存。其他已打开的同源标签页会收到收藏更新。`status` 只读，列出文件与该浏览器的条目数量、独有条目和冲突字段。`browserSaved: false` 表示该浏览器当前从文件读默认内容。已有差异时增删改会停止，保留双方内容。先查清差异再按配置文档核对合并。浏览器收到请求后若回传超时，先用 `list` 和 `status` 核实再重试。
- `update` 只改指定字段。重复传入 `--alias` 会替换整组别名，`--clear-aliases` 会清空。分享卡片按 [SHARE_CARD_STYLE.md](SHARE_CARD_STYLE.md) 准备配图，`--artwork` 引用 `artwork.json` 中已有的键。
