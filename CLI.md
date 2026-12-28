# Portal CLI

在实例目录运行 `python3 portal_cli.py --help`。CLI 默认使用 7576；实例使用其他端口时加 `--port`。全局选项放在 `services` 或 `shares` 前面。

```bash
python3 portal_cli.py services list --query workbench
python3 portal_cli.py shares show 'https://example.com/reading'
python3 portal_cli.py --port 7576 --browser chrome services covers
python3 portal_cli.py --port 7576 --browser chrome shares covers
python3 portal_cli.py --port 7576 --browser chrome shares update 'https://example.com/reading' --name '阅读资料' --alias reading
python3 portal_cli.py --port 7576 --browser chrome services delete 'https://example.com/workbench'
python3 portal_cli.py --port 7576 --browser chrome shares status
python3 portal_cli.py --port 7576 --browser chrome shares delete-category '待整理'
```

- 两个空间都支持 `list`、`show`、`add`、`update`、`delete`、`status` 和 `covers`。`list --query` 按名称、地址、分类、别名或说明筛选。`show`、`update` 和 `delete` 接受 ID 或完整 URL。查询参数和锚点会保留。新增服务连接串时加 `--non-web`。
- `list`、`show` 直接读文件，Portal 停止时也可用。增删改要求启用[本机写入模式](CONFIGURATION.md#保存导入与备份)。CLI 优先用已打开的 Portal 标签页在后台同步。没有可响应的标签页，或打开了多个匹配的浏览器配置文件时，会通过指定浏览器打开一个标签页。macOS 可用 `--browser chrome` 指定 Chrome，省略时自动打开使用系统默认浏览器。更新页面脚本后刷新旧标签页。只有服务器代码或启动参数发生变化时才需重启服务。
- CLI 成功返回 `inSync: true` 表示文件和该浏览器的收藏均已保存。`browserTab: "reused"` 表示复用了标签页，`"opened"` 表示本次打开了标签页。其他已打开的同源标签页会收到收藏更新。`status` 只读，列出文件与该浏览器的条目数量、独有条目和冲突字段。`browserSaved: false` 表示该浏览器当前从文件读默认内容。已有差异时增删改会停止，保留双方内容。先查清差异再按配置文档核对合并。浏览器收到请求后若回传超时，先用 `list` 和 `status` 核实再重试。
- `services add` 默认从网页站点读取同源 favicon，并将可用图标缓存成实例内的 PNG。拿不到时沿用默认图标。指定 `--no-favicon` 可跳过这次读取。已配置的品牌标识优先，已有条目的图标按原配置显示。
- `update` 只改指定字段。重复传入 `--alias` 会替换整组别名，`--clear-aliases` 会清空。分享卡片按 [SHARE_CARD_STYLE.md](SHARE_CARD_STYLE.md) 准备配图，`--artwork` 引用 `artwork.json` 中已有的键。
- `shares delete-category` 按完整名称删除空分享分类并同步浏览器。仍有链接的分类会拒绝删除。分类主题保存在 `instance.json`，如需复用可直接新建同名分类。

## 先准备封面，再新增

新增、改 URL、切换连接类型或更改线稿时，CLI 和页面在保存前检查封面。页面导入也检查新增或改动配图的条目。旧收藏仍可读取、改名和删除。直接编辑文件时请遵循相同规则，手改不会触发保存检查。

1. 按[三级选图流程](skills/portal-maintainer/references/card-visual-curation.md)先看原生素材。图片放到实例 `assets/card-media/` 下，在 `card-media.json` 的对应空间以完整 URL 为键，保留查询参数和锚点。原生图用 `level: 1`，网页服务也可用完整的官方 `brand.file`。原生内容确实不适合时才用 `level: 2` 和 `type: "generated"` 的概念图。保留来源与选用理由，裁切格式见[配置说明](CONFIGURATION.md#可选-card-mediajson)。
2. 前两级均不可用时，在 `artwork.json` 中准备独立、可见的 96×64 静态 SVG 线稿，用 `--artwork` 引用。**新增分享即使有主图，也必须有专属线稿兜底。** 两个空间共用线稿库，避免复用同一个键或复制同一份线稿。连接地址使用[对应类型线稿](CONFIGURATION.md#连接地址卡片)，保持复制动作。常规网页不得改成连接地址来跳过检查。
3. 以下示例假定素材已备好。第一条需要对应服务图片映射，后两条分别引用两个未被占用的线稿键。CLI 不自动生成图片。favicon、emoji、仅设置 `brand.iconOnly` 的图标和通用占位图都不能代替封面。

```bash
python3 portal_cli.py --browser chrome services add --name 'Workbench' --url 'https://example.com/workbench' --category '工具' --alias workbench
python3 portal_cli.py --browser chrome services add --name '实验工具' --url 'https://example.com/lab' --category '工具' --artwork lab
python3 portal_cli.py --browser chrome shares add --name '学习手册' --url 'https://example.com/guide#intro' --category '学习资料' --artwork guide
```

新增成功返回 `cover.level`、`cover.type` 和相应的图片、线稿键或连接类型。`inSync` 仅表示文件与浏览器收藏一致。缺少封面、主图解码失败、裁切越界、原图尺寸不符或线稿不可见时拒绝写入。仅刷新素材时更新本地文件后刷新页面即可，无需重复新增。

`services covers` 和 `shares covers` 只读检查所选浏览器当前收藏，返回 `total`、`covered`、`missing` 和 `inSync`。发现缺项时列出名称、ID 与原因，退出码为 1。若收藏有分歧，先用 `status` 核对。检查能验证文件与可见像素，主题是否匹配、选图顺序和文字可读性仍需按[视觉规范](SHARE_CARD_STYLE.md)实看截图。
