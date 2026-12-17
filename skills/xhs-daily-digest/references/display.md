# 播放器读数与 Notion 展示

## 同一次分析记录时长

按 browser.md 的合并问题询问点点，金额、章节、字幕末尾和模型换算的分秒都不能充当总秒数。仅当回答明确报告原片元数据整数秒时传 `diandian_seconds` 和 `diandian_basis`（值为「原片元数据」）。脚本按秒换算并标明依据。已有 player_time 或实测 seconds 时优先使用，不等点点另答。点点缺失、估算或自相矛盾时直接用同一次打开原文时的播放器读数。旧笔记只补缺项，不重发内容问题。

只在新建的任务标签中打开原文，核对当前笔记 ID 和标题。只用专属标签组内的浏览器级控制，禁止全局热键。优先读取活动播放器控件中显示的「当前位置 / 总时长」，例如 `00:03 / 06:14`，将整段交给 finish 的 `player_time`。允许时分秒和全角斜线。采集后暂停播放。可见的播放器若只有总时长字段，或合法取得的媒体元数据明确给出了时长，可改传正整数 `seconds`。以播放器显示为准，不从标题、评论、点点摘要、最后一个章节或进度百分比推断。

若标题已出现但播放器仍在加载，等时间控件出现且总时长非零再记录。若浏览器标签内的可访问性树将同一播放器的进度和总时长显示为两个独立控件，确认顺序后可直接传 `"player_time":["00:03","06:14"]` 给 finish 或 display。页面文字可能把两个时间连在一起，不要猜测分界，也不要从全页匹配时间。只有一个未标明含义的值时不能认定为总时长。

若浏览器支持只读 DOM，并已在当前详情页确认播放器结构，可在笔记详情容器内定位唯一可见播放器及时间控件。下例处理含斜线的读数。多个候选或读数不明时，显示控制栏后重新核实，必要时只查看该标签内的播放器截图。禁止使用原生应用接口，不要读取脚本变量、网络请求或隐藏数据。

```js
// 参数 root 为已核实的当前笔记详情 DOM 容器
root => {
  const visible = el => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 &&
      r.left < innerWidth && r.top < innerHeight && getComputedStyle(el).visibility === 'visible';
  };
  const videos = [...root.querySelectorAll('video')].filter(visible);
  if (videos.length !== 1) return null;
  const player = videos[0].closest('.xgplayer') || root;
  const readouts = [...player.querySelectorAll('.xgplayer-time, xg-time')].filter(visible);
  if (readouts.length !== 1) return null;
  const t = readouts[0].innerText.trim();
  return /^(?:\d{1,2}:)?\d{1,2}:\d{2}\s*[/／]\s*(?:\d{1,2}:)?\d{1,2}:\d{2}$/.test(t) ? {player_time:t} : null;
}
```

笔记形式不明时先核实，再用 identify 输入含 id、kind 的数组更新 pending 或 retry。视频读数缺失或有冲突，单条 defer，其余正常处理。旧版 ready 中缺时长的视频不会出现在 outbox，补齐再续传。视频无论观看建议都需时长，图文和汇总行保持空白。总时长不能用来证明已看完整视频。

## 首次创建与升级

新库按 [首次建库](setup.md) 使用 `template` 的完整配置。`python3 -B scripts/digest.py layout` 接收 JSON，生成现有结构的增量变更。传 null 只预览未关联工具库前的主表标题和列名，不用于最终视图。

已有库先 fetch 绑定的主数据源和视图。传入读取的 title、heading、description、schema 和待看精选 displayProperties。输入示例仅表示格式。

```json
{"title":"小红书收藏精选","heading":"小红书收藏精选","schema":{"笔记":{"type":"title"},"时长":{"type":"text"}},"displayProperties":["笔记","观看建议","时长"]}
```

仅应用返回的差异。主表和工具表绑定后，按 tools.md 为两个主表视图传入 tools_source，再运行 layout。按顺序对主数据源执行 statements 并重新读取结构，再将可见列名正确转义后交给 update_view 的 SHOW。不要覆盖筛选、排序、自定义标题或说明。缺少主表、视图或列清单时先核对，避免操作工具数据源。仅预览时不写远端。已有库新建列后重新读取行值。display 仍读写原始「相关工具」文本，禁止向「相关工具 ↗」公式直接赋值。

## 旧记录与补录

按当前账号、绑定的数据源和请求范围读取主表及工具表，排除汇总行。相同笔记 ID 多行先核实。status 的 missing_duration 和 display_pending 分别列出本地未取到时长和仍需回读的记录。每轮先检查两项，包含没有新增收藏的轮次。新旧库都要核对本批实际写入的行。若要迁移更多历史记录，按用户授权范围分批读取和核对，不自动扩大本次整理数量。

运行 `python3 -B scripts/digest.py display --account 本人主页ID`，标准输入为数组。id 是笔记 ID，page 是对应的 Notion 页面 UUID。current 只填刚读到的字段，空值用 null。旧版尚未写出的 ready 行可省略 page 和 current。工具名默认从本地工具关联获取。没有本地记录时传入完整的已核实 tool_names，结合原笔记与工具库核对。若关联信息不完整，勿用部分清单覆盖已有值。

```json
[{"id":"示例笔记ID","page":"示例页面UUID","kind":"视频","player_time":"00:03 / 06:14","tool_names":["示例工具"],"current":{"时长":null,"相关工具":null}}]
```

display 仅缓存核实结果并生成差异。仅预览时使用临时 XHS_DIGEST_HOME。对返回的 updates 逐项执行 Notion update_page，仅更新时长和相关工具。先核对页面归属，不能整行回传或重置已看。已有人工值发生冲突时保留并报告。重新 fetch，将新 current 再交给 display，确认没有剩余更新后再报告完成。已入库的旧视频缺时长时，display 只在空白的时长栏写「待核实」。该标记不作为实测值，补齐后自动替换。图文留空，新视频缺时长用 defer。缺时长重新读取播放器，连接中断保留队列。已写入的记录无需重新执行点点、建页或 ack。若正文明确写了「未核实总时长」且本次已核实，仅更正该句，保留其他分析局限。
