"""Pure Notion defaults, player parsing and conservative per-row patches."""
import re
import uuid

TITLE = "📕 小红书收藏精选"
HEADING = "✨ 收藏清单"
DESCRIPTION = ("🎬 按观看建议和时长挑一条。打开笔记，查看要点、已核实的时间点和分析范围。"
               "　🛠️ 点击行尾或笔记里的工具名直达官网或项目页。　✅ 看完勾选「已看」。")
TOOL_FORMULA = 'if(empty(prop("工具卡片")), prop("相关工具"), "🛠️ " + prop("工具卡片").map(if(empty(current.prop("使用链接")), current.prop("工具名称"), link(current.prop("工具名称"), current.prop("使用链接")))).join(" · "))'
OLD_TITLE = "小红书收藏精选"
OLD_DESCRIPTION = "按观看建议挑选视频。打开笔记查看关键内容、已核实的时间点和分析范围。看完后勾选「已看」。"
COLUMNS = ["笔记","观看建议","推荐理由","主题","形式","已看","时长","原文","整理日期","相关工具"]
CLOCK = r"(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)"


def stamp(n):
    if type(n) is not int or not 0 <= n <= 86400:
        raise ValueError("时长或画面位置需用整数秒表示")
    return "%d:%02d:%02d" % (n//3600,n//60%60,n%60) if n>=3600 else "%02d:%02d" % divmod(n,60)


def clock_seconds(value):
    match = re.fullmatch(CLOCK, value.strip())
    if not match:
        raise ValueError("请提供播放器显示的分秒或时分秒")
    h, m, s = match.groups()
    if h is not None and int(m) >= 60:
        raise ValueError("分钟超出范围")
    return int(h or 0)*3600 + int(m)*60 + int(s)


def duration(data):
    seconds = data.get("seconds")
    if "player_time" in data:
        # The active player's accessible controls may expose two separate clocks.
        parts = data["player_time"]
        if isinstance(parts, str):
            parts = parts.replace("／", "/").split("/")
        if (not isinstance(parts, list) or len(parts) != 2
                or not all(isinstance(t, str) for t in parts)
                or (seconds is not None and type(seconds) is not int)):
            raise ValueError("请提供播放器的当前位置和总时长，使用斜线分隔或两个独立字段")
        current, total = parts
        value = clock_seconds(total)
        if clock_seconds(current) > value or (seconds is not None and seconds != value):
            raise ValueError("播放器读数不一致，请重新核对")
        seconds = value
    if seconds is not None:
        stamp(seconds)
        if seconds == 0:
            raise ValueError("播放器尚未加载有效时长")
    if seconds is None and data.get("diandian_seconds") is not None:
        # Raw integer from the same content answer, never a generated mm:ss string.
        raw = data["diandian_seconds"]
        if data.get("diandian_basis")=="原片元数据" and type(raw) is int and 0 < raw <= 86400:
            seconds = raw
    return seconds


def tool_label(names):
    unique = {}
    for name in names:
        name = name.strip()
        if not name or len(name)>120 or re.search(r"(?i)xsec_token|web_session=|https?://|xhslink\.com|[\x00-\x1f]",name):
            raise ValueError("工具名无效")
        unique.setdefault(name.casefold(),name)
    ordered = [unique[k] for k in sorted(unique)]
    if not ordered:
        return ""
    if len(ordered)==1:
        return "🛠️ "+ordered[0]
    prefix = "、".join(ordered[:2])
    return "🛠️ "+prefix+(" 等 " if len(ordered)>2 else " · ")+str(len(ordered))+" 个"


def layout(current):
    """Absent input represents a fresh install. Never replace custom labels."""
    fresh = current is None
    if fresh:
        current = {"schema":{}, "displayProperties":COLUMNS}
    schema = current["schema"]
    columns = current["displayProperties"]
    if not isinstance(schema,dict) or not isinstance(columns,list) or not columns:
        raise ValueError("请先读取主表结构和待看精选的可见列")
    changes = {}
    for key, old, default in (("title",OLD_TITLE,TITLE),("heading",OLD_TITLE,HEADING),
                              ("description",OLD_DESCRIPTION,DESCRIPTION)):
        if fresh or current.get(key)==old or (key=="description" and current.get(key) in (
                DESCRIPTION.replace("行尾或笔记里的工具名","笔记里的工具名"),
                DESCRIPTION.replace("点击行尾或笔记里的工具名直达官网或项目页。","行尾标有工具名，可到「实用工具」找使用链接。"))):
            changes[key]=default
    for key in ("时长","相关工具"):
        if key in schema and schema[key].get("type") not in ("text","rich_text"):
            raise ValueError(key+" 不是文本属性，请先映射字段")
    ddl = ['ADD COLUMN "'+key+'" RICH_TEXT' for key in ("时长","相关工具") if key not in schema]
    linked = "相关工具 ↗" in schema
    if linked and schema["相关工具 ↗"].get("type")!="formula":
        raise ValueError("相关工具 ↗ 已被其他属性占用")
    if current.get("tools_source"):
        target = uuid.UUID(current["tools_source"].removeprefix("collection://"))
        rel = schema.get("工具卡片")
        if rel is None:
            if linked:
                raise ValueError("请核对现有公式与工具关联")
            ddl.append(f"""ADD COLUMN "工具卡片" RELATION('collection://{target}')""")
        elif (rel.get("type")!="relation" or
              uuid.UUID(rel.get("dataSourceUrl","").removeprefix("collection://"))!=target):
            raise ValueError("工具卡片未指向已绑定的工具库")
        if not linked:
            ddl.append(f"""ADD COLUMN "相关工具 ↗" FORMULA('{TOOL_FORMULA}')""")
        linked = True
    if ddl and not fresh:
        changes["statements"]="; ".join(ddl)
    visible = [x for x in columns if x not in ("相关工具","相关工具 ↗")]
    if "时长" not in visible:
        visible.insert(visible.index("观看建议")+1 if "观看建议" in visible else len(visible),"时长")
    visible.append("相关工具 ↗" if linked else "相关工具")
    if fresh or visible!=columns:
        changes["displayProperties"]=visible
    return changes
