# Personal Portal

[English](README.md) | **简体中文**

把常用服务、项目入口和分享资料放进一个可搜索的个人导航页，也可以让 AI 按统一规则维护内容和卡片配图。配合 [Chrome Site Search](#从-chrome-地址栏直接搜索)，可直接从浏览器地址栏搜索并打开导航中的条目。

纯静态 HTML、CSS 和 JavaScript，无后端、无需安装前端依赖或构建。服务与分享分为两个空间，顶部统一搜索；卡片支持深浅主题、分类、编辑和配置导入导出。卡片支持本地原生截图与裁切，加载失败时保留 SVG 或白卡，不依赖远程图片服务。

**采用 [MITNC v1.0 许可证](LICENSE)**（[MIT + NO CLAUDE License](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE)）。 源码仓库：[ai-freer/localhost-portal-public](https://github.com/ai-freer/localhost-portal-public)。 示例全部使用 example.com 虚构地址和虚构内容；打开示例链接不代表有对应的真实服务。

## 先运行起来

需要 Python 3（本次验证使用 3.13）和现代浏览器。Node.js 只用于开发检查，日常运行不需要。自启动脚本只支持 macOS；手动 HTTP 启动可用于其他安装了 Python 的系统。

取得项目文件后，在终端进入包含 `index.html` 的目录，再运行：

```bash
python3 portal_server.py --port 7576
```

Windows 若没有 `python3` 命令，可改为：

```powershell
py -3 portal_server.py --port 7576
```

在浏览器打开 [本机导航](http://127.0.0.1:7576)。看到“我的服务”中的 4 张示例卡片，切换“分享链接”看到 6 张示例卡片，即完成首次加载。按 `Ctrl+C` 停止终端里的服务。

不要直接双击 HTML。若端口被占用，换一个端口，同时修改浏览器地址。`127.0.0.1` 始终指当前电脑；导航不会替你安装卡片所指向的应用，也不会自动建立 SSH 隧道。

内置服务器仅监听本机，并只提供 `portal_server.py` 中明确列出的运行文件及 `assets/` 下的 PNG、JPEG、WebP、AVIF 图片。Git 元数据、文档、脚本、目录列表和符号链接均不会通过 HTTP 提供。请使用此启动命令；换成通用目录服务器会失去这项保护。图片按配置放入 `assets/card-media/`，目录和文件名使用英文字母、数字、下划线或连字符；图片扩展名不区分大小写。新增其他运行资源需同步审查服务器白名单。公开部署与访问控制需要另行设计。

## macOS 登录自启动

先停止上面手动启动的 HTTP 服务，避免占用同一端口。然后在项目目录执行：

```bash
./install-autostart.sh --port 7576
```

安装后立即启动，以后在当前用户登录时启动；进程退出会自动恢复。脚本识别自身所在项目目录，只监听本机，不需要 sudo；端口占用或已有安装会报错，不停止其他服务。

仅查看将生成的配置：

```bash
./install-autostart.sh --dry-run --port 7576
```

不再需要自启动时，再单独执行：

```bash
./uninstall-autostart.sh
```

卸载保留项目文件和收藏。改端口、移动目录、换电脑及日志说明见 [AUTOSTART.md](AUTOSTART.md)。未实测系统重启或退出后重新登录；已经实测安装、进程自动恢复和卸载。

## 填入自己的内容

新增服务和分享均须先备封面。优先使用原生素材或完整官方标识，其次为概念图，最后为专属 SVG。每条新分享还需专属 SVG 兜底，连接地址可使用对应类型线稿。favicon 不能单独作为封面。用 `services covers` 或 `shares covers` 复核。

- **用 CLI**：`python3 portal_cli.py services list --query workbench` 可查询文件。`services` 和 `shares` 均支持增删改查及 `status`。启用 `filePersistence` 并以 `--editable` 启动后，增删改会优先复用已有 Portal 标签页，在后台同步实例文件和浏览器收藏。分享空间还可以删除空分类。见 [CLI 命令示例](CLI.md)。
- **在页面编辑**：添加服务或分享，使用卡片菜单修改、删除。适合日常少量维护。
- **修改配置文件**：自己编辑 JSON，或让 AI 修改。适合批量整理、分类和制作配图。

| 文件 | 维护内容 |
| --- | --- |
| `instance.json` | 站点名称、分类图标与配色、排序规则、浏览器存储键 |
| `services.json` | 服务入口、搜索别名、备注和非网页连接串 |
| `shares.json` | 报告、资料等分享条目，以及日期和配图引用 |
| `artwork.json` | 服务与分享的专属 SVG 线稿 |

例如，要增加网页服务，可把下面条目加入 `services.json` 的 `services` 数组，再把示例地址替换成自己的地址：

```json
{
  "id": "my-workbench",
  "name": "我的工作台",
  "url": "https://example.com/my-workbench",
  "category": "工具",
  "aliases": ["workbench"],
  "emoji": "🧰",
  "note": "日常工作入口"
}
```

不要把整个文件替换成单条记录。新增分享、分类和配图的完整说明见 [CONFIGURATION.md](CONFIGURATION.md) 与 [SHARE_CARD_STYLE.md](SHARE_CARD_STYLE.md)。演示配置关闭了服务探测；需要检测时在 `instance.json` 将 `probeServices` 改为 `true`。“可达”只代表收到 HTTP 响应，不证明登录成功或应用健康。站点同源策略限制浏览器探测时，可在 `instance.json` 中通过 `serverProbes` 单独开启[本机服务端探测](CONFIGURATION.md#本机服务端探测)，保留站点的安全策略。

### 保存与备份要分清

启用本机写入后，CLI 和页面修改都会保存到实例文件与当前浏览器。在默认的仅浏览器模式下，可以按以下步骤备份：

1. 在服务“配置”菜单导出服务，在“分享配置”菜单导出分享。
2. 核对下载内容，写回对应的 `services.json`、`shares.json`。
3. 连同 `instance.json` 和 `artwork.json` 保存到自己的私有备份。

已有浏览器收藏优先于文件配置。修改文件后，如果页面仍显示旧内容，先导出浏览器尚未备份的修改，再合并并导入；提高 `version` 不会覆盖收藏。导入会替换对应空间，两个空间分别操作。

第一次建立个人实例时可设置自己的 storage 前缀；使用后不要随意改键。不同端口、`localhost` 和 `127.0.0.1` 是不同浏览器来源，收藏不会自动互通。换端口或设备前先导出。

## 让 AI 帮你使用和维护

本项目自带 [portal-maintainer Skill](skills/portal-maintainer/SKILL.md)。能读取项目文件的 AI 不需要安装插件，只需按下面的提示读取文档：

```text
请在我指定的 Personal Portal 项目目录工作。
先读取 AGENTS.md 和 skills/portal-maintainer/SKILL.md，按任务需要查阅其他文档。
本次任务：帮我启动导航，并把下列链接加入合适的空间和分类。
保留已有内容，核对是否有未导出的浏览器编辑。新增服务和分享都要先准备封面，分享另备专属线稿。
只修改这个实例，不安装自启动或发布网站，除非我另行要求。
项目目录：填写我的实际项目目录
链接信息：填写标题、完整 URL、用途、可选分类/日期/别名
```

也可以把任务改为“为现有卡片换配图”“导出并合并收藏”“按指定端口安装自启动”。Skill 说明了启动、配置、维护和备份的不同处理流程。支持 Skills 的客户端可自行安装整个 `skills/portal-maintainer` 文件夹；项目不会自动修改客户端设置。没有浏览器能力的 AI 可以修改文件，但必须说明没有验证页面或浏览器收藏。

## 搜索与快捷入口

顶部搜索覆盖服务和分享两个空间；空间内搜索只筛选当前空间和分类。`⌘K` / `Ctrl+K` 或 `/` 聚焦全局搜索。经常使用的条目可在配置中添加易记的 `aliases`，便于中英文搜索。

### 从 Chrome 地址栏直接搜索

这是导航的快捷入口：配置一次 Chrome **Site Search（站内搜索）** 后，就能在地址栏输入快捷字和关键词，搜索自己的服务与分享，无需先手动打开导航页。搜索的是导航里已有的条目，不是目标网站全文或互联网上的内容；不需要浏览器扩展，也不用更换默认搜索引擎。

#### 配置一次

1. 按前文启动导航，确认浏览器能打开实际实例地址。下例使用公版默认端口 `7576`；如果你用了其他端口，替换 URL 中的端口。
2. 在 Chrome 地址栏打开 `chrome://settings/searchEngines`，或进入“设置 → 搜索引擎 → 管理搜索引擎和站内搜索”。
3. 在 **Site Search / 站内搜索** 区域选择“添加”，填写以下字段并保存：

| Chrome 字段 | 示例值 | 说明 |
| --- | --- | --- |
| Name / 名称（部分版本显示 Search engine） | `Personal Portal` | 自己能辨认的名称 |
| Shortcut / 快捷字 | `go` | 可换成未被其他搜索入口占用的短词 |
| URL with `%s` in place of query | `http://127.0.0.1:7576/?q=%s` | `%s` 原样保留，Chrome 会替换成输入的关键词 |

导航页面底部的“地址栏快开”会显示当前实例对应的 URL，也可以从那里复制。使用与日常访问导航相同的主机名和端口，不要随意将 `127.0.0.1` 换成 `localhost`：它们使用不同的浏览器收藏存储。

Chrome 的设置名称可能因语言和版本略有差异，参见 [Chrome 官方站内搜索说明](https://support.google.com/chrome/answer/95426?hl=zh-Hans)。

#### 日常使用

1. 按 `⌘L`（macOS）或 `Ctrl+L`（Windows/Linux）聚焦地址栏。
2. 输入 `go`，按 **Tab** 进入该站内搜索模式；若 Chrome 设置允许，也可用空格触发。
3. 输入导航条目的名称或别名，再按 **Enter**。例如：`go` → `Tab` → `工作台` → `Enter`。

Chrome 会把关键词传给导航的 `?q=` 参数，导航跨服务与分享搜索：

- **唯一匹配**：名称、原名或别名完全匹配时倒计时 3 秒，否则 10 秒，再执行该条目的打开或复制地址操作；可点击“取消”或按 Escape。
- **多个匹配或没有匹配**：保留结果页，不自动选择目的地。
- **连接地址类服务**：按条目设置复制地址，而不是当作网页打开；剪贴板写入可能受浏览器权限限制。
- **在导航页面手动输入搜索词**：不启动自动倒计时。

#### 无法使用时

- 打不开导航：确认本机 HTTP 服务正在运行、端口与 Site Search URL 一致；需要登录后常驻时按 [自启动说明](AUTOSTART.md) 安装。
- `go` 被当作普通搜索词：先输入 `go` 并按 Tab，确认已切换到 Personal Portal 搜索模式；检查快捷字是否冲突或被停用。
- 结果与日常收藏不同：确认是同一个 Chrome 配置文件、同一个主机名和端口。浏览器保存的收藏优先于文件配置，不要通过清空收藏排查。
- 换电脑后：需要在那台电脑恢复并启动导航，核对 Chrome 是否已有该站内搜索配置；`127.0.0.1` 不会连接原电脑。配置收藏与本机自启动也不会因添加 Site Search 自动迁移。

## 公共框架与个人实例

建议使用两个独立目录：一个维护公共框架和虚构示例，一个保存自己使用的完整程序及真实配置。个人实例可以保存在独立私有仓，作为实际运行与恢复备份。

两个目录不会自动同步。通用功能在框架目录开发和验证后，按 `framework.json` 清单审查并更新个人实例；保留四份实例 JSON、存储键和本机生成的自启动配置。不要整目录覆盖，也不要把个人仓历史合并回公共仓。

运行完整备份不依赖临时下载公共框架。模板本身不提供账号登录、云同步或目标服务安装。Git 仓私有不等于部署的网站私有。

## 开发检查

在项目根目录运行（本次验证使用 Node.js 22、Python 3.13）：

```bash
node --test config.test.cjs git-privacy.test.cjs card-media.test.cjs service-presentation.test.cjs
python3 autostart.test.py
python3 server.test.py
python3 -B portal_cli.test.py
node check-public.cjs --identity-file .git/approved-public-identities.json
```

前面的命令检查配置、保存规则、自启动、HTTP 隔离、CLI 和 Git 隐私检查逻辑。最后一项只适用于保持虚构示例的发布候选稿；填写真实内容的个人实例不应为了通过它而删除自己的配置。

该脚本检查当前文件白名单、示例 URL 和部分敏感模式，并审查所有分支/标签可达的提交作者、提交者、标签作者、消息及历史文件对象（包括已删除文件），同时检查下次提交实际使用的身份。不会修改 Git 配置或历史。

公开身份需要使用 GitHub 提供的 noreply 邮箱，并显式批准姓名与邮箱组合。把批准列表放在仓库外的 JSON 文件中，格式为 `[{"name":"公开署名","email":"GitHub 设置中提供的 noreply 邮箱"}]`，运行 `node check-public.cjs --identity-file /path/to/approved-identities.json`。未提供列表、历史身份不合规或下次提交身份不合规均返回失败；不要为消除提示而批准私人邮箱。

检查不是完整秘密扫描器：不会扫描不可达对象、reflog 或截图像素，也不能识别所有私人域名和文本。通过后仍需人工审查待上传内容与许可证。维护者发布前应使用已批准的公开身份列表运行检查。身份批准文件仅保存在本机 .git/approved-public-identities.json，不进入提交；其他维护者需按上面的格式建立自己的批准列表。

视觉变化还应实际检查桌面 1440×1000、手机 390×844 的深浅主题。目录布局和详细绘图要求以项目文档为准。

## 卡片原生截图

现支持原生内容优先的三级配图与逐卡裁切。可选 card-media.json / assets/card-media/ 属于实例配置；card-media.js / card-media.css 属于通用框架。没有配图或加载失败保留原 SVG/白卡，不覆盖收藏。详见 CONFIGURATION.md 与项目维护 Skill。备份实例时一并保留这些可选素材。

## 许可证

本项目采用 [MITNC v1.0 许可证](LICENSE)（[规范文本](https://github.com/the-shop/mitnc/blob/v1.0/LICENSE)），版权署名为 ai-freer。
