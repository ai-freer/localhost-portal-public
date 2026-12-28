---
name: portal-maintainer
description: 维护 Personal Portal 实例的服务、分享、分类和卡片素材。新增服务或分享时先按三级规范准备封面，再用 Portal CLI 同步项目配置与浏览器收藏。按明确请求设置 Chrome Site Search 和 macOS 自启动。适用于具有 instance.json、services.json、shares.json、artwork.json 的导航项目。
---

# Personal Portal 维护

## 1. 确认实例和改动归属

从用户指定目录读取 AGENTS.md 和 README.md，核对四份实例 JSON。涉及浏览器收藏时确认 Portal 的主机名、端口和日常使用的浏览器配置文件。启动或核对运行状态时同时读取页面及配置，HTTP 200 只能证明有服务响应。

真实链接、分类、配图和本机设置留在个人实例。通用功能、视觉和 Skill 改善先在公版用示例数据实现、验证、本地提交，再按实例维护流程同步选定文件。保护实例 JSON、素材、浏览器收藏键和启动配置。发布、推送、上传及自启动按用户授权范围处理。

| 任务 | 参考 |
| --- | --- |
| 条目 CRUD 与同步 | [CLI.md](../../CLI.md) |
| JSON、分类、备份或差异合并 | [CONFIGURATION.md](../../CONFIGURATION.md) |
| 卡片素材、裁切和视觉验收 | [SHARE_CARD_STYLE.md](../../SHARE_CARD_STYLE.md) 与 [选图流程](references/card-visual-curation.md) |
| 启动、Site Search、macOS 自启动 | 实例 README，项目提供 AUTOSTART.md 时查该文件 |

实例缺少对应工具或文档时，核对源码和已有入口，再选择该实例支持的流程。

## 2. 维护条目和分类

**新增服务和分享卡片都必须有封面。** 使用 CLI、页面表单、手改文件或批量导入时都要逐卡执行。缺少合格封面时暂停该条新增，说明缺什么，禁止换入口绕过检查或先保存白卡。已有缺图条目保留，纯文字修改不换图。

1. **归入正确空间。** 服务空间收应用入口和确实需要复制的连接地址。分享空间收报告、资料和分享网页。发现监听端口时先确认用途，清理现有条目前核对目标及删除授权。新增内容使用用户给定地址，日期未知留空。
2. **查重并准备分类。** 优先用 `list` 或 `show` 查项目文件，用 `status` 对照浏览器收藏。按空间和完整 URL 查重，保留查询参数和锚点。编辑保留条目 ID、自定义字段和其他记录。优先复用分类，分类主题在 `instance.json` 配置。分享分类顺序在 `shares.json` 维护。
3. **先备封面。** 新增前读 [选图流程](references/card-visual-curation.md) 和 [视觉规范](../../SHARE_CARD_STYLE.md)，按下节备齐素材、映射和所需的 SVG。改 URL 时也要先核对新地址的配图。
4. **用 CLI 同步。** 实例提供 CLI 且启用本机文件写入时，优先用 [CLI](../../CLI.md) 增删改。执行 `services add` 或 `shares add` 后核对 `cover` 与选图一致，再查 `inSync` 确认文件与收藏同步。用 `services covers` 或 `shares covers` 只读复核对应空间，新条目不得出现在 `missing`。`browserTab` 显示是否复用了已打开的 Portal 标签页。删除空分享分类用 `shares delete-category "分类名"`，随后核对分类消失、条目数一致。
5. **处理差异或旧实例。** 保存冲突或回传超时先用 `status` 核对。网页直存模式也会检查文件版本。只有浏览器存储的旧实例按 ID 和 URL 核对文件与收藏，保留浏览器删除、自定义字段和无关条目。确认合并范围后再导入，无法判断冲突时保留双方版本。遵守实例的备份路径约定，保持服务与分享独立，保留现有存储键和配置版本。

服务与分享分别备份。完整恢复还需要 `instance.json`、`artwork.json` 以及使用中的可选素材和配图映射。

## 3. 维护卡片素材

1. **Level 1 原生内容优先。** 实看目标页面或原始素材，试裁核心内容，原生图片标记 `"level": 1`。服务也可用完整官方品牌图。CLI 会尝试缓存站点 favicon。favicon、emoji、`brand.iconOnly` 小图标都不能充当封面。
2. **Level 2 概念封面。** 原生内容不适用时，依据可靠内容在授权范围内生成，标记 `"level": 2, "type": "generated"`。两级栅格图均保存在实例 `assets/`，在 `card-media.json` 的 `services` 或 `shares` 下按完整 URL 映射，记录层级和来源。
3. **Level 3 专属线稿。** 前两级不可用时，给网页服务或分享绘制主题 SVG。先写入 `artwork.json`，再用 `--artwork` 引用独立稳定的键。**每条新分享即使有主图也必须带专属 SVG 兜底。** 纯连接地址使用对应服务类型的 SVG、用途标签与复制地址操作。空图、通用占位图和运行时白卡均不合格。

## 4. 管理本地入口

- **手动启动。** 复用同实例的本地服务。需要启动时选可用端口，通过项目的 `portal_server.py` 仅监听本机。旧启动方式迁移按实例规则验证。
- **macOS 自启动。** 用户明确要求时按实例启动文档安装或卸载。安装前查端口占用，搬迁目录前处理原启动项，换端口前备份该来源的浏览器收藏。
- **Chrome Site Search。** 为实际 Portal 地址配置 Name、Shortcut 和带 `?q=%s` 的 URL，快捷字可用 `go`。说明 `go → Tab → 关键词 → Enter`、唯一结果的可取消倒计时及连接地址的复制动作。只有用户要求代设置时才改浏览器配置，验收以地址栏实际触发为准。

## 5. 验证与交付

- 刷新后核对目标 URL、分类、保存、网格和全局搜索。新增或换图必须实看桌面 1440×1000 和手机 390×844 的深浅主题截图，检查原图露出、文字与操作区、加载失败回退。修正后重拍。缺图或验收未完成时明确报告，不能仅凭 `cover` 或 `inSync` 宣告完成。
- 按改动运行相应测试。配置与配图用 `node --test config.test.cjs card-media.test.cjs`，CLI 用 `python3 -B portal_cli.test.py`，服务和自启动用 `python3 -B server.test.py` 与 `python3 -B autostart.test.py`，服务图标用 `node --test service-presentation.test.cjs`。公版按仓库规则运行发布隐私检查。
- 说明实例、改动文件、文件与收藏的同步状态，以及实际完成的验收。无法验证浏览器时明确标记。框架本地提交、实例同步与发布分别报告。
