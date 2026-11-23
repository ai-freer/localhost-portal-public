---
name: portal-maintainer
description: 维护 Personal Portal 实例的服务、分享、分类和卡片素材，使用 Portal CLI 同步项目配置与浏览器收藏，或按明确请求设置 Chrome Site Search 和 macOS 自启动。适用于具有 instance.json、services.json、shares.json、artwork.json 的导航项目。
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

1. **归入正确空间。** 服务空间收应用入口和确实需要复制的连接地址。分享空间收报告、资料和分享网页。发现监听端口时先确认用途，清理现有条目前核对目标及删除授权。新增内容使用用户给定地址，日期未知留空。
2. **查重并准备分类。** 用完整 URL 查重，保留原始查询参数和锚点。编辑保留条目 ID、自定义字段和其他记录。优先复用分类，分类主题在 `instance.json` 配置。分享分类顺序在 `shares.json` 维护。
3. **用 CLI 同步。** 实例提供 CLI 且启用本机文件写入时，优先用 `list` 或 `show` 查询项目文件，用 `status` 对照浏览器收藏，再做增删改。CLI 优先在已打开的 Portal 标签页后台执行，必要时打开标签页。`inSync` 确认保存结果，`browserTab` 显示是否复用。删除空分享分类用 `shares delete-category "分类名"`，随后核对分类消失、条目数一致。
4. **处理差异或旧实例。** 保存冲突或回传超时先用 `status` 核对。网页直存模式也会检查文件版本。只有浏览器存储的旧实例按 ID 和 URL 核对文件与收藏，保留浏览器删除、自定义字段和无关条目。确认合并范围后再导入，无法判断冲突时保留双方版本。遵守实例的备份路径约定，保持服务与分享独立，保留现有存储键和配置版本。

服务与分享分别备份。完整恢复还需要 `instance.json`、`artwork.json` 以及使用中的可选素材和配图映射。

## 3. 维护卡片素材

- **网页服务图标。** CLI 新增网页服务会尝试站点自己的 favicon，将可用图标缓存为实例内的 PNG。获取或显示失败沿用默认图标，已配置的品牌图标优先。纯连接地址沿用现有复制动作、用途标签与类型图标。
- **卡片配图。** 新分享准备独立稳定 artwork 键与 SVG 兜底。选择或更新底图前读 [选图流程](references/card-visual-curation.md)，按原生内容、概念封面、SVG 的顺序选用，保留用户认可的素材。新增单张卡片沿用全站密度、配色和裁切规则；纯文字改动保留原图。
- **实例边界。** 卡片图片和 favicon 保存在实例 `assets/`。原生卡片配图在 `card-media.json` 中按空间和完整 URL 关联。完整尺寸、裁切、显色及失败回退规则查 [SHARE_CARD_STYLE.md](../../SHARE_CARD_STYLE.md)。

## 4. 管理本地入口

- **手动启动。** 复用同实例的本地服务。需要启动时选可用端口，通过项目的 `portal_server.py` 仅监听本机。旧启动方式迁移按实例规则验证。
- **macOS 自启动。** 用户明确要求时按实例启动文档安装或卸载。安装前查端口占用，搬迁目录前处理原启动项，换端口前备份该来源的浏览器收藏。
- **Chrome Site Search。** 为实际 Portal 地址配置 Name、Shortcut 和带 `?q=%s` 的 URL，快捷字可用 `go`。说明 `go → Tab → 关键词 → Enter`、唯一结果的可取消倒计时及连接地址的复制动作。只有用户要求代设置时才改浏览器配置，验收以地址栏实际触发为准。

## 5. 验证与交付

- 条目修改后核对目标 URL、分类、搜索、保存及刷新。配图或图标变动实看桌面、手机的深浅主题及缺图回退。
- 按改动运行相应测试。配置用 `node --test config.test.cjs`，CLI 用 `python3 -B portal_cli.test.py`，服务和自启动用 `python3 -B server.test.py` 与 `python3 -B autostart.test.py`，服务图标用 `node --test service-presentation.test.cjs`。公版按仓库规则运行发布隐私检查。
- 说明实例、改动文件、文件与收藏的同步状态，以及实际完成的验收。无法验证浏览器时明确标记。框架本地提交、实例同步与发布分别报告。
