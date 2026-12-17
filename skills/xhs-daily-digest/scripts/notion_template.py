"""Portable Notion schema and table view settings. Contains no workspace IDs."""

if __package__:
    from .presentation import TITLE, HEADING, DESCRIPTION, TOOL_FORMULA
else:
    from presentation import TITLE, HEADING, DESCRIPTION, TOOL_FORMULA


# Relations are added by layout after both data sources have been bound.
NOTES = {
    "笔记": "TITLE",
    "主题": "SELECT('模型与智能体':blue, '论文与求职':purple, '内容创作':pink, '效率与副业':orange, '休闲生活':green, '收藏回顾':gray)",
    "形式": "SELECT('视频':orange, '图文':blue, '汇总':gray)",
    "观看建议": "SELECT('优先看':green, '选段看':blue, '看摘要':yellow, '暂缓':gray, '待补充':orange)",
    "推荐理由": "RICH_TEXT", "时长": "RICH_TEXT", "已看": "CHECKBOX",
    "整理日期": "DATE", "原文": "URL",
    "依据": "SELECT('点点':purple, '点点＋视觉':green, '视觉':blue, '正文':gray, '待补充':orange)",
    "作者": "RICH_TEXT", "笔记ID": "RICH_TEXT", "优先级": "NUMBER", "相关工具": "RICH_TEXT",
}
TOOLS = {
    "工具名称": "TITLE", "作用": "RICH_TEXT", "使用链接": "URL",
    "用途分类": "SELECT('科研绘图':blue, '论文研究':purple, '开发效率':green, '视频剪辑':orange, '口播制作':pink, '日常效率':yellow)",
    "已试用": "CHECKBOX", "收藏原文": "URL", "笔记ID": "RICH_TEXT",
    "来源说明": "RICH_TEXT", "核验日期": "DATE",
}

WATCH = {"笔记":248, "观看建议":100, "推荐理由":330, "主题":118, "形式":75,
         "已看":66, "时长":80, "原文":200, "整理日期":200, "相关工具 ↗":320}
ALL = {"笔记":260, "主题":120, "形式":75, "观看建议":200, "推荐理由":330, "已看":114,
       "时长":200, "整理日期":200, "作者":200, "原文":200, "依据":200, "相关工具 ↗":320}
CATALOG = {"工具名称":195, "作用":300, "使用链接":215, "用途分类":112, "已试用":80, "收藏原文":170}
NOTE_SORT = '"整理日期" DESC, "优先级" DESC'


def ddl(fields):
    return "CREATE TABLE (" + ", ".join(f'"{k}" {v}' for k, v in fields.items()) + ")"


def view(name, source, columns, sort, filters=()):
    directives = [f"FILTER {expr}" for expr in filters]
    directives.extend(["SORT BY " + sort, "SHOW " + ", ".join(f'"{k}"' for k in columns),
                       "WIDTH " + ", ".join(f'"{k}" {v}' for k, v in columns.items())])
    return {"name":name, "source":source, "type":"table", "configure":"; ".join(directives)}


def template():
    return {
        "notes":{"title":TITLE, "heading":HEADING, "description":DESCRIPTION, "schema":ddl(NOTES)},
        "tools":{"title":"工具清单", "schema":ddl(TOOLS)},
        "formula":TOOL_FORMULA,
        "views":[
            view("待看精选", "notes", WATCH, NOTE_SORT,
                 ('"已看" != TRUE', '"笔记" != "实用工具"', '"观看建议" != "暂缓"')),
            view("全部收藏", "notes", ALL, NOTE_SORT, ('"笔记ID" IS NOT EMPTY',)),
            view("实用工具", "tools", CATALOG, '"用途分类" ASC, "工具名称" ASC'),
        ],
    }
