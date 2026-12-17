# 增量记录、评分和 Notion

在当前技能目录调用 `python3 scripts/digest.py 命令 --account 本人主页24位ID`。写操作由标准输入接收 JSON，使用安全序列化或带单引号的 heredoc，不拼接网页文字到命令。读操作返回 JSON。本地状态按账号隔离。macOS 默认保存在 ~/Library/Application Support/xhs-daily-digest，Linux 使用 XDG_STATE_HOME 或 ~/.local/state 下的 xhs-daily-digest，Windows 使用 LOCALAPPDATA 下的同名目录。缓存含私人笔记和分享链接，禁止提交到仓库。测试设置 XHS_DIGEST_HOME 为独立临时目录。每次只运行一个同步流程，不并发处理同一账号。

## 一次运行

- `status` 返回 priority_slots（今天剩余的优先看名额）、database、source、anchors、counts、queue。已绑定时直接复用。身份不确定时不要新建库或把不同账号混在一起。
- 若已用实测条目开通同步，用户只想要从现在起的新增，用 `baseline` 输入当前最新 1 至 5 个笔记 ID 的 JSON 字符串数组，只记边界、不导入旧笔记。仅限首次没有 anchors 时使用。已有 anchors 时直接执行 scan。
- `scan --limit 5` 输入从新到旧的卡片数组，例如下方第一行。第一次仅接收最近 5 条，可调整。以后读取到上一批 anchors 中的多个已知 ID，尽可能覆盖全部仍在的锚点，再提交累计数组。若返回 need_more，继续向下收集再重交，未覆盖边界不移动进度。只有确实到末页且旧锚点均已取消收藏时才可用 --at-end。若返回 boundary_lost，仅重建边界，不会导入历史。告知本次无法判定哪些是新增，按用户指定的范围用 add 补录。首次采集的历史范围之外不要自动回填。`add` 同格式，适合指定单条、补录或试跑，不动扫描进度。重复不会重新入队。
- 重新执行 `status --limit 5`，优先处理未分析的记录，有剩余时分批继续。分析前若本机状态不完整或重建过，先查远端已有 ID。失败用 `defer`，下次可重试，同一轮不重复尝试相同故障。根据 priority_slots 分配「优先看」，同一整理日最多 3 条，超限时整批不提交。每条都要从小红书复制并实测官方分享链接，原样放入 share_url。示例中的分享链接仅示意格式，不能直接提交。成功用 `finish`，写入待同步区。使用默认模板时 finish 可给 topic（模型与智能体、论文与求职、内容创作、效率与副业、休闲生活之一），由脚本写入主题与形式。视频给 player_time、实测 seconds 或点点同次回复的 diandian_seconds 与 diandian_basis（见 display.md），图文均省略。clips 可省略。工具请见 tools.md。片段用实测的递增整数秒，proof 仅允许画面、字幕、音频。source 可填点点、视觉、点点＋视觉、正文（仅图文）。看不清内容用 defer。

以下各行是独立的输入格式示例，依次用于 scan 或 add、finish、defer、ack，不提交示例数据。

```jsonl
[{"id":"示例笔记ID","title":"视频标题","author":"作者","kind":"视频"}]
[{"id":"示例笔记ID","share_url":"实际验证通过的完整笔记分享链接","seconds":360,"source":"点点＋视觉","action":"选段看","why":"想学实际操作可以直接看演示。","summary":"作者对照了两种操作方法。","points":["第二种方法省去手动录入。"],"clips":[{"at":120,"proof":"画面","text":"演示导入界面。"}],"coverage":"点点总结并抽查操作画面，未核对完整音轨。"}]
[{"id":"示例笔记ID","reason":"点点只复述标题，网页没有可读字幕。"}]
[{"id":"示例笔记ID","page":"示例页面UUID"}]
```

## Notion 同步

1. 先 fetch 已绑定的主库和工具库。没有绑定时，在指定位置查找「📕 小红书收藏精选」或旧名「小红书收藏精选」。新建或修复缺失视图时按 [首次建库](setup.md) 操作。按查询结果核实账号、授权范围和数据源，禁止用视图 ID 代替数据源 ID。已有视图和自定义属性不重建。
2. `outbox --limit 20` 生成可供 Notion create_pages 使用的 parent 和 pages。写入前按工具要求读取 notion://docs/notion-flavored-markdown-spec、fetch 数据库，确认绑定库和来源一致。主库的「实用工具」标签页指向不同数据源，主笔记请始终用绑定的主 source。使用 query_data_sources 按笔记ID参数化查询，例如 SELECT url,"笔记ID" FROM "collection://实际数据源UUID" WHERE "笔记ID" IN (?,?)。每个 ? 对应一个笔记 ID。已有行核实后用其页面 ID 确认，不重复创建，不重置已看和用户笔记。远端同 ID 多条、权限或结构异常时保留本地待写状态，报告原因。
3. 仅对缺少的行批量 create_pages，按返回的 properties.笔记ID 与页面 UUID 配对，逐项或批量 `ack`。超时或结果不明先查远端，禁止盲目重发。写入失败无需再次调用点点。最后确认 outbox 和 status，给出数据库和重点条目的真实链接。若连接不可用，保留 ready 并在对话交付结果。若用户仅要本地预览，不调用写入和 ack。

修复旧链接后运行 `refresh-links`，标准输入为笔记 ID 到已验证分享 URL 的 JSON 对象。只更新本地已有的主表与工具缓存，不移动扫描进度，不自动修改远端。
