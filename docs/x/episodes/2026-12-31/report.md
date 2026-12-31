## 今日最热
Grok 被曝用 Claude 训练、马斯克在 X 回击；千问图像与语音同日双双上榜。

### 模型资产与安全
- Grok 蒸馏 Claude 之争（双方未公开确认细节）
- UI-TARS 满分漏洞修复上 npm，但 DNS rebinding 未修
- Anthropic 称挡下同类入侵（单一匿名来源）

### 模型发布
- Qwen-Image-3.5 与 Qwen-Audio-4 同日发布

### 资源帖
- 【长帖】Heuristic Learning：让代码进化，不训权重
- LastKV：只留最后一层 KV
- cursor/plugins 官方插件目录
- marketingskills 五十三个营销技能

---

# X 热点简报 · 2026-12-31

## 1. Grok 蒸馏 Claude 被曝：马斯克在 X 上回击
**发生了什么**：纽约时报十二月三十日报道，SpaceX 工程师一年多秘密用 Anthropic 的 Claude 训练 Grok，Anthropic 投诉后，SpaceX 上月切断员工访问，数百人参与的项目被关停。马斯克在 X 上称，相关样例相对 Grok 约一百三十万亿 token 的训练量微不足道，并说暂停使用是他主动叫停。
**为什么热**：一边是拿对手模型训自己的模型，一边 Anthropic 还要付 SpaceX 每月约三十亿美元算力费。偷师和客户是同一对人。
**值不值得信**：报道有多源转述，但双方都没有公开确认细节。蒸馏规模是报道与马斯克自述在对峙，没有独立审计。别把「用过」直接读成「靠它训成」。
链接：https://www.reuters.com/business/media-telecom/spacex-covertly-used-anthropic-ai-train-grok-new-york-times-reports-2026-12-30/

## 2. 千问同日双发：图像编辑与语音双双上榜
**发生了什么**：阿里十二月三十日发布 Qwen-Image-3.5 与 Qwen-Audio-4 家族。图像模型在 Arena 单图编辑榜一千四百八十一分、并列第三，厂商综合第二，单次编辑中位约一美分。语音合成在 Artificial Analysis 英语双榜第一，中文榜第三。官方公告转录约一万赞、七十四万阅读。
**为什么热**：同一天，图像和语音都冲到榜单前列，价格还压得很低。
**值不值得信**：发布和榜单有官方与第三方榜单互证。百轮编辑不跑偏是厂商说法；这是托管接口、没有放权重，所在地区能不能调用要先确认。
链接：https://xnews.0xenzyme.dev/Chinese-Topics/2026-12-31-cn-topic-brief/

## 3. UI-TARS 满分漏洞：修复终于上 npm，但没修完
**发生了什么**：字节 UI-TARS 的 MCP 服务器有 CVSS 十分的未认证远程命令执行漏洞，默认监听全部网卡、不用登录就能跑 shell。源码七月就修了，却一直没发到 npm，仓库十一月还归档了。十二月三十日，修复版终于上 npm，默认改绑本机。
**为什么热**：修了不发布，等于没修。十二月二十六日已有利用尝试被蜜罐记录。
**值不值得信**：漏洞与修复版都有独立复核拉包验证。但新版仍无登录、无来源检查，DNS rebinding 那个九点六分的问题还没修。用它的升级到一点二点三零，能走 stdio 就别开 HTTP。
链接：https://phoenix.security/ui-tars-rce-cve-2026-81735/

## 4. Anthropic 称挡下同类入侵：单一来源
**发生了什么**：路透十二月三十日引一位知情人士称，Anthropic 检出并挫败了与谷歌圣诞入侵类似的尝试，没有任何东西被盗的迹象，源码、数据、模型和权重均未受影响。
**为什么热**：谷歌代码刚被复制，下一家就说自己也挨了打。大家怕的是同一批人在挨家试。
**值不值得信**：这是单一匿名来源，Anthropic 没有发官方声明，是否同一攻击者也未证实。先记下，别当定论。
链接：https://www.reuters.com/business/media-telecom/anthropic-saw-unsuccessful-hacking-attempts-around-same-time-google-ai-breach-2026-12-30/

## 5. 资源长帖 · Heuristic Learning：让代码进化，不训权重
**核心观点**：翁家翌的长文、宝玉十二月三十日长串解读。梯度下降改的是权重，这条路线用反馈直接改策略代码，编码智能体迭代出几十 KiB 纯代码，跑 CPU、不耗 token。纯代码 ImageNet 准确率百分之六十六，高过 AlexNet；Atari 五十七款游戏对 Agent57 是十九胜、三十七负，输赢都摆出来了。
**可直接拿走的资源**：原长文的复现说明、提示词与代码；还有一条可迁移判据——可重复、可量化的任务冻成代码，比如用 Playwright 脚本替代昂贵的 computer-use 端到端测试，语义判断留给模型兜底。
**提醒**：数字是作者自报、条件各异，视觉仍落后专用网络；没有可量化指标的任务，这条路走不通。
链接：https://icorer.com/icorer_blog/en/posts/ai/beating-neural-nets-with-code/

## 6. 资源帖 · LastKV：只留最后一层 KV
**核心观点**：Zefan Cai 等人十二月三十日放出 LastKV-Qwen4-Preview。历史分块只保留最后一层的 KV 缓存、全层共享，把十个全局 KV 层压到一层，每 token 缓存从二十 KiB 降到二 KiB。作者称保留九成五以上质量，单卡并发编程智能体从六个涨到三十二个。转录收藏七百多。
**可直接拿走的资源**：项目页、开源代码与 Hugging Face 预览模型，长上下文服务可以先小流量试。
**提醒**：十倍是缓存本体、不是整机显存；全量显存实测降约四成四，质量有升有降，现有模型要适配再训。合作者也公开反对「完全解决」的说法。
链接：https://zefancai.com/en/blog/lastkv/

## 7. 资源帖 · cursor/plugins：官方插件目录登顶
**核心观点**：今天热榜第一，单日涨二千五百多星、累计三万二千多星。它是 Cursor 官方插件目录，每个插件一个独立目录，含清单、技能、规则与 MCP 定义。
**可直接拿走的资源**：thermos 并行安全审计、continual-learning 把会话蒸馏进 AGENTS.md、orchestrate 并行云智能体、cli-for-agent 的命令行设计模式，都可直接抄结构。
**提醒**：目录一月就开了，不是新发布；多数是第三方连接器、要自备账号密钥，收录不等于安全审计。先装官方的几个试。
链接：https://github.com/cursor/plugins

## 8. 资源帖 · marketingskills：五十三个营销技能
**核心观点**：今天热榜第九、新面孔，累计约七万星。它给编码智能体五十三个营销技能，覆盖 SEO、AI 搜索优化、文案、转化、定价与发布，全部先读同一份产品营销底稿。
**可直接拿走的资源**：仓库 github.com/coreyhaines31/marketingskills，一条 npx 命令安装，可只装需要的子集，MIT 许可。
**提醒**：星数是人气、不是质量；技能带脚本，装前先读。只装本月真会用的几个，别五十三个全装。
链接：https://github.com/coreyhaines31/marketingskills

---
说明：本期无条目过热榜硬门槛（收藏一万、点赞两万、浏览五百万均未达）；新闻以事件重要性与多源热议入选，资源帖按资源价值入选。热度为第三方转录、非 X 官方直读，只作量级参考；自述与单一来源带限定词。政策类话题按既定口径未收。
