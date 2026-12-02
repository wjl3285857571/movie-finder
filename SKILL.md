---
name: movie-finder
version: 2.1.0
description: 找影视资源、夸克分享验活、画质排序、追剧更新、抓/比对中英字幕并转存网盘。Use when 找片、找电影/剧/动漫资源、追更检查、夸克验活、找字幕、换字幕、字幕时间轴不对、movie/TV resource & subtitle search. Do not use for general web search or movie reviews.
---

# 影视一条龙：找片 → 验活 → 转存 → 字幕 → 上传

流水线：**找片源 → 逐条验活 → 按画质排序 → 转存网盘 → 找字幕 → 上传字幕**。

> **省 token 铁律**：凡是 `scripts/mf.py` 已实现的机械活（环境自检 `doctor`、夸克验活 `verify`、画质排序 `rank`、字幕比对转码 `subcheck`、PanSou 搜索 `pansou`、BT 磁力检索 `bt`），**直接调脚本，不要手写临时代码，也不要预先通读全部 `references/`**——仅在遇到对应环节的异常或细节需求时按需读取单篇参考文档。

## 什么时候用

| 用户说的话 | 走哪条线 |
|---|---|
| 「我要看《XXX》」/「帮我找 XXX」 | 找片全流程 → 验活排序 → 报推荐 → 用户确认后转存 |
| 「《XXX》更新了吗」 | 查 `get-share-update-files` → 只存新增正片 → 配新集字幕 |
| 「这个字幕翻译有问题」 | **只走字幕线**，不重下同一份，换同站另一个版本并用 `mf.py subcheck` 比对 |
| 「有没有中英双字的」/「这集没字」 | 只走字幕线，按「双语 > 特效 > 官方简体」选 |
| 「字幕时间轴对不上」 | 只走字幕线，按 release 名重新匹配并用 `mf.py subcheck` 抽样校验 |
| 「找 4K Remux / 要杜比视界」 | 用 `mf.py rank` 排序，主动排除 ISO / BDMV 整盘 |

**关键区分**：用户已经有片源、只是字不对时，**不要重新找片**，直接进第二部分。

## 环境与兼容边界

- **原生适配**：Hermes Agent（自动转存依赖夸克官方 `quarkclouddrive` skill）。
- **其他支持 Agent Skills 的客户端（Claude Code / Cursor 等）**：找片与字幕流程可用，但 SPA 站点（showpaw / kkpans / zimuku）需客户端具备浏览器自动化工具（如 Playwright MCP / Chrome DevTools MCP）与联网搜索工具；未装 `quarkclouddrive` 时自动退化为「验活排序 + 给链接」，`mf.py verify` 请加 `--token-only`。
- **首次使用**：先跑 `python3 scripts/mf.py doctor` 确认本机依赖（`curl`、`bsdtar`/`unrar`/`7z`、可选 `node`/`quark-drive.cjs`/`Pillow`/`zhconv`）。
- **第三方归属**：`quarkclouddrive` 是夸克官方第三方 skill，不是本 skill 的一部分；本 skill 仅在需要转存/追更/上传到夸克时调用其 CLI。

## 用户偏好（默认值；若存在 `references/personal.md` 则以它为准）

> 首次配置推荐复制 `references/personal.md.example` 为 `references/personal.md`（已加入 `.gitignore`，拉取更新不冲突）。

- **preferred_netdisk**：`quark`（可改为 `baidu` / `115` / `xunlei` / `aliyun`，非夸克仅报链接不自动转存）
- **delivery_dir**：`影视/影视资源`（网盘目标目录，需已存在）
- **subtitle_dir**：`~/Downloads/`（字幕本机落盘目录，不要留在临时目录）
- **quality_priority**：
  1. **杜比优先**：DV + Atmos > DV > 仅 Atmos > 无杜比
  2. **分辨率**：2160p / 4K > 1080p > 720p > 未标分辨率 > 480p（跨分辨率不倒挂）
  3. **同分辨率档位**：Remux > BluRay > WEB-DL > WEBRip > HDTV > 其他
  4. **HDR 优先 → 体积大优先**
  5. **DV 标签陷阱**：若 `mf.py rank` 提示流媒体 DV 压过碟版 Remux，先核对 blu-ray.com / r/SceneReleases 实碟规格（如诺兰部分影片实碟无 DV），别为假 DV 舍弃碟版 Remux。
- **不可直看**：纯蓝光原盘 ISO / BDMV 镜像（网盘解析不了；带 `Remux` 的 mkv 可直看）。
- **交付原则**：先报规格 / 体积 / 验活状态 + 推荐理由，**等用户确认后再转存**；宁缺毋滥，不拿低码版凑数；周更剧字幕优先中英特效，只有纯中文 SRT 时明说为临时顶替。

---

# 第一部分：找片

## 铁律：说「没有」前必须过完四关

1. **层级走完**：主力 → 合集 → 单集 → 外部兜底，一层不跳
2. **关键词变体**：中/英文名、`S01E05`、`E05`、`第5集`、`05`
3. **内容而非标题**：看**文件列表**，「更04集」不代表没有 E05
4. **失败原因分开**：站里没有 / 打不开 / 链接失效 / 要登录 是四件事

卡住先怀疑方法（参数、渲染、更直接的命令），不先怀疑资源不存在。

## 资源站（按顺序搜，`?q=` 一律 404）

1. **showpaw**（主力，SPA）：站内搜索框（`?s=` 无效）→ 等「正在为你查询资源」消失（5–30s）→ 消歧按 `button.v4-disambig` 下标点 → 按 DOM 顺序把 `pan.quark.cn/s/<hash>` 与标题配对去重
2. **kkpans**（整季合集首选）：`https://www.kkpans.com/?search=<kw>`（`?s=` 返回缓存旧页）
3. **qkyunso**：`https://qkyunso.com/search?keyword=<kw>`（滞后 3–7 天）
4. **time1080**：`https://v.time1080.xyz/s.php?wd=<kw>`（有 CF Turnstile，仅当判定站，需用户自点）
5. **4kzn / kuakes**：`4kzn.cc/?post_type=book&s=` / `kuakes.com/?s=`（覆盖差）
6. **外部兜底**：`site:panku8.com` / `site:haimian.eu.org` → `"<片名>" 夸克网盘 4K` → 腾讯频道 `pd.qq.com` → linux.do 快照 → kuake5 / suenen（明文 ≠ 存活；裸 hash 先核对 `title`）
7. **磁力兜底**：直接跑 `python3 scripts/mf.py bt "<英文片名>"`（封装 `torrentdownloads.me`）
8. **非影视资源（书/课/软件）**：直接跑 `python3 scripts/mf.py pansou "<关键词>" --cloud quark`（强制 `src=tg`，90s 超时，支持 `MF_PANSOU_URL` 自定义实例）
9. **以上都没有 → 自行扩展**：可去清单外的公开站点/频道检索，找到后照样验活、排序、照实报规格。

中文关键词拼 URL 前一律 URL-encode；**缺单集先找整季包**。细节见 `references/finding-workflow.md`。

## 验活与排序（直接跑脚本）

```bash
# 完整验活（需已装 quarkclouddrive CLI）
python3 scripts/mf.py verify <链接或hash> [更多…] [--json]

# 未装夸克 CLI 时降级只排死链（返回 token_ok / dead / unknown）
python3 scripts/mf.py verify <链接或hash> --token-only

# 按画质排序（读文件或 stdin）
python3 scripts/mf.py rank candidates.json [--json]
```

- **数量策略**：≤8 条全验；>8 条只验前 3 + 后 1（其余注明「未验活」）。
- **红线**：字段拿不到或翻目录失败一律出 `unknown`，不猜；`all_file_num != file_only_num` 单独出现不算被清理；判 `half_dead` 必须翻过文件列表且确认仅剩字幕/图片。
- **报告**：按 `rank` 顺序标 **规格 / 体积 / 字幕 / 是否验活** + 推荐理由；>60 Mbps 碟版 Remux 提醒夸克在线播放会转码。**等用户确认再转存**。

---

# 第二部分：抓字幕

目标：`zimuku.org`（备用 `srtku.com` / `zmk.pw`）→ `subtitle_dir`（默认 `~/Downloads/`）。

1. **过验证码**：5 位数字图放大到 400×108 存 `/tmp/movie-finder-cap.png` 自己读，读错刷新，不发用户；**填码 → 提交 → 站内搜索必须同一浏览器会话一口气完成**（`/search?q=` 会重触发验证）
2. **看全量**：搜索页只渲染前 5 条，从详情页面包屑进 `/subs/<剧集id>.html` 看全量；周更特效常两集一包（E1-2 / E3-4…）
3. **三段跳下载**：`/detail` → `/dld` → `/download/<b64>/svr/d0`（带 UA + referer）；先 `file` 判类型，压缩包先 `bsdtar -tf` 防路径穿越再解压
4. **编码与多版本比对（直接跑脚本）**：
   ```bash
   python3 scripts/mf.py subcheck sub_a.srt sub_b.srt --to-utf8
   ```
   自动检测 GB18030/UTF-8、按时间点抽样判同源、识别大陆用语 vs 繁转简并给出推荐。
5. **备用源**：`assrt.net`（注意 `chs` 可能是繁体，用 `zhconv` 仅转 Dialogue 第 10 列）；更多免验证码备选见 `references/subtitle-sources.md`。
6. **报告**：报文件名 / 大小 / 哈希 / 语言 / 格式 / 组名 / 来源链接 + 是否与正片 release 匹配。

---

# 第三部分：存进夸克（需已装 `quarkclouddrive`）

- **前置**：`cd ~/.hermes/skills/quarkclouddrive && bash scripts/install.sh`（若未装，停在「给链接」并说明原因）。
- **目录**：`browse --parent-fid` 逐层定位 `delivery_dir`（默认 `影视/影视资源`），不用 `search --search-type dir`；建子目录必须带 `--parent-fid`，别用 `create-folder --dir-path` 全路径。
- **转存**：先 `share-detail` 递归列文件（`first_fid` → `--pdir-fid <fid> --size 50`），不靠网页滚动；`saveas --fid-list <fid> --to-pdir-path "<delivery_dir>/<名>"`，**完成后 `browse` 回读核对**；整季合集别直接 `--save-all`。
- **追更**：`get-share-update-list` → `get-share-update-files` → 只挑 4K 正片 `saveas --fid-list`；「新增」≠「最新两集」；仅在全是正片时用 `saveas-update`。
- **字幕**：`upload <字幕> --parent-fid <[zmk fid>` 并回读确认；文件名对齐正片；空间不足要转达。
- **官方 CLI 硬约束**：`--session-id` `{unix秒}-{6位随机}` 全程复用；`--session-input` 用户原话逐字传入；`--to-pdir-fid` 不填 `0`；搜索结果只前 5 条表格；`msg` 原样输出。

---

# 按需查阅（不要一次性全读）

- 找片细节与站点参数：`references/finding-workflow.md`
- 夸克验活原理与字段口径：`references/quark-verify.md`
- 夸克转存/追更/多层目录：`references/quark-save.md`
- 字幕抓取三段跳与验证码：`references/subtitle-workflow.md`
- 字幕多源与降级方案：`references/subtitle-sources.md`
- 字幕时间轴与用语比对原理：`references/subtitle-quality-picker.md`
- PanSou 接口与书源补充：`references/pan-network-search.md`
- 平台踩坑与反面模式：`references/pitfalls.md`
