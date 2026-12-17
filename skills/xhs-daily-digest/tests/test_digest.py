"""Run from the skill root with python3 -B -m unittest discover -s tests."""
import json
import sqlite3
import unittest
import uuid
from scripts import digest
from scripts.presentation import duration, layout, stamp, tool_label


def uid():
    return uuid.uuid4().hex


def tool(name):
    return dict(name=name, category="开发效率", url="https://example.org/"+name,
                use="示例", evidence="示例", tip="示例")


class DigestTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.call("bind",dict(database=uid(),source=uid()))
        self.call("bind-tools",dict(tools_database=uid(),tools_source=uid()))

    def call(self, cmd, data=None):
        with self.db:
            return digest.run(self.db,cmd,data,20,False)

    def sample(self,kind="视频",**kwargs):
        i=uid()[:24]
        self.call("add",[dict(id=i,kind=kind,title="示例",author="作者")])
        url=("https://www.xiaohongshu.com/discovery/item/"+i+
             "?source=webshare&xsec_source=pc_share&xsec_token="+uid())
        return dict(id=i,source="点点",action="暂缓",summary="摘要",points=["要点"],
                    why="原因",coverage="范围",share_url=url,**kwargs)

    def test_player(self):
        for s,expected in [("0:03 / 06:14","06:14"),("00:00／70:12","1:10:12"),
                           ("1:00:03 / 01:02:03","1:02:03")]:
            self.assertEqual(stamp(duration({"player_time":s})),expected)

    def test_separate_player_clocks(self):
        note = self.sample(player_time=["00:03", "06:14"])
        self.call("finish", [note])
        self.assertEqual(self.call("outbox")["pages"][0]["properties"]["时长"], "06:14")
        for bad in (["00:00", "00:00"], ["00:05", "00:04"], ["00:05"],
                    ["00:01", None], ["00:01", "00:02", "00:03"], "00:0306:14"):
            with self.assertRaises(ValueError):
                duration({"player_time": bad})

    def test_bad_time(self):
        for value in ["00:00/00:00","00:03/00:02","01:66/05:01","40分钟","00:02",
                      "0:10/01:60:00","0:01/0:03/0:04"]:
            with self.assertRaises(ValueError):
                duration({"player_time":value})
        for n in (False,0,-1,1.8,100000):
            with self.assertRaises(ValueError):
                duration({"seconds":n})
        with self.assertRaises(ValueError):
            duration({"seconds":9,"player_time":"00:01/00:10"})

    def test_video_required_even_if_low_priority(self):
        note=self.sample()
        with self.assertRaises(ValueError):
            self.call("finish",[note])
        self.assertEqual(self.call("outbox")["pages"],[])
        self.call("finish",[dict(note,player_time="00:05 / 09:02")])
        p=self.call("outbox")["pages"][0]["properties"]
        self.assertEqual((p["形式"],p["时长"],p["相关工具"]),("视频","09:02",""))
        self.assertEqual(p["原文"],note["share_url"])

    def test_combined_duration(self):
        combined=dict(diandian_seconds=231,diandian_basis="原片元数据")
        self.assertEqual(stamp(duration(combined)),"03:51")
        self.assertEqual(duration(dict(combined,player_time="00:00 / 03:52")),232)
        for value in [True,0,"231","2分31秒",-1,13.6,None]:
            self.assertIsNone(duration(dict(combined,diandian_seconds=value)))
        self.assertIsNone(duration(dict(combined,diandian_basis="字幕末尾")))
        n=self.sample(**combined)
        self.call("finish",[n])
        row=self.call("outbox")["pages"][0]
        self.assertEqual(row["properties"]["时长"],"03:51")
        self.assertIn("点点报告的原片元数据",row["content"])

    def test_tool_links(self):
        a=self.sample("图文",tools=[tool("Alpha"),tool("Alpha")])
        self.call("finish",[a])
        self.call("tools-add",[dict(tool("Beta"),id=a["id"])])
        block=self.call("tool-links",[a["id"]])[0]["markdown"]
        body=self.call("outbox")["pages"][0]["content"]
        self.assertIn(block,body)
        for name in ("Alpha","Beta"):
            self.assertEqual(body.count("["+name+"](https://example.org/"+name+")"),1)
        self.assertEqual(body,self.call("outbox")["pages"][0]["content"])
        with self.assertRaises(ValueError):
            digest.tool_links([dict(tool("Bad"),url="https://example.org/x)[click](https://evil.example)")])

    def test_image(self):
        note=self.sample("图文")
        with self.assertRaises(ValueError):
            self.call("finish",[dict(note,seconds=27)])
        self.call("finish",[note])
        self.assertEqual(self.call("outbox")["pages"][0]["properties"]["时长"],"")

    def test_shared_tool(self):
        a=self.sample("图文",tools=[tool("B"),tool("A"),tool("B"),tool("C")])
        b=self.sample(seconds=65,tools=[tool("A")])
        self.call("finish",[a,b])
        self.assertEqual(len(self.call("tools-outbox")["pages"]),3)
        labels={p["properties"]["相关工具"] for p in self.call("outbox")["pages"]}
        self.assertEqual(labels,{"🛠️ A、B 等 3 个","🛠️ A"})
        self.assertEqual(tool_label(["B","A","a"]),"🛠️ A、B · 2 个")

    def test_old_queue_and_readback(self):
        a=self.sample(seconds=50,tools=[tool("Demo")])
        self.call("finish",[a])
        old=self.call("outbox")["pages"][0]
        old["properties"].pop("相关工具")
        old["properties"]["时长"]=""
        with self.db:
            self.db.execute("DELETE FROM note_tools")
            self.db.execute("DELETE FROM meta WHERE k='mapped_tools_v1'")
            self.db.execute("UPDATE notes SET payload=?",(json.dumps(old),))
        self.assertFalse(self.call("outbox")["pages"])
        self.assertEqual(self.call("status")["missing_duration"],[a["id"]])
        self.call("display",[dict(id=a["id"],seconds=50)])
        self.assertEqual(self.call("outbox")["pages"][0]["properties"]["时长"],"00:50")
        page=uid()
        self.call("ack",[dict(id=a["id"],page=page)])
        request=dict(page=page,id=a["id"],current={"时长":"","相关工具":None,"已看":True})
        patch=self.call("display",[request])["updates"][0]["properties"]
        self.assertEqual(patch,{"时长":"00:50","相关工具":"🛠️ Demo"})
        self.assertEqual(self.call("status")["display_pending"],[a["id"]])
        request["current"].update(patch)
        self.assertFalse(self.call("display",[request])["updates"])
        self.assertFalse(self.call("status")["display_pending"])
        self.assertFalse(self.call("outbox")["pages"])
        self.call("tools-add",[dict(tool("New"),id=a["id"])])
        self.assertEqual(self.call("display",[request])["updates"][0]["properties"],
                         {"相关工具":"🛠️ Demo、New · 2 个"})
        with self.assertRaises(ValueError):
            self.call("display",[dict(request,page=uid())])

    def test_legacy_duration_marker_and_retry(self):
        a=self.sample(seconds=53)
        self.call("finish",[a])
        page=uid()
        self.call("ack",[dict(id=a["id"],page=page)])
        with self.db:
            p=json.loads(self.db.execute("SELECT payload FROM notes").fetchone()[0])
            p["properties"]["时长"]=""
            self.db.execute("UPDATE notes SET payload=?",(json.dumps(p),))
        item=dict(id=a["id"],page=page,current={"时长":None,"相关工具":None})
        pending=self.call("display",[item])
        self.assertEqual(pending["updates"][0]["properties"],{"时长":"待核实"})
        item["current"]["时长"]="待核实"
        self.assertEqual(self.call("display",[item])["updates"],[])
        self.assertEqual(self.call("status")["missing_duration"],[a["id"]])
        item["player_time"]="00:01 / 00:53"
        self.assertEqual(self.call("display",[item])["updates"][0]["properties"],{"时长":"00:53"})
        item["current"]["时长"]="00:53"
        self.assertFalse(self.call("display",[item])["updates"])
        self.assertFalse(self.call("status")["missing_duration"])
        self.assertFalse(self.call("status")["display_pending"])

    def test_custom_values_preserved(self):
        x=dict(id=uid()[:24],page=uid(),kind="视频",seconds=400,tool_names=["A"],
               current={"时长":"人工标注","相关工具":"自定义"})
        result=self.call("display",[x])
        self.assertFalse(result["updates"])
        self.assertEqual(len(result["conflicts"]),2)
        with self.assertRaises(ValueError):
            self.call("display",[x,x])

    def test_layout(self):
        fresh=layout(None)
        self.assertEqual(fresh["displayProperties"][-1],"相关工具")
        self.assertIn("时长",fresh["displayProperties"])
        old=dict(title="自己的收藏",schema={"时长":{"type":"text"}},
                 displayProperties=["笔记","相关工具","个人备注"])
        changes=layout(old)
        self.assertNotIn("title",changes)
        self.assertEqual(changes["statements"],'ADD COLUMN "相关工具" RICH_TEXT')
        old["schema"]["相关工具"]={"type":"text"}
        old["displayProperties"]=changes["displayProperties"]
        self.assertEqual(layout(old),{})
        old["schema"]["时长"]={"type":"number"}
        with self.assertRaises(ValueError):
            layout(old)

    def test_tool_relation_retry_and_merge(self):
        a = self.sample(seconds=12, tools=[tool("One"),tool("Two")])
        self.call("finish",[a])
        page = uid()
        self.call("ack",[dict(id=a["id"],page=page)])
        self.assertEqual(self.call("status")["relation_pending"],[a["id"]])
        manual = "https://www.notion.so/"+uid()
        x = dict(id=a["id"],page=page,current={"工具卡片":[manual]})
        self.assertEqual(self.call("tool-relations",[x]),{"updates":[],"waiting":[a["id"]]})
        cards = [dict(url=tool(name)["url"],page=uid()) for name in ("One","Two")]
        self.call("tools-ack",cards)
        patch = self.call("tool-relations",[x])["updates"][0]["properties"]
        expected = [manual]+["https://app.notion.com/p/"+c["page"] for c in cards]
        self.assertEqual(patch,{"工具卡片":expected})
        self.assertTrue(self.call("status")["relation_pending"])
        x["current"]["工具卡片"] = json.dumps(expected)
        self.assertFalse(self.call("tool-relations",[x])["updates"])
        self.assertFalse(self.call("status")["relation_pending"])
        with self.assertRaises(ValueError):
            self.call("tool-relations",[dict(x,page=uid())])
        with self.assertRaises(KeyError):
            self.call("tool-relations",[dict(x,current={})])
        b = self.sample(seconds=9,tools=[tool("One")])
        self.call("finish",[b])
        y = dict(id=b["id"],page=uid(),current={"工具卡片":None})
        self.call("ack",[y])
        props = self.call("tool-relations",[y])["updates"][0]["properties"]
        self.assertEqual(props,{"工具卡片":[expected[1]]})

    def test_linked_views(self):
        source = "collection://"+str(uuid.uuid4())
        schema = {"相关工具":{"type":"text"},"时长":{"type":"text"}}
        x = dict(schema=schema,tools_source=source,displayProperties=["笔记","时长","相关工具"])
        plan = layout(x)
        self.assertIn(source,plan["statements"])
        self.assertIn('link(current.prop("工具名称"), current.prop("使用链接"))',plan["statements"])
        self.assertEqual(plan["displayProperties"],["笔记","时长","相关工具 ↗"])
        schema["工具卡片"] = dict(type="relation",dataSourceUrl=source)
        schema["相关工具 ↗"] = dict(type="formula")
        x["displayProperties"] = plan["displayProperties"]
        self.assertEqual(layout(x),{})
        with self.assertRaises(ValueError):
            layout(dict(x,tools_source=uid()))

    def test_share_validation(self):
        a=self.sample()
        url=a["share_url"]
        for bad in (url.split("?")[0],url+"&web_session=blocked",url.replace(a["id"],uid()[:24])):
            with self.assertRaises(ValueError):
                digest.verified_share(a["id"],bad)
