"""Exercise the public CLI with a temporary home and synthetic data only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

from scripts.notion_template import NOTES, TOOLS, template
from scripts.presentation import layout


def uid():
    return uuid.uuid4().hex


class FreshInstall(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "state"
        self.account = uid()[:24]

    def cli(self, op, data=None, account=None, public=False):
        args = [sys.executable, "-B", "scripts/digest.py", op]
        if not public:
            args += ["--account", account or self.account, "--limit", "20"]
        result = subprocess.run(args, cwd=Path(__file__).resolve().parents[1],
                                env=dict(os.environ, XHS_DIGEST_HOME=str(self.home)),
                                input=json.dumps(data), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_template_and_setup(self):
        plan = self.cli("template", public=True)
        self.assertFalse(self.home.exists())
        self.assertEqual(plan, template())
        self.assertEqual([v["name"] for v in plan["views"]], ["待看精选","全部收藏","实用工具"])
        self.assertEqual([v["source"] for v in plan["views"]], ["notes","notes","tools"])
        for view in plan["views"]:
            spec = view["configure"]
            parts = spec.split("SHOW ")[1].split("; WIDTH ")
            cols = json.loads("[" + parts[0] + "]")
            fields = set(TOOLS) if view["source"]=="tools" else set(NOTES) | {"相关工具 ↗"}
            self.assertTrue(set(cols) <= fields)
            self.assertEqual([v.split('"')[1] for v in parts[1].split(", ")], cols)
            if view["source"] == "notes":
                self.assertIn("时长", cols)
                self.assertEqual(cols[-1],"相关工具 ↗")
        self.assertIn('FILTER "已看" != TRUE', plan["views"][0]["configure"])
        self.assertIn('FILTER "观看建议" != "暂缓"', plan["views"][0]["configure"])
        self.assertIn('FILTER "笔记ID" IS NOT EMPTY', plan["views"][1]["configure"])
        target = "collection://" + str(uuid.uuid4())
        schema = {k:{"type":"text"} for k in ("时长","相关工具")}
        state = dict(schema=schema, tools_source=target, displayProperties=["笔记","时长","相关工具"])
        self.assertIn(target, layout(state)["statements"].split(";")[0])
        schema["工具卡片"] = dict(type="relation",dataSourceUrl=target)
        self.assertIn(plan["formula"],layout(state)["statements"])
        schema["相关工具 ↗"] = dict(type="formula")
        state["displayProperties"] = layout(state)["displayProperties"]
        self.assertEqual(layout(state),{})

    def test_twenty_notes_and_resume(self):
        main, tools = uid(), uid()
        self.cli("bind", dict(database=uid(),source=main))
        self.cli("bind-tools",dict(tools_database=uid(),tools_source=tools))
        batch = [dict(id=uid()[:24],title=f"示例{i}",author="示例作者",
                      kind="视频" if i%2==0 else "图文") for i in range(20)]
        self.assertEqual(self.cli("add",batch+batch)["count"],20)
        payloads = []
        for i, row in enumerate(batch):
            share = ("https://www.xiaohongshu.com/discovery/item/"+row["id"]+
                     "?source=webshare&xsec_source=pc_share&xsec_token="+uid())
            x = dict(id=row["id"],share_url=share,source="点点",action="看摘要",
                     summary="示例摘要",points=["示例要点"],why="示例理由",coverage="模拟结果")
            if i%2==0:
                x["player_time"] = ["00:03","05:30"]
            if i<6:
                x["tools"] = [dict(name=f"Demo-{i}-{j}",url=f"https://example.org/{i}/{j}",
                                   category="日常效率",use="示例用途",evidence="示例证据",tip="示例建议")
                              for j in range([1,1,5,1,1,8][i])]
            payloads.append(x)
        self.cli("finish",payloads)
        notes = self.cli("outbox")
        catalog = self.cli("tools-outbox")
        self.assertEqual(notes["parent"]["data_source_id"],"collection://"+str(uuid.UUID(main)))
        self.assertEqual(catalog["parent"]["data_source_id"],"collection://"+str(uuid.UUID(tools)))
        self.assertEqual(len(notes["pages"]),20)
        self.assertEqual(len(catalog["pages"]),17)
        self.assertEqual(sum(p["content"].count("](https://example.org/") for p in notes["pages"]),17)
        for p in notes["pages"]:
            r=p["properties"]
            self.assertEqual(r["时长"],"05:30" if r["形式"]=="视频" else "")
            self.assertTrue(set(r)-{"date:整理日期:start","date:整理日期:is_datetime"} <= set(NOTES))
        ack=[dict(id=r["id"],page=uid()) for r in batch]
        self.cli("ack",ack)
        self.assertEqual(len(self.cli("status")["relation_pending"]),6)
        self.cli("tools-ack",[dict(url=p["properties"]["使用链接"],page=uid()) for p in catalog["pages"]])
        remote=[dict(r,current={"工具卡片":None}) for r in ack]
        todo=self.cli("tool-relations",remote)
        self.assertFalse(todo["waiting"])
        updates={p["page_id"]:p["properties"] for p in todo["updates"]}
        self.assertEqual(len(updates),6)
        self.assertEqual(sum(len(r["工具卡片"]) for r in updates.values()),17)
        for r in remote:
            r["current"].update(updates.get(r["page"],{}))
        self.assertFalse(self.cli("tool-relations",remote)["updates"])
        self.assertFalse(self.cli("status")["relation_pending"])
        self.assertEqual(self.cli("add",batch)["count"],0)
        self.assertFalse(self.cli("outbox")["pages"])
        self.assertFalse(self.cli("tools-outbox")["pages"])
        other=self.cli("status",account=uid()[:24])
        self.assertFalse(other["counts"])
        self.assertIsNone(other["database"])

    def test_scan_does_not_skip_unloaded_page(self):
        def item():
            return dict(id=uid()[:24],kind="图文",title="示例")
        old, new = item(), item()
        self.cli("baseline",[old["id"]])
        self.assertTrue(self.cli("scan",[new])["need_more"])
        self.assertEqual(self.cli("status")["anchors"],[old["id"]])
        self.assertEqual(self.cli("scan",[new,old])["added"],[new["id"]])
        self.assertEqual(self.cli("scan",[new,old])["count"],0)

    def test_scheduled_sync_after_manual_import(self):
        def cards(n):
            return [dict(id=uid()[:24],kind="图文",title="示例") for _ in range(n)]
        old, new = cards(20), cards(8)
        self.cli("add", old)
        self.assertEqual(self.cli("status")["anchors"], [])
        self.cli("baseline", [r["id"] for r in old[:5]])
        self.assertTrue(self.cli("scan", new[:5])["need_more"])
        result = self.cli("scan", new + old[:5])
        self.assertEqual(result["added"], [r["id"] for r in new])
        self.assertEqual(self.cli("scan", new + old[:5])["added"], [])
        self.assertEqual(self.cli("status")["counts"], {"pending": 28})
