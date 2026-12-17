#!/usr/bin/env python3
"""Private, account-scoped inbox and Notion payload builder. No network access."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl

if __package__:
    from .presentation import stamp, duration, tool_label, layout
    from .notion_template import template
else:
    from presentation import stamp, duration, tool_label, layout
    from notion_template import template

SCORE = {"优先看": 4, "选段看": 3, "看摘要": 2, "暂缓": 1, "待补充": 0}
SOURCES = {"点点", "点点＋视觉", "视觉", "正文", "待补充"}
def state_home():
    if sys.platform=="darwin":
        root = Path.home()/"Library"/"Application Support"
    elif os.name=="nt":
        root = Path(os.environ.get("LOCALAPPDATA",Path.home()/"AppData"/"Local"))
    else:
        root = Path(os.environ.get("XDG_STATE_HOME",Path.home()/".local"/"state"))
    return Path(os.environ.get("XHS_DIGEST_HOME",root/"xhs-daily-digest")).expanduser()

HOME = state_home()
DAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()

def valid(test, msg):
    if not test:
        raise ValueError(msg)

def clean(s, limit=600):
    valid(isinstance(s, str) and 0 < len(s.strip()) <= limit, "缺少文本或长度超限")
    valid(not re.search(r"(?i)xsec_token|web_session=|https?://|xhslink\.com|[\x00-\x1f]",s), "拒绝未经清理的链接、凭据或控制字符")
    return s.strip()

def note_id(s):
    valid(isinstance(s,str) and re.fullmatch("[0-9a-f]{24}",s), "请提供24位小写十六进制笔记ID")
    return s

def dump(x):
    return json.dumps(x,ensure_ascii=False)

def md(t):
    return re.sub(r'([\\<>\[\]()*_`~$#|!@])', r'\\\1', t)

def verified_share(note, link):
    """Only Xiaohongshu's own copy-link output, after checking the opened note."""
    valid(isinstance(link,str) and 0<len(link)<=1900 and not re.search(r"[\s<>\\#]",link),
          "缺少已验证的小红书分享链接，先复制并实测")
    u=urlsplit(link)
    valid(u.scheme=="https" and u.netloc=="www.xiaohongshu.com" and
          u.path in ("/discovery/item/"+note_id(note),"/explore/"+note),
          "分享域名或笔记 ID 不匹配")
    pairs=parse_qsl(u.query, keep_blank_values=True)
    q=dict(pairs)
    valid(len(q)==len(pairs) and set(q)<={"source","xhsshare","xsec_token","xsec_source"}
          and q.get("xsec_source")=="pc_share" and q.get("source")=="webshare"
          and q.get("xhsshare","pc_web")=="pc_web"
          and re.fullmatch(r"[A-Za-z0-9_-]{12,512}={0,2}",q.get("xsec_token","")),
          "需要分享菜单生成的完整链接，不接受裸 ID、登录参数或收藏页内部链接")
    return link

def tool_url(value):
    url=value.strip()
    u=urlsplit(url)
    valid(u.scheme=="https" and u.hostname and "." in u.hostname and u.netloc==u.hostname
          and not u.query and not u.fragment and not any(c in url for c in "[]()") and not re.search(r"[\\\s<>]|xsec_token|web_session",url,re.I),
          "使用核实过的、无查询参数的 HTTPS 项目或产品地址")
    return url

def tool_links(tools):
    by_url={}
    for t in tools:
        name=clean(t["name"],120)
        url=tool_url(t["url"])
        key=url.rstrip("/")
        if urlsplit(url).hostname=="github.com":
            key=key.casefold()
        by_url.setdefault(key,f"[{md(name)}]({url})")
    return "🛠️ "+" · ".join(by_url.values()) if by_url else ""

def duration_coverage(data):
    if data.get("player_time") is not None or data.get("seconds") is not None:
        return ""
    if duration(data) is not None:
        return "时长取自点点报告的原片元数据，未单独核对播放器。"
    return ""

def analyze(item, a):
    source, action = a["source"], a["action"]
    valid(source in SOURCES and action in SCORE, "未知依据或观看建议")
    valid(source != "待补充" and action != "待补充", "缺乏证据请用 defer，保存以便重试")
    valid(item["kind"]!="视频" or source!="正文", "不能仅凭正文为视频评级")
    valid(item["kind"] in ("视频","图文"), "请先核实笔记形式")
    seconds=duration(a)
    valid((item["kind"]=="视频") == (seconds is not None),
          "视频须提供播放器读数、实测时长或点点原片元数据秒数。图文请勿传时长")
    points=a["points"]
    valid(isinstance(points,list) and 1<=len(points)<=6, "需要1至6个要点")
    body=["## 一句话总结",md(clean(a["summary"]))]
    links=tool_links(a.get("tools",[]))
    if links:
        body.append(links)
    body.append("## 关键内容")
    body.append("\n".join("- "+md(clean(p)) for p in points))
    clips=a.get("clips",[])
    valid(isinstance(clips,list) and len(clips)<=8, "时间点格式错误")
    if clips:
        valid(seconds and source in {"点点＋视觉","视觉"}, "时间点需有实测时长和媒体证据")
        last=-1
        lines=[]
        for c in clips:
            t=c["at"]
            label=stamp(t)
            valid(last<t<seconds and c["proof"] in {"画面","字幕","音频"}, "时间点越界、非递增或证据无效")
            lines.append(f'- **{label}**　{md(clean(c["text"]))}（{c["proof"]}）')
            last=t
        body.extend(["## 可直接回看的位置","\n".join(lines)])
    body.extend(["## 分析范围",md(clean(a["coverage"]))+duration_coverage(a)])
    props={"笔记":item["title"],"作者":item["author"],"笔记ID":item["id"],
           "原文":verified_share(item["id"],a.get("share_url")),
           "时长":stamp(seconds) if seconds else "", "观看建议":action, "优先级":SCORE[action],
           "推荐理由":clean(a["why"],240),"依据":source,"date:整理日期:start":DAY,
           "date:整理日期:is_datetime":0,"已看":"__NO__"}
    props["形式"]=item["kind"]
    props["相关工具"]=tool_label(clean(t["name"],120) for t in a.get("tools",[]))
    if a.get("topic"):
        valid(a["topic"] in ("模型与智能体","论文与求职","内容创作","效率与副业","休闲生活"),"未知主题")
        props["主题"]=a["topic"]
    return {"properties":props,"content":"\n\n".join(body)}

def tool_card(item, tool):
    name=clean(tool["name"],120)
    url=tool_url(tool["url"])
    u=urlsplit(url)
    cat=clean(tool["category"],30)
    props={"工具名称":name,"用途分类":cat,"作用":clean(tool["use"],250),"使用链接":url,
           "笔记ID":item["id"],"收藏原文":verified_share(item["id"],tool.get("share_url") or json.loads(item["payload"] or "{}").get("properties",{}).get("原文")),
           "来源说明":clean(tool["evidence"],240),"date:核验日期:start":DAY,
           "date:核验日期:is_datetime":0,"已试用":"__NO__"}
    content=tool_links([tool])+"\n\n## 使用建议\n\n"+md(clean(tool["tip"]))+"\n\n## 收藏出处\n\n"+md(item["title"])+" · "+md(item["author"])+"\n\n"+md(props["来源说明"])
    return (url.rstrip("/").casefold() if u.hostname=="github.com" else url.rstrip("/")),dump({"properties":props,"content":content})

def display_plan(db, data, names_for):
    """Reconcile a bounded selection. Never assume an omitted remote value is empty."""
    result={"updates":[],"missing_duration":[],"conflicts":[]}
    seen=set()
    valid(isinstance(data,list), "请提供笔记数组")
    for x in data:
        i=note_id(x["id"])
        valid(i not in seen,"笔记 ID 重复，先核对远端")
        seen.add(i)
        r=db.execute("SELECT * FROM notes WHERE id=?",(i,)).fetchone()
        page=uuid.UUID(x["page"]).hex if x.get("page") else None
        if r and r["page"]:
            valid(page==r["page"],"页面与本地记录不符")
        if not page:
            valid(r and r["state"]=="ready","仅未发出的旧记录可省略页面")
        kind=x.get("kind") or (r and r["kind"])
        valid(kind in ("视频","图文") and (not r or r["kind"]==kind),"核对笔记形式")
        p=json.loads(r["payload"]) if r and r["payload"] else None
        prev=p["properties"] if p else {}
        names=x.get("tool_names",names_for(i))
        valid(isinstance(names,list),"工具名须为数组")
        label=tool_label(names)
        seconds=duration(x)
        valid(kind=="视频" or seconds is None,"图文没有视频时长")
        want={"相关工具":label}
        if kind=="视频":
            want["时长"]=stamp(seconds) if seconds else prev.get("时长","")
            # Restore a verified existing Notion value when a legacy cache is blank.
            existing=(x.get("current") or {}).get("时长") or ""
            if not want["时长"] and isinstance(existing,str) and re.fullmatch(r"(?:\d{1,2}:)?\d{2}:[0-5]\d",existing):
                try:
                    want["时长"]=stamp(duration({"player_time":"00:00 / "+existing}))
                except ValueError:
                    pass
        if page:
            remote=x["current"]
            valid(all(k in remote for k in want),"请显式提供已读取的远端属性，空值用 null")
            changes={}
            last=db.execute("SELECT label FROM display_last WHERE note=?",(i,)).fetchone()
            if label and remote["相关工具"]==label and r:
                db.execute("INSERT OR REPLACE INTO display_last VALUES(?,?)",(i,label))
            for key,val in want.items():
                old=remote[key] or ""
                if key=="时长" and not val:
                    result["missing_duration"].append(i)
                    # The marker is remote-only. Keep the duration cache empty for retry.
                    if not old:
                        changes[key]="待核实"
                    continue
                if not val or old==val:
                    continue
                if not old or (key=="时长" and old=="待核实") or (key=="相关工具" and last and old==last["label"]):
                    # Only replace our own previously verified label.
                    changes[key]=val
                else:
                    result["conflicts"].append({"id":i,"field":key})
            if changes:
                if r:
                    db.execute("INSERT OR IGNORE INTO display_pending VALUES(?)",(i,))
                result["updates"].append({"page_id":page,"command":"update_properties","properties":changes})
            elif not any(c["id"]==i for c in result["conflicts"]):
                db.execute("DELETE FROM display_pending WHERE note=?",(i,))
        elif kind=="视频" and not want.get("时长"):
            result["missing_duration"].append(i)
        if p:
            # Cache verified measurements even when the connector is offline.
            # Sent rows remain sent. The remote projection is rechecked on retry.
            prev.update({k:v for k,v in want.items() if v})
            db.execute("UPDATE notes SET payload=? WHERE id=?",(dump(p),i))
    return result

def relation_plan(db, data):
    """Append confirmed cards only. A fresh remote read clears the retry flag."""
    result = {"updates": [], "waiting": []}
    seen = set()
    for x in data:
        i, page = note_id(x["id"]), uuid.UUID(x["page"]).hex
        valid(i not in seen and db.execute("SELECT 1 FROM notes WHERE id=? AND page=?", (i,page)).fetchone(),
              "笔记重复或关联的主表页面不匹配")
        seen.add(i)
        current = x["current"]["工具卡片"]
        if isinstance(current, str):
            current = json.loads(current)
        if current is None:
            current = []
        valid(isinstance(current, list), "请传入完整的工具卡片数组")
        have = set()
        for url in current:
            valid(isinstance(url,str) and re.fullmatch(
                r"https://(?:(?:www\.)?notion\.so/|app\.notion\.com/p/)[\da-fA-F-]+", url),
                "工具卡片地址异常，请重新读取")
            have.add(uuid.UUID(url.rsplit("/",1)[1]).hex)
        cards = [row[0] for row in db.execute(
            "SELECT t.page FROM note_tools n LEFT JOIN tools t ON t.link=n.link "
            "WHERE n.note=? ORDER BY n.rowid", (i,))]
        if not cards:
            continue
        if None in cards:
            result["waiting"].append(i)
        elif not set(cards).issubset(have):
            extended = current + ["https://app.notion.com/p/"+p for p in dict.fromkeys(cards) if p not in have]
            valid(len(extended)<=100, "关联数量超限，请保留原值并分开核对")
            result["updates"].append({"page_id":page, "command":"update_properties",
                                      "properties":{"工具卡片":extended}})
        else:
            db.execute("DELETE FROM relation_pending WHERE note=?", (i,))
            continue
        db.execute("INSERT OR IGNORE INTO relation_pending VALUES(?)", (i,))
    return result

def run(db, cmd, data, limit, at_end):
    db.row_factory=sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS notes(
          id TEXT PRIMARY KEY, title TEXT, author TEXT, kind TEXT, state TEXT,
          reason TEXT, payload TEXT, page TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS tools(link TEXT PRIMARY KEY, payload TEXT NOT NULL, page TEXT);
        CREATE TABLE IF NOT EXISTS display_pending(note TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS relation_pending(note TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS display_last(note TEXT PRIMARY KEY, label TEXT);
        CREATE TABLE IF NOT EXISTS note_tools(
          note TEXT, link TEXT, name TEXT, PRIMARY KEY(note,link));
        CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    db.execute("BEGIN IMMEDIATE")
    def get(k):
        row=db.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone()
        return row[0] if row else None
    def setval(k,v):
        db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)",(k,v))
    def lookup(i):
        row=db.execute("SELECT * FROM notes WHERE id=?",(note_id(i),)).fetchone()
        valid(row is not None,"未找到笔记")
        return row
    def top_count():
        return sum(1 for row in db.execute("SELECT payload FROM notes WHERE payload IS NOT NULL")
                   for props in [json.loads(row[0])["properties"]]
                   if props["date:整理日期:start"]==DAY and props["观看建议"]=="优先看")
    def attach(r,tool):
        key,payload=tool_card(r,tool)
        db.execute("INSERT OR IGNORE INTO tools(link,payload) VALUES(?,?)",(key,payload))
        db.execute("INSERT OR REPLACE INTO note_tools VALUES(?,?,?)",
                   (r["id"],key,clean(tool["name"],120)))
        if r["page"]:
            db.execute("INSERT OR IGNORE INTO relation_pending VALUES(?)", (r["id"],))
    def render_links(i,p):
        rows=db.execute("SELECT n.name,t.payload FROM note_tools n JOIN tools t ON t.link=n.link WHERE n.note=? ORDER BY n.rowid",(i,))
        links=tool_links({"name":name,"url":json.loads(raw)["properties"]["使用链接"]} for name,raw in rows)
        if links and "## 关键内容" in p["content"]:
            before,after=p["content"].split("## 关键内容",1)
            before=before.rstrip().split("\n\n🛠️ [",1)[0]
            p["content"]=before+"\n\n"+links+"\n\n## 关键内容"+after
        return links
    def names_for(i):
        return [r[0] for r in db.execute("SELECT name FROM note_tools WHERE note=?",(i,))]
    if cmd in ("tools-add","display","finish","outbox","status","tool-relations","tool-links"):
        if not get("mapped_tools_v1"):
            for key,raw in db.execute("SELECT link,payload FROM tools").fetchall():
                props=json.loads(raw)["properties"]
                db.execute("INSERT OR IGNORE INTO note_tools VALUES(?,?,?)",
                           (props["笔记ID"],key,props["工具名称"]))
            setval("mapped_tools_v1","1")
        if not get("linked_cards_v1"):
            db.execute("INSERT OR IGNORE INTO relation_pending SELECT DISTINCT note FROM note_tools "
                       "JOIN notes ON notes.id=note_tools.note WHERE notes.page IS NOT NULL")
            setval("linked_cards_v1","1")
    if cmd=="bind":
        for k in ["database","source"]:
            value=uuid.UUID(data[k].removeprefix("collection://")).hex
            valid(get(k) in (None,value),"当前账号已绑定其他目标，不自动换库")
            setval(k,value)
    elif cmd=="bind-tools":
        for k in ["tools_database","tools_source"]:
            value=uuid.UUID(data[k].removeprefix("collection://")).hex
            valid(get(k) in (None,value) and value!=get("source") and
                  (k=="tools_database" or value!=get("database")),"请核对工具库绑定")
            setval(k,value)
    elif cmd=="tools-outbox":
        valid(get("tools_source"),"请先绑定实用工具数据源")
        rows=db.execute("SELECT payload FROM tools WHERE page IS NULL ORDER BY rowid LIMIT ?",(limit,))
        return {"parent":{"data_source_id":"collection://"+str(uuid.UUID(get("tools_source")))},
                "pages":[json.loads(x[0]) for x in rows]}
    elif cmd=="tools-ack":
        for x in data:
            url=x["url"].rstrip("/")
            key=url.casefold() if urlsplit(url).hostname=="github.com" else url
            page=uuid.UUID(x["page"]).hex
            valid(db.execute("UPDATE tools SET page=? WHERE link=? AND (page IS NULL OR page=?)",
                             (page,key,page)).rowcount==1,"工具链接未入队或页面不匹配")
        return {"confirmed":len(data)}
    elif cmd=="tools-add":
        for x in data:
            row=lookup(x["id"])
            attach(row,x)
            if row["payload"]:
                p=json.loads(row["payload"])
                p["properties"]["相关工具"]=tool_label(names_for(row["id"]))
                render_links(row["id"],p)
                db.execute("UPDATE notes SET payload=? WHERE id=?",(dump(p),row["id"]))
                if row["page"]:
                    db.execute("INSERT OR IGNORE INTO display_pending VALUES(?)",(row["id"],))
    elif cmd=="tool-relations":
        valid(get("tools_source"), "请先绑定工具数据源")
        return relation_plan(db, data)
    elif cmd=="tool-links":
        return [{"id":r["id"],"page":r["page"],"markdown":render_links(r["id"],{"content":""})}
                for r in (lookup(i) for i in data)]
    elif cmd=="display":
        # A scoped preview of changes for already imported notes. Only two fields
        # may be patched. No remote writes, no replay of an old Notion payload.
        return display_plan(db,data,names_for)
    elif cmd=="identify":
        for x in data:
            r=lookup(x["id"])
            valid(r["state"] in ("pending","retry") and x["kind"] in ("图文","视频"),"仅可校正待处理的笔记类型")
            db.execute("UPDATE notes SET kind=? WHERE id=?",(x["kind"],r["id"]))
    elif cmd=="refresh-links":
        # Remote writes are verified separately. This only refreshes the local mirror.
        updated={"notes":0,"tools":0}
        for i,link in data.items():
            r=lookup(i)
            verified_share(i,link)
            if r["payload"]:
                p=json.loads(r["payload"])
                p["properties"]["原文"]=link
                db.execute("UPDATE notes SET payload=? WHERE id=?",(dump(p),i))
                updated["notes"]+=1
        for r in db.execute("SELECT link,payload FROM tools").fetchall():
            p=json.loads(r["payload"])
            i=p["properties"]["笔记ID"]
            if i in data:
                p["properties"]["收藏原文"]=data[i]
                db.execute("UPDATE tools SET payload=? WHERE link=?",(dump(p),r["link"]))
                updated["tools"]+=1
        return updated
    elif cmd=="baseline":
        valid(not get("anchors"),"已有日常同步进度，不允许覆盖")
        valid(isinstance(data,list) and 1<=len(data)<=5,"仅初始化最近1至5条ID")
        setval("anchors",dump(list(dict.fromkeys(note_id(x) for x in data))))
    elif cmd in ("scan","add"):
        valid(isinstance(data,list) and data, "请确认已加载收藏，空结果不会更新进度")
        batch={}
        for x in data:
            i=note_id(x["id"])
            valid(x["kind"] in ("视频","图文","未知"),"未知笔记类型")
            batch.setdefault(i,(i,clean(x["title"],250),clean(x.get("author") or "未知",120),x["kind"]))
        keys=list(batch)
        if cmd=="scan":
            prev=json.loads(get("anchors") or "[]")
            matched=[keys.index(i) for i in prev if i in batch]
            if prev and not matched and at_end:
                setval("anchors",dump(keys[:5]))
                return {"added":[], "count":0, "boundary_lost":True,
                        "message":"旧边界已消失，未导入任何历史记录。已用当前前五条重建边界，告知用户本次新增范围无法确认，可用 add 补录。"}
            if prev and not matched:
                return {"need_more":True,"message":"本页未遇到上次的收藏，请向下继续并提交合并后的列表。未更新进度。"}
            take=(max(matched)+1 if matched else len(keys)) if prev else min(limit,len(keys))
            setval("anchors", dump(keys[:min(take,5)]))
            keys=[i for i in keys[:take] if i not in prev]
        added=[]
        for i in keys:
            q=db.execute("INSERT OR IGNORE INTO notes(id,title,author,kind,state) VALUES(?,?,?,?,'pending')",batch[i])
            if q.rowcount: added.append(i)
        return {"added":added, "count":len(added),"anchors":json.loads(get("anchors") or "[]")}
    elif cmd in ("finish","defer","ack"):
        changes=[]
        for x in data:
            r=lookup(x["id"])
            i=r["id"]
            if cmd=="ack":
                page=uuid.UUID(x["page"]).hex
                valid(r["state"]=="ready" or r["page"]==page, "仅已生成的记录可确认写入")
                db.execute("UPDATE notes SET state='sent',page=? WHERE id=?",(page,i))
                if names_for(i):
                    db.execute("INSERT OR IGNORE INTO relation_pending VALUES(?)",(i,))
            else:
                valid(r["state"] in ("pending","retry"),"已有结果，请勿覆盖")
                if cmd=="defer":
                    db.execute("UPDATE notes SET state='retry',reason=? WHERE id=?",(clean(x["reason"],250),i))
                else:
                    p=analyze(r,x)
                    for tool in x.get("tools",[]):
                        attach(r,dict(tool,share_url=x.get("share_url")))
                    p["properties"]["相关工具"]=tool_label(names_for(i))
                    if x["action"]=="优先看":
                        valid(top_count()<3, "今天的优先看最多3条，请为其余笔记选择另一档建议")
                    db.execute("UPDATE notes SET state='ready',payload=?,reason=NULL WHERE id=?",(dump(p),i))
            changes.append(i)
        return {"updated":changes}
    elif cmd=="outbox":
        rows=db.execute("SELECT id,kind,payload FROM notes WHERE state='ready' ORDER BY rowid")
        pages=[]
        for i,kind,raw in rows:
            p=json.loads(raw)
            if kind=="视频" and not p["properties"].get("时长"):
                continue
            p["properties"].update({"形式":kind,"相关工具":tool_label(names_for(i))})
            render_links(i,p)
            pages.append(p)
            if len(pages)>=limit:
                break
        return {"parent":{"data_source_id":"collection://"+str(uuid.UUID(get("source")))} if get("source") else None,
                "pages":sorted(pages,key=lambda p:-p["properties"]["优先级"])}
    return {"tools_database":get("tools_database"),"tools_source":get("tools_source"),
            "relation_pending":[r[0] for r in db.execute("SELECT note FROM relation_pending ORDER BY rowid LIMIT ?",(limit,))],
            "display_pending":[r[0] for r in db.execute("SELECT note FROM display_pending ORDER BY rowid LIMIT ?",(limit,))],
            "missing_duration":[r[0] for r in db.execute("SELECT id,payload FROM notes WHERE kind='视频' AND payload IS NOT NULL")
                                if not json.loads(r[1])["properties"].get("时长")][:limit],
            "tools_pending":db.execute("SELECT COUNT(*) FROM tools WHERE page IS NULL").fetchone()[0],
            "priority_slots":max(0,3-top_count()),"database":get("database"),"source":get("source"),"anchors":json.loads(get("anchors") or "[]"),
            "counts":dict(db.execute("SELECT state,count(*) FROM notes GROUP BY state")),
            "queue":[dict(x) for x in db.execute("SELECT id,title,author,kind,state,reason FROM notes WHERE state IN ('pending','retry') ORDER BY state,rowid LIMIT ?",(limit,))]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("cmd",choices="bind status baseline scan add finish defer outbox ack bind-tools tools-add tools-ack tools-outbox refresh-links display identify layout template tool-links tool-relations".split())
    p.add_argument("--account",help="当前小红书个人主页标识")
    p.add_argument("--limit",type=int,default=5)
    p.add_argument("--at-end",action="store_true",help="已确认浏览到收藏末尾")
    a=p.parse_args()
    valid(1<=a.limit<=200,"limit 范围 1 至 200")
    if a.cmd=="template":
        print(json.dumps(template(), ensure_ascii=False, indent=2))
        return
    if a.cmd=="layout":
        print(dump(layout(json.load(sys.stdin))))
        return
    account=note_id(a.account)
    os.umask(0o077)
    if HOME.resolve().is_relative_to(Path(__file__).resolve().parent.parent):
        raise ValueError("本地收藏缓存须放在可分享的技能目录之外")
    HOME.mkdir(parents=True,exist_ok=True,mode=0o700)
    file=HOME/(hashlib.sha256(account.encode()).hexdigest()[:20]+".sqlite3")
    data=None if a.cmd in ("outbox","tools-outbox","status") else json.load(sys.stdin)
    with sqlite3.connect(file,timeout=8) as db:
        result=run(db,a.cmd,data,a.limit,a.at_end)
    print(dump(result))

if __name__=="__main__":
    try:
        main()
    except (ValueError,KeyError,TypeError,sqlite3.Error,AttributeError) as exc:
        sys.exit("未提交改动："+str(exc))
