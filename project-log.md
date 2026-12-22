# 项目会话日志

## 2026-12-22 — 从 tun-excluded-routes 移除 100.64.0.0/10
<!-- project-log-id: shadow-20261222-tun-excluded-tailnet -->

- 状态：配置已修改并推送至远端，待用户同步配置并重连 Shadowrocket 后验证。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf、project-log.md。
- 任务背景：重连/重载 Shadowrocket 后，系统路由表出现 `100.64.0.0/10 -> en0`，导致 Tailscale 流量在进入虚拟网卡前即被系统绕过，无法命中 `TAILSCALE` 规则。
- 实际完成：从 `Shadowrocket.conf` 与 `Shadowrocket-Office.conf` 的 `[General]` 中 `tun-excluded-routes` 移除 `100.64.0.0/10`。
- 待确认 / 下一步：用户从 GitHub 同步配置并重连 Shadowrocket 后，再验证 `100.127.198.39:22` 与 `100.94.31.95:22` 连通性。

## 2026-12-22 — 放行 Tailnet 100.64.0.0/10 走内置 Tailscale
<!-- project-log-id: shadow-20261222-tailnet-tailscale -->

- 状态：配置已修改并推送至远端，待用户同步配置后验证连通性。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf、project-log.md。
- 任务背景：本机通过 Shadowrocket 内置 Tailscale 访问树莓派（`100.94.31.95:22`）超时，树莓派侧抓包未收到连接包。
- 排查结论：`100.94.31.95` 虽已进入 `utun9`，但命中 `Lan.list` 中的 `IP-CIDR,100.64.0.0/10,no-resolve`，被归入 `🏠 私有网络`（默认 `DIRECT`），未能转入内置 Tailscale 模块。
- 实际完成：在 `Shadowrocket.conf` 与 `Shadowrocket-Office.conf` 的 `[Rule]` 中 `Lan.list` 之前各新增 `IP-CIDR,100.64.0.0/10,TAILSCALE,no-resolve`，不改动 `tun-excluded-routes` 及其他配置。
- 待确认 / 下一步：用户从 GitHub 同步配置后，再验证 `100.94.31.95:22` 连通性。

## 2026-12-22 — 办公配置独立拆分、REALITY 优先及 Ark Agent Plan 放行
<!-- project-log-id: shadow-20261222-office-split-ark -->

- 状态：已验证完成（Mac，公司网络，Shadowrocket-Office.conf 生效）。
- 范围：Shadowrocket-Office.conf、project-log.md（Shadowrocket.conf 日常版未改动）。
- 任务背景：接入字节内部 Agent Plan（Ark Connector 本地代理 `127.0.0.1:18322`）并挂载到 Magpie（`127.0.0.1:3425`）供 Paseo/Codex 调用时，开启 Shadowrocket 办公配置会出现全部 8 个模型 `504 upstream_timeout`。同时希望将工作场景与日常场景配置彻底拆分，并在工作场景优先使用 REALITY 节点（Hysteria2 在公司网络下连接不稳定）。
- 排查结论：通过 `ark-agentd`（`agentd.log`）、`lsof` 实时连接抓包及 `dscacheutil`/`dig` 排查，确认原配置虽已放行 `bytedance.net/com`，但 Ark Agent Plan 实际链路跨了三类未在白名单内的域名，导致被 Shadowrocket 分配 Fake-IP（`198.18.0.x`）并走代理转发而连接公司内网网关超时：
  1. 大模型网关：`ark-ap-southeast.byteintl.net`（以及遥测 `pc-mon-bd.byteintlapi.com`），原配置缺少 `byteintl.net` / `byteintlapi.com`；
  2. CNAME 跳转：`ark.bytedance.net` CNAME 指向 `inner-all.toutiao-internal-all2-v3.lf.bytelb.net`（真实内网 IP `10.8.7.221`），原配置缺少 `bytelb.net`；
  3. 火山数据面：`datapro.hqd.cn-beijing.volces.com`（CNAME 指向 `*.volceapi.com`），原配置缺少 `volces.com` / `volceapi.com`。
- 实际完成：
  1. 彻底拆分：`Shadowrocket-Office.conf` 改为独立维护（移除由 `scripts/build-office.py` 自动生成的头部限制），日常版 `Shadowrocket.conf` 保持不变；
  2. 节点策略调整：`🇯🇵 Lightsail东京` 默认节点改为 `Lightsail Tokyo REALITY`；`🇯🇵 日本节点` fallback 顺序调整为 `Lightsail Tokyo REALITY → V.PS Tokyo REALITY → Lightsail Tokyo Hysteria2 → V.PS Tokyo Hysteria2`；
  3. 放行内网域名：在 `always-real-ip`、`[Rule]`（`🏢 办公地址`）和 `[Host]`（`server:system`）三处同步补齐 `volces.com`、`volcengine.com`、`volceapi.com`、`bytelb.net`、`byteintl.net`、`byteintl.com`、`byteintlapi.com`。
- 决策与口径：不修改 `🐟 漏网之鱼` 为直连，也不使用 `DOMAIN-KEYWORD,byte` 宽泛匹配（`always-real-ip` 不支持 keyword，且易误伤含 `byte` 的外部站点），仅按精确域名后缀放行。
- 验证结果：更新配置并重连 Shadowrocket 后，Mac 下 `ark-ap-southeast.byteintl.net` 解析至内网真实 IP（`10.13.35.213` 等），通过 Magpie（`127.0.0.1:3425/v1/responses`）调用 `ark-agent-plan/deepseek-v4.1-flash-1214` 端到端返回 `HTTP 200`。

## 2026-12-16 — 美团 App 偶发变慢排查（不改配置，观察中）
<!-- project-log-id: shadow-20261216-meituan-check -->

- 状态：排查完成，决定不修改，观察中。
- 范围：无配置改动（仅排查）。
- 任务背景：手机上访问美团 App 偶尔特别慢，怀疑域名误走代理。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。排查材料：手机代理日志导出 `proxy-2026-12-16-122919.db`（12:29–12:37，289 条：DIRECT 238、PROXY 41、REJECT 10）。
- 排查结论：美团未误走代理。32 个美团/大众点评/猫眼常用域名中，29 个可解析的全部在国内 IP 段（命中 ChinaMax 或 GEOIP,CN → DIRECT）；无广告或关键字规则误匹配；美团相关请求全为 DIRECT。日志中与美团有关的 REJECT 仅 6 条：启动时 `httpdns.meituan.com`（1 次）、`httpdns.baidubce.com`（2 次）、`203.107.1.x`（阿里云 HTTPDNS，3 次）被 🧱 DNS 防泄露 拦截，随后 App 回退系统解析。是否因此变慢未证实（日志无耗时字段）。
- 决策与口径：暂不添加美团直连规则，也不放行百度/阿里云 HTTPDNS（多个 App 共用，放行影响面大）。备选方案：在 DNS 防泄露前加 6 条美团系直连规则（meituan.com、meituan.net、sankuai.com、dianping.com、dpfile.com、maoyan.com）以放行美团自有 HTTPDNS。
- 待确认 / 下一步：用户后续观察美团是否仍慢；若仍慢，再考虑上述直连规则。排查中另发现并已确认飞书域名走日本节点，见「飞书域名归入办公地址」。
- 导出说明：Shadowrocket 代理日志导出在开启记录时首次导出为空（空 SQLite，4 KB），关闭记录后重新导出为 139 KB 且可读；以后取日志直接截图或关闭记录后再导出。

## 2026-12-16 — 飞书域名归入办公地址
<!-- project-log-id: shadow-20261216-lark-office -->

- 状态：已验证完成。Mac 两份配置均为 3/3 条飞书规则 → 🏢 办公地址；实测 feishu.cn、larkoffice.com、larksuite.com 握手 0.04–0.08 秒（直连）；用户确认手机也已更新配置。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf（脚本生成）、project-log.md。
- 任务背景：排查手机上美团偶尔很慢。手机代理日志（12:29–12:37，289 条）显示美团全部直连，未误走代理；启动时 httpdns.meituan.com、百度与阿里云 HTTPDNS 被 🧱 DNS 防泄露 拦截（是否导致变慢未证实，用户决定暂不处理）。同时发现 ccm16-frontier-my.larkoffice.com 落到 FINAL 走日本节点。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。
- 实际完成：新增 larkoffice.com、feishu.cn、larksuite.com → 🏢 办公地址（默认 DIRECT）。
- 决策与口径：美团直连规则与 HTTPDNS 放行本次不做。
- 待确认 / 下一步：无。ccm16-frontier-my.larkoffice.com 服务器在海外（Akamai），直连握手约 0.4 秒属正常；手机端可在代理日志确认命中 🏢 办公地址 → DIRECT。

## 2026-12-16 — 配置体检与小修
<!-- project-log-id: shadow-20261216-review-fixes -->

- 状态：已验证完成（Mac，公司网络，上班配置生效；手机由用户确认已更新）。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf（脚本生成）、project-log.md。
- 任务背景：用户要求扫描配置并测试可优化项。体检发现：Google.list 排在 AI 规则前，Gemini/AI Studio/NotebookLM 实际走谷歌分组；TmhHost 组与 🚀 节点选择 互相包含；4 个分组无显式默认值；一条重复规则；bypass-system 已停用。另发现 Advertising/ChinaMax/Global 只引用了 .list，未引用 _Domain.list（实测国内站仍靠 IP 规则正确直连，暂不处理）。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。
- 实际完成：在 Google.list 前新增 13 条 Google AI 域名→🤖 AI 服务（未整体前移 Gemini.list，避免 apis.google.com 与 colab 关键字带走 Google 登录）；TmhHost 组只保留自身两个节点；微软/苹果推送/电报/TikTok 写明默认值（与现状一致）；删除重复规则与 bypass-system。静态检查通过。
- 决策与口径：节点实测（公司网络）V.PS REALITY 40 次失败 6 次、握手 0.5–2 秒；Lightsail Hysteria2 25/25、握手中位数 0.15 秒。日本节点组顺序待用户决定。
- 追加：用户决定日本节点组改为 Lightsail 优先（Lightsail Hysteria2 → Lightsail REALITY → V.PS REALITY → V.PS Hysteria2）。
- 追加：Grok（grok.com、x.ai）与 Cursor（cursor.com、cursor.sh、cursorapi.com）改走 🤖 AI 服务；Ⓜ️ 微软服务 默认改为 DIRECT。
- 实测（更新后，公司网络）：日本节点出口 Lightsail 54.178.201.231；grok.com、x.ai 出口洛杉矶；Gemini/AI Studio/Cursor 握手与洛杉矶线路一致；微软直连 0.41–0.65 秒可用，但 onedrive.live.com 直连证书不匹配打不开。
- 追加：Ⓜ️ 微软服务 改回默认 🚀 节点选择（直连握手 0.4–0.65 秒，比走 Lightsail 0.15 秒慢）。
- 实测（改回后，公司网络）：Outlook 0.23–0.28 秒、登录页 0.21–0.27 秒、Teams 0.24–0.38 秒、office.com 0.27–0.29 秒；onedrive.live.com 按 Shadowrocket 规则走代理可正常跳转。
- 已知环境限制：这台公司 Mac 的 `/etc/hosts` 由公司 puppet（2026-11-16 写入）固定 `122.14.229.7 onedrive.live.com` 与 `drive.google.com`，程序不经 Shadowrocket 直接连该地址而失败（个人版 OneDrive、Google 云端硬盘打不开）。属公司管控，未修改，也不建议绕过；手机或其他电脑不受影响。
- 待确认 / 下一步：无（手机端可确认 OneDrive 能打开）。

## 2026-12-16 — 公司里只让微信语音输入走代理
<!-- project-log-id: shadow-20261216-wetype-only -->

- 状态：已验证完成。2026-12-16 公司网络下 Mac 实测：微信、公众号、支付 TLS 握手 0.06–0.10 秒（直连），wetype.weixin.qq.com 0.9–2.0 秒（代理）；Mac 与手机语音输入均正常。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf（脚本生成）、project-log.md。
- 任务背景：公司网络下微信输入法语音识别直连不可用，此前 WeChat.list 整体指向「在公司走代理」，上班配置下整个微信（含微信支付 tenpay）走日本节点，延迟高且有风控风险。
- 实际完成：Mac 上监听 WeType 进程连接，语音输入期间只有一条到 wetype.weixin.qq.com:443 的长连接；WeChat.list 改指 `🔒 国内服务`；6 条输入法显式规则保留在 WeChat.list 之前并更新注释；重新生成上班配置。
- 决策与口径：微信消息本身传输加密，直连不暴露内容；只保留功能必需的代理。手机端域名未单独抓取。
- 待确认 / 下一步：无。后续如手机上语音输入再出现异常，用代理日志补充域名。

## 2026-12-16 — 上班配置改为脚本生成完整文件
<!-- project-log-id: shadow-20261216-office-generated -->

- 状态：已验证完成。手机与 Mac 场景均按公司 Wi-Fi 自动切到上班配置，规则与分组齐全。
- 范围：scripts/build-office.py（新增）、Shadowrocket-Office.conf、project-log.md。
- 任务背景：手机上场景已能按公司 Wi-Fi 切到上班配置，但上班配置只显示一个分组；本机主配置名为「shadowrocket」，与 `include = Shadowrocket.conf` 对不上，include 很可能未生效。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。
- 实际完成：弃用 include；新增 `scripts/build-office.py`，从主配置生成完整上班配置，只改 update-url（指向上班配置自身）和「在公司走代理」默认值（🚀 节点选择）；`--check` 可检查是否同步。
- 决策与口径：上班配置不手改；每次改主配置后运行 `python3 scripts/build-office.py` 并一起提交。
- 后续验证：手机与 Mac 上班配置均规则齐全（83 条规则、26 分组）。2026-12-16 手机代理日志（公司网络）显示各分组按上班配置的选择走代理（如 Meta、WhatsApp → 🇯🇵 日本节点；futuhk → 🏠 TmhHost住宅IP），确认场景已切到上班配置。
- 待确认 / 下一步：无。每次改主配置后运行脚本并 `--check`。

## 2026-12-16 — 新增上班配置（场景切换）；日本节点组改为直接包含节点
<!-- project-log-id: shadow-20261216-office-scene -->

- 状态：已被后续「脚本生成完整上班配置」替代。include 方案在本机（主配置名为「shadowrocket」，与引用名不符）未生效：上班配置只显示一个分组；场景按 Wi-Fi 切换本身有效。
- 范围：Shadowrocket.conf、Shadowrocket-Office.conf（新增）、project-log.md。
- 任务背景：「在公司走代理」默认直连，到公司需手动切换；用户希望用 Shadowrocket 场景按公司 Wi-Fi 自动切换。另查手册发现自动测试类分组不建议嵌套分组。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)；场景与 include 口径参考 [LOWERTOP/Shadowrocket 手册](https://github.com/LOWERTOP/Shadowrocket)。
- 实际完成：新增 `Shadowrocket-Office.conf`，`include = Shadowrocket.conf` 继承主配置，只覆盖「在公司走代理」默认为 🚀 节点选择；`🇯🇵 日本节点` 改为 fallback 直接包含 4 个节点（V.PS REALITY → V.PS Hysteria2 → Lightsail Hysteria2 → Lightsail REALITY）；供应商分组保留并加入 🚀 节点选择 的可选项。
- 决策与口径：场景切换的是整份配置文件，故用 include 做差异文件，避免维护两份完整配置；公司 Wi-Fi 名称只写入本机场景设置，不进仓库。
- 结论：不再使用 include；改用 `scripts/build-office.py` 生成完整上班配置（见下一台对应的「上班配置改为脚本生成完整文件」）。场景（连公司 Wi-Fi 自动切上班配置）在手机、Mac 均已生效。

## 2026-12-16 — 恢复 V.PS 东京并新建日本节点自动切换组；TmhHost 默认改 REALITY
<!-- project-log-id: shadow-20261216-japan-fallback -->

- 状态：已验证完成。Mac 实测：日本节点组自动使用 Lightsail（出口 54.178.201.231，东京），V.P.S 作为备用；顺序已按上文改为 Lightsail 优先。
- 范围：Shadowrocket.conf、project-log.md。
- 任务背景：12-14 因怀疑 V.PS IP 被 Meta 判定受限地区而移除该分组；用户确认当时是 Muse 自身事故，V.PS 实际稳定，希望与 Lightsail 合并为日本节点组。另外 TmhHost 的 Hysteria2 线路不稳定。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)，用于远程配置更新。
- 实际完成：恢复 `🗼 V.PS东京`（只含两个 V.PS 节点，默认 REALITY）；新增 `🇯🇵 日本节点 = fallback`，V.PS 为主、Lightsail 为备，每 300 秒用 generate_204 测试；各服务分组中的 `🇯🇵 Lightsail东京` 选项替换为 `🇯🇵 日本节点`；🚀 节点选择、Meta、X / 推特、油管视频默认改为日本节点；`🏠 TmhHost住宅IP` 默认改为 TmhHost LA REALITY。
- 决策与口径：两层结构（日本节点 → 供应商分组 → 节点），供应商分组不再包含 🚀 节点选择 等回指，避免循环；静态检查通过（成员、默认值、规则引用、无循环）。
- 后续验证：客户端更新后，各分组默认值与仓库一致（🚀 节点选择、Meta、X / 推特、油管视频 → 🇯🇵 日本节点；AI → 🏠 TmhHost住宅IP）；日本节点组顺序已改为 Lightsail 优先（Lightsail Hysteria2 → Lightsail REALITY → V.PS REALITY → V.PS Hysteria2）。
- 待确认 / 下一步：无。

## 2026-12-16 — Paseo 域名归入代码托管分组
<!-- project-log-id: shadow-20261216-paseo-code-hosting -->

- 状态：已验证完成。Mac 本地配置已包含新规则；`paseo plugin update --all --check --json` 连续多轮 12 个插件 0 报错，plugins.paseo.sh 出口为东京。
- 范围：Shadowrocket.conf、project-log.md。
- 任务背景：Paseo 插件更新（Paseo Cafe）访问 plugins.paseo.sh 时频繁失败；排查发现 paseo 相关域名无专门规则，落到 `FINAL,🐟 漏网之鱼`，跟随当时的洛杉矶节点，约四分之一请求断开；切到 Lightsail 东京后稳定。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)，用于远程配置更新。
- 实际完成：在 GitHub/GitLab/Atlassian 规则集之后新增 `DOMAIN-SUFFIX,paseo.sh` 与 `DOMAIN-SUFFIX,paseo.cafe`，均指向 `🐱 代码托管`（覆盖 plugins.paseo.sh、relay.paseo.sh、paseo.cafe）；分组成员与默认选择未改。
- 决策与口径：规则只指服务组，不直接指节点组；registry.npmjs.org（插件依赖下载）本次未纳入，仍走漏网之鱼。
- 后续：当日更新配置后曾出现本机分组选择变化——🔍 谷歌服务 从 🏠 TmhHost住宅IP 变为 🚀 节点选择、在公司走代理 变为 🚀 节点选择（原因未确认，疑为更新配置时本地选择被重置）；前者保持现状（日本节点），后者改由「场景 + 上班配置」按公司 Wi-Fi 自动切换。
- 待确认 / 下一步：无。

## 2026-12-07 — X 规则独立分组与「在公司走代理」默认改直连
<!-- project-log-id: shadow-20261207-x-company-proxy -->

- 状态：配置已改，已推送到远程；待在 Shadowrocket 更新远程配置并验证。
- 范围：Shadowrocket.conf、project-log.md。
- 任务背景：原「在公司走代理」分组同时承载 x.com、微信输入法与 WeChat 规则集，无法区分「走到哪都需要代理」（x.com）与「只在公司需要代理」（微信输入法）；且规则直接指节点组会串层。
- 实际完成：新增服务组 `🐦 X / 推特`（成员与默认出口同 AI/Meta 组，默认 TmhHost 住宅 IP），x.com、twitter.com、twimg.com、t.co 四条规则指到该组；「在公司走代理」分组默认选择改 DIRECT（成员不变），微信输入法 6 条域名仍指该组、到公司手动切换；WeChat.list 规则集本次未动（微信在公司直连是否通尚未验证）。
- 决策与口径：规则只指服务组、服务组再指节点组，不跨层；本次不引入「场景」双配置方案（维护成本与定位权限），后续觉得手动切换烦再议。
- 待确认 / 下一步：Shadowrocket 更新远程配置后，核对「在公司走代理」分组本地保存的选择（可能仍停在 TmhHost，需手动点一次 DIRECT）；在公司验证微信输入法切代理后可用、5G 下 x.com 与微信输入法均正常。

## 2026-10-25 — ChinaMax 与 AI 窄补丁
<!-- project-log-id: shadow-20261025-chinamax-ai -->

- 状态：配置已改，待推送到远程并在客户端更新验证。
- 范围：Shadowrocket.conf、project-log.md。
- 任务背景：对照社区分流方案，补强国内域名覆盖，并为 AI 策略组叠加 Claude / Gemini / BardAI 窄规则集。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。
- 实际完成：`China.list` 替换为 `ChinaMax.list`；在 LingJingMaster `AI.list` 后追加 blackmatrix7 的 Claude、Gemini、BardAI；保留个人域名与 GEOIP,CN。
- 决策与口径：不采用整包 bm7 OpenAI.list，避免 auth0/intercom 等宽匹配；Google 规则暂不迁移。
- 本地产物：Shadowrocket.conf。
- 待确认 / 下一步：Shadowrocket 更新远程配置后，抽查国内站直连与 Claude/Gemini 出口。

## 2026-10-19 — 修复 Typora 直连与系统 DNS 回退
<!-- project-log-id: shadow-20261019-typora-dns -->

- 状态：已验证完成并推送到远程仓库。
- 范围：Shadowrocket.conf、project-log.md。
- 任务背景：用户排查 Typora 2 官网（v2.typora.io）打不开的问题，发现漏网之鱼走代理超时，且内网环境下外部公共 DNS 被封禁导致 DIRECT 解析死锁。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)。
- 实际完成：`Shadowrocket.conf` 中配置 `fallback-dns-server = system`；为 `typora.io` 添加 `DOMAIN-SUFFIX,typora.io,DIRECT` 规则，并在 `[Host]` 与 `always-real-ip` 中绑定系统 DNS 解析；同步 LinkedIn 规则。
- 决策与口径：内网环境直连域名优先走系统内网 DNS 解析，绕过公共 DNS 阻断；客户端手动生效后远端仓库同步保持一致。
- 本地产物：Shadowrocket.conf。
- 待确认 / 下一步：无。

## 2026-10-14 — 更新住宅节点分组与 TypeSafe 分流
<!-- project-log-id: shadow-20261014-routing -->

- 状态：配置修改和静态检查完成；客户端更新后的实际网络连通性待验证。
- 范围：Shadowrocket.conf、Whitelist.conf。
- 任务背景：用户已停订 SolaDrive，要求将原有默认选择转到 TmhHost，并指定代码托管走 V.PS 东京。
- 线上资源：[GitHub 仓库](https://github.com/Bapexboz/shadowrocket-config)，用于远程配置更新。
- 实际完成：删除 SolaDrive 分组、成员和注释；保留 TypeSafe 域名后缀规则并统一归入 AI 服务；AI 默认 TmhHost、代码托管默认 V.PS；检查分组成员、默认选择、规则策略引用和重复成员，通过 git diff --check。
- 决策与口径：使用准确名称 TmhHost LA Hysteria2、TmhHost LA REALITY、V.PS Tokyo Hysteria2、V.PS Tokyo REALITY；节点凭据仍由客户端保存。静态引用检查不代表节点可连接。
- 本地产物：两份配置文件与本日志。
- 待确认 / 下一步：在 Shadowrocket 更新远程配置，核对已保存的策略选择，再验证 TypeSafe API 与 GitHub 连通性。

