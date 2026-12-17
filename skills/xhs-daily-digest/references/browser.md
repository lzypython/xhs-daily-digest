# 小红书网页操作

遵守 SKILL.md 的浏览器操作边界。只用浏览器级接口，先检查可用的浏览器连接（例如 cua.listBrowsers）。通过浏览器会话的分组能力建立专属组，记录新建的任务标签句柄。每次操作前核实目标仍属本次会话。标签丢失或只剩原生应用控制时停止，禁止转到系统界面。下面是 Edge 登录状态下验证过的结构，先核对实时页面；标签或结构变化时依当前可见界面调整。仅使用工具提供的可见 UI 和只读 DOM。不要导出登录信息。

## 收藏列表

- 从 https://www.xiaohongshu.com/explore 点「我」。由「我」链接的 /user/profile/ 后一段取本人的账号标识。确认「收藏」激活、面板加载完成，可见「笔记・…」「专辑・…」等。本人发布、收藏、点赞、浏览记录可能在同一 DOM，隐藏面板也会出现在快照里。
- 已观察到的布局中，确认当前页存在对应结构后，可用浏览器工具的只读 evaluate 运行以下函数。只输出无签名的笔记 ID 和必要文本，滚动时合并去重，保留原顺序。不要拿整页第一张卡片作为第一条收藏。

```js
() => {
  const active = [...document.querySelectorAll('.reds-tab-item.active')]
    .some(el => el.innerText.trim() === '收藏');
  const panes = [...document.querySelectorAll('.tab-content-item')].filter(el => {
    const r = el.getBoundingClientRect();
    return r.left >= -2 && r.left < innerWidth && r.width > 0 &&
      /专辑\s*[・·]/.test(el.innerText);
  });
  if (!active || panes.length !== 1) return {needsInspection: true};
  return Array.from(panes[0].querySelectorAll('section.note-item')).map(card => {
    const a = card.querySelector('a.cover');
    const id = a?.pathname.split('/').filter(Boolean).pop();
    const title = card.querySelector('a.title')?.innerText.trim() || '未命名笔记';
    const author = [...card.querySelectorAll('a')].find(x =>
      /^\/user\/profile\/[a-f0-9]{24}\/?$/.test(x.pathname) && x.innerText.trim()
    )?.innerText.trim() || '未知';
    return {id, title, author, kind:card.querySelector('.play-icon')?'视频':'图文'};
  }).filter(x => /^[a-f0-9]{24}$/.test(x.id));
}
```

- 打开对应卡片，核对笔记 ID、作者、正文、是否有播放器、总时长。必要时修正类型再入队。按卡片实际链接访问。去掉查询参数的链接有时无法重新打开，重试可从收藏页按 ID 找回。归档只用小红书分享菜单提供的公开分享 URL。不要把登录凭据、Cookies、个人主页内部地址或整段分享文案写进库。

## 点点单条流程

1. 点笔记右下方分享图标（实测 .share-icon-container），只点「复制链接」，不点击好友。仅用浏览器级接口提供的页面内分享结果或隔离的标签页剪贴板核实分享链接属于当前笔记，实测为 www.xiaohongshu.com/discovery/item/ 加笔记 ID 和临时参数。在另一个标签打开该分享链接，确认笔记 ID 和标题匹配、能显示正文，才把完整 URL 交给 finish 的 share_url。保留 source、xhsshare、xsec_token 和 xsec_source 参数，不要自行拼接或改写。若为短链，需由解析后的卡片二次核对。如果复制动作只能写入系统剪贴板，跳过该动作，优先复用已核实的官方分享链接。不能取得链接则保留待补项。
2. 在独立标签页打开 https://www.xiaohongshu.com/ai_chat ，已有旧答时点「新对话」。通常同时存在多个文本框，选择可见且不带 aria-hidden=true 的 textarea。仅使用该任务标签内的输入控件或浏览器提供的隔离粘贴功能。普通 fill 未触发卡片解析时禁止改用系统粘贴。等待「移除笔记：对应标题」或显示标题的笔记卡片。核对与原笔记相符；标题重复时再确认作者或 ID。不能确认时不发，走视觉路径。
3. 卡片识别后，文本框为空是正常的。填入下面一段并回车，确认新用户消息包含目标卡片和问题。每条只提交一次，遇到不确定状态先看已有消息。

> 请只总结这篇笔记本身。视频请在同一条回复首行写「原片总秒数=整数，依据=原片元数据」，仅在能直接读取原视频时长字段时填写。不要换算分秒，不要按标题、文案、最后一句字幕或语音长度估算。读不到就写「原片总秒数=未知」，照常总结。请分别提炼开头、中段、结尾的具体知识点、操作、例子和专有名词，指出最值得回看的部分。图文请结合每张图片。区分笔记正文、实际媒体内容和评论。只有确定时才写时间戳。无法读取、转写不完整或只能看到部分内容请明确指出，不用常识补全。

4. 等待本次「对话消息」中的「回答操作 / 复制回答」出现且生成状态消失，确认回复完整稳定，一旦回答完整就继续，不固定等待。等待期间可核对上一条的工具链接和 Notion 写入结果。只读对应回答，排除自动追问和历史，不通过复制整页保存。回答为空、超时、卡片错误、拒答或缺少实际细节时转视觉。检查是否坦言 ASR 中断、依据评论猜测、缺少结尾。即便回答很长，这些也属于需要补充的情况。
5. 每条笔记只发一次合并问题。原片元数据明确时提取原始整数秒，交由脚本换算。只缺时长时不要另开对话，不重做摘要。
6. 若没有可操作的点点入口，不重复提交，不让单条错误阻止已成功条目的整理。结束时只通过任务标签句柄暂停播放和关闭本次创建的临时页。连接断开时禁止用桌面控制清理。


## 链接失效时

仅凭笔记 ID 拼出的 /explore/ 地址可能返回 300031 或扫码页，不能用作原文。先从本人的收藏卡片打开对应笔记，再点分享菜单里的「复制链接」。仅保存可转发的官方笔记链接到用户指定的私人库，不保存 Cookie 或会话地址。地址无法验证时暂存为 defer，并说明无法打开。若链接失效需要修复，对主库按笔记 ID 以及工具库中所有同 ID 行更新原文 URL，并检查工具正文中的旧链接。核实远端后用 refresh-links 同步本地，保留已看、已试用和其它内容。
