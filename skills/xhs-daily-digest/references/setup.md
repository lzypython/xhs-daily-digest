# 首次建库与恢复视图

运行 `python3 -B scripts/digest.py template`。它只输出结构，不需要账号或网络。仅在用户要求写入 Notion 且目标明确时，由宿主使用 Notion 连接器执行下列操作。新库用私人位置或用户指定的位置。预览时仅展示计划。已绑定库先读取实际状态，不能把模板当作强制重置。

## 建库顺序

1. 核对有无可复用的主库和工具库。新建时按 `notes.title`、`notes.schema` 创建主数据库，按 `tools.title`、`tools.schema` 创建工具数据库。二者必须拥有不同的数据源。把 `notes.heading` 和 `notes.description` 设为主数据源名称和说明，保留数据库标题。只有一个标题位置时优先保留数据库名。
2. fetch 两个数据库和数据源。向 `scripts/digest.py bind --account 本人主页ID` 传入含 database、source 的对象，向 `bind-tools` 传入含 tools_database、tools_source 的对象。database 类字段用宿主数据库 UUID，source 类字段用真实 collection:// URI。首次创建中断时，先按标题、父页面和字段核对已建部分，只补缺失项。
3. 在主库上依次添加关联与公式。运行 `python3 -B scripts/digest.py layout`，传入主数据源 schema、默认表格视图 displayProperties、工具数据源 tools_source。对主数据源执行输出的第一条缺失 DDL，重新 fetch 后再运行，直至没有 statements。确认「工具卡片」指向工具源，读取「相关工具 ↗」的 codeUrl 并核对 `template.formula`。公式列只读。工具表必须有「工具名称」标题和「使用链接」网址。
4. 依次配置模板 views，三项的 database_id 均为主数据库 ID。source 为 notes 时 data_source_id 使用主数据源，为 tools 时用工具数据源。source 仅用于选择绑定，不传给连接器。新库的第一个默认表格视图用 update_view 改为「待看精选」，不要留下空白的第四个标签。其余缺失视图用 create_view，传 name、type、configure 和上述两个 ID。必须先建好公式再执行 SHOW。不要把「实用工具」当作笔记行或在主表重复导入工具卡。
5. fetch 主库，核对视图顺序、来源、展示列、宽度、筛选和排序。若宿主不支持跨库视图或公式，明确说明缺项并保留工具库、正文链接和可用的文本标记。不要把原始公式或 Markdown 存成普通文本。由 [工具归档](tools.md) 写入工具卡和关联，回读后再确认同步。

## 升级已有库

- 对已存在的视图只按 [展示规则](display.md) 增量补列。不要把完整 configure 反复写入既有视图，以免叠加筛选、改变用户排序或列宽。首次创建以外，发现同名不同来源、重复库或不同公式时保留原状，说明差异。
- 安装新版本只替换技能文件，保留本地状态。换机后优先找回绑定和已有页面，按笔记 ID、工具规范网址和实际关系去重。状态丢失且无法重建一篇笔记的完整工具集合时，保留已有关系。
- 临时测试必须使用虚构内容和独立的 XHS_DIGEST_HOME。不要在用户工作区创建测试库或写入演示记录。
