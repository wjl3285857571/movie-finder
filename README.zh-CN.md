<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png" />
    <img src="docs/assets/logo.png" alt="movie-finder" width="560" />
  </picture>
</p>

<p align="center">
  <strong>想看的片，跟 agent 说一声：找片、验活、排序、转存、字幕，一条龙。</strong>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/tests-29%20passed-brightgreen.svg" alt="Tests: 29 passed" />
  <img src="https://img.shields.io/badge/version-2.1.0-informational.svg" alt="Version: 2.1.0" />
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.png" />
    <img src="docs/assets/banner.png" alt="movie-finder 横幅" width="100%" />
  </picture>
</p>

movie-finder 是给 AI agent 用的影视资源 + 字幕工作流 skill：把「找片源 → 逐条验活 → 按画质排序 → 转存网盘 → 找字幕 → 上传字幕」串成一条流水线。装进 agent 当 skill 就能直接用——机械环节全部下沉到零依赖的纯 Python 标准库 CLI（`scripts/mf.py`），agent 不临场写代码；每条链接都验过才报，验不到就如实说验不到，绝不靠猜。

| 你手上的东西 | 你跟 agent 说的话 | 你拿到的东西 |
|---|---|---|
| 一部想看的**电影 / 剧 / 动漫**（只有片名） | 「帮我找《＊＊＊》」 | 逐条验活、按画质排序后的候选清单和明确推荐；你点头后自动转存到网盘 |
| 一个**网盘分享链接**（不确定还在不在） | 「验一下这个链接还活着吗」 | 活 / 死 / 半死（如实结论；证据不足就报「不确定」，不猜） |
| **已存好的片**，但字幕不对或没有 | 「字幕不对，帮我换一版」 | 按版本重新匹配的字幕（双语 > 特效 > 官方简体），编码与时间轴抽样校验后上传 |
| 一部**在追的剧** | 「《＊＊＊》更新了吗」 | 只转存新增正片，并给新集配好字幕 |

---

## 快速开始

```bash
# Hermes Agent
git clone https://github.com/wjl3285857571/movie-finder.git \
  ~/.hermes/skills/media/movie-finder

# 其他支持 Agent Skills 的客户端：把整个仓库克隆到你的 skills 目录，目录名保持 movie-finder
# （必须包含 SKILL.md、scripts/、references/，不要只复制 SKILL.md）
git clone https://github.com/wjl3285857571/movie-finder.git \
  <你的 skills 目录>/movie-finder
```

装完先跑一次环境自检：

```bash
cd <movie-finder 目录>
python3 scripts/mf.py doctor        # 加 --net 顺带测核心站点连通性
```

可选：装夸克官方 skill，解锁自动转存与完整验活（Hermes，首次使用扫码授权一次）：

```bash
hermes skills install quarkclouddrive
```

不装也能用：skill 退化为「验活排序 + 给链接」，`mf.py verify` 加 `--token-only` 即可免登录排死链。

---

## 日常怎么用：跟你的 agent 说话就行

装进 agent 之后，日常使用不需要敲任何命令，直接说人话：

- 「帮我找《＊＊＊》」→ 它搜片源、逐条验活、按画质排序，先报推荐，你确认后才转存
- 「这个字幕翻译有问题」→ 只走字幕线，不重下同一份片，换同站另一个版本并用脚本比对
- 「《＊＊＊》更新了吗」→ 只存新增集，并给新集配字幕

下面的命令一览是给独立 CLI 模式和想手动调用的开发者准备的参考。

---

## 设计原则

- **验不到就说验不到**：链接状态分活 / 死 / 半死 / 不确定；字段拿不到或翻目录失败一律报「不确定」，绝不猜一个结论出来。
- **排序带警告**：流媒体的 DV 标签可能是假的——当 WEB 版凭 DV 压过碟版 Remux 时，排序结果会主动给出 DV 标签陷阱提醒，让你核对实碟。
- **不可直看的单独分开**：纯 ISO / BDMV / 非 Remux 蓝光原盘夸克解析不了，自动分到「不可直看」，不混进推荐；含 Remux 字样的正常参与排序。
- **机械活下沉脚本**：验活、排序、字幕编码与时间轴比对这些高确定性步骤全在 `mf.py` 里，省 token，也少出错。

---

## 能找什么，找到给你什么

**能找的**，给片名或给链接都行：

- **网盘分享**：夸克、百度、115、迅雷、阿里、UC、光鸭等网盘的公开分享链接（资源站 + PanSou 的 Telegram 频道索引）
- **磁力 / BT**：BT 检索兜底，直出 magnet，夸克网盘可离线解析
- **字幕**：中英双语、特效、官方简体字幕，含繁体转简体处理

**找到之后你拿到**：

- 一份**验活过的候选清单**：每条标明活 / 死 / 半死，死链直接剔除，不拿死链凑数
- 一份**画质排序与推荐**：杜比 → 分辨率 → 档位 → HDR → 体积，附 DV 标签陷阱提醒
- **转存结果**（夸克）：存进你指定的网盘目录；追更只存新增正片
- **配好的字幕**：编码统一为 UTF-8、时间轴抽样对版后，上传到片源旁边

---

## 支持的网盘

**搜索层面全部支持，自动转存目前只对夸克开箱即用：**

| 网盘 | 找链接 | 自动转存 | 说明 |
|---|---|---|---|
| **夸克网盘** | ✅ | ✅ **开箱即用**（Hermes） | 靠夸克官方 `quarkclouddrive` skill 自动转存 / 追更 / 上传字幕 |
| 百度 / 115 / 迅雷 / 阿里 / UC / 光鸭 | ✅ | ⚠️ 暂不支持 | 抓到链接报给你，转存自己点（或自备对应工具） |
| **磁力 / BT** | ✅ | ✅ 夸克可离线解析 | `mf.py bt` 直出 magnet |

---

## 兼容范围

| 客户端 | 支持程度 | 说明 |
|---|---|---|
| **Hermes Agent** | ✅ 原生完整支持 | 找片 + 字幕 + 可选装夸克官方 `quarkclouddrive` 解锁自动转存 |
| **Claude Code / Cursor 等** | ⚠️ 需自备工具 | 需客户端已配浏览器自动化（如 Playwright MCP / Chrome DevTools MCP）与联网搜索工具；未装夸克 skill 时退化为「验活排序 + 给链接」 |
| **纯终端（不装 Skill）** | ✅ `mf.py` 独立可用 | `rank` / `doctor` / `subcheck` / `pansou` / `bt` / `verify --token-only` 零第三方依赖直接跑 |

---

## 个人配置（更新不冲突）

本 skill 不需要任何 API key。个人偏好集中在一处：复制模板为 `references/personal.md`（已在 `.gitignore` 中忽略，`git pull` 更新不会产生冲突）：

```bash
cp references/personal.md.example references/personal.md
```

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `preferred_netdisk` | `quark` | 目标网盘，可改 `baidu` / `115` / `xunlei` / `aliyun`（非夸克仅报链接） |
| `delivery_dir` | `影视/影视资源` | 转存到网盘哪个目录（需已存在） |
| `subtitle_dir` | `~/Downloads/` | 字幕下载到本机哪个目录 |
| `quality_priority` | 杜比优先 → 分辨率 → Remux > BluRay > WEB-DL > WEBRip > HDTV | 画质排序偏好 |

可选环境变量：`MF_QUARK_CLI`（`quark-drive.cjs` 不在默认路径时指定它）、`MF_PANSOU_URL`（自建 PanSou 实例地址，默认公开实例）。

---

## 命令一览（独立 CLI / 开发者参考）

| 命令 | 干什么 |
|---|---|
| `python3 scripts/mf.py doctor [--net] [--json]` | 环境自检：本机依赖、环境变量、核心站点连通性 |
| `python3 scripts/mf.py verify <链接...> [--token-only] [--json]` | 夸克分享验活：完整模式两层（免登录 token + 夸克 CLI 查版权清理），状态活 / 死 / 半死 / 不确定；`--token-only` 只跑第一层排死链 |
| `python3 scripts/mf.py rank [candidates.json] [--json]` | 按画质排序候选（JSON 从文件或 stdin 输入）：杜比 → 分辨率 → 档位 → HDR → 体积，附 DV 陷阱提醒 |
| `python3 scripts/mf.py subcheck <字幕...> [--to-utf8 [dir]] [--json]` | 字幕质检：编码检测 / 转 UTF-8、固定时间点抽样比对、大陆用语与繁转简判定 |
| `python3 scripts/mf.py pansou <关键词> [--cloud quark] [--limit 15] [--json]` | PanSou 检索：查 Telegram 频道的网盘资源索引 |
| `python3 scripts/mf.py bt <关键词> [--limit 5] [--json]` | BT 磁力兜底检索，直出 title / size / magnet |

跑离线测试（29 个用例，不联网）：

```bash
python3 scripts/test_mf.py
```

`rank` 的真实输出长这样（输入 5 条候选）：

```text
#    RES    TIER     SIZE       TAGS         TITLE
1    2160p  WEB-DL   17.5 GB    DV/Atmos/HDR Dune.2021.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC
2    2160p  Remux    58.0 GB    HDR          Dune.2021.2160p.UHD.BluRay.REMUX.HEVC.DTS-HD.MA
3    1080p  WEBRip   3.2 GB     -            Dune.2021.1080p.WEBRip.x264
4    RES?   HDTV     1.4 GB     -            Dune.2021.HDTV.x264

不可直看（ISO / BDMV / 蓝光原盘，夸克解析不了）：
  - Dune.2021.2160p.UHD.BluRay.BDMV

⚠ 注意 DV 标签陷阱：当前第 1 名（WEB-DL）凭 DV 排在 Remux 之前；请核对实碟是否有 DV，避免流媒体假 DV 压过碟版 Remux。
```

维护者如需「公开仓库 + 本地个人版」双份同步，可用 `scripts/sync.sh`（先 `--dry-run` 预览）；普通用户 `git pull` 更新即可。

---

## 依赖

| 依赖 | 用途 | 必需 |
|---|---|---|
| `python3` | 运行 `scripts/mf.py` 与单测 | ✅ |
| `curl` | 抓网页 / 下载字幕 | ✅（macOS / Linux 自带） |
| `bsdtar` 或 `unrar` / `7z` | 解压字幕 RAR / ZIP | ✅（macOS 自带 `bsdtar`；Linux 装 `libarchive-tools`） |
| `node` + `quarkclouddrive` | 夸克二层验活（查版权清理）与自动转存 | 可选（不装则 `verify` 用 `--token-only`，转存手动） |
| `Pillow`（`pip install pillow`） | 放大字幕站图片验证码供 Agent 识别 | 可选（没有就只能手输验证码） |
| `zhconv`（`pip install zhconv`） | 繁体 ASS 字幕转简体 | 可选（仅处理繁体 ASS 时需要） |
| 浏览器自动化工具 | 抓 SPA 资源站（showpaw / kkpans / zimuku） | 推荐（没有则部分 SPA 站点抓不到） |

**依赖与归属**：找片方法论、字幕流程与 `scripts/mf.py` 属于本仓库；`quarkclouddrive` 是**夸克官方**的第三方 skill，不是本仓库的一部分，本 skill 仅按其 CLI 接口调用。

---

## 暂不支持与已知限制

- **非夸克网盘的自动转存**暂不支持：链接照样找得到、报给你，转存需自己点。
- **部分资源站的人机验证**（如 Cloudflare Turnstile）自动化过不去，只能当判定站由你手动点开。
- **需要注册 / 回复才能看链接的站**，agent 拿不到明文链接。
- **院线新片**（上映 3–4 周内）网盘通常没有高清源，会如实说明，不塞枪版。

上面这些暂不支持的，如果你有意愿打通，非常欢迎你一起来补上——通过文末邮箱联系我，或者直接提 PR 都行。

---

## 免责声明

本仓库**只做检索与转存辅助工具，不托管、不存储任何资源**：只检索公开分享链接，不存储、不上传任何受版权保护的文件。使用者应自行确认内容的合法性与版权状态，并仅用于个人学习研究。

## 许可证

MIT，见 [LICENSE](LICENSE)。© 2026 LeoooWan

## 反馈与漏洞报告

有好的建议、发现了 bug，或者想提个问题，欢迎发邮件到 **wjl3285857571@gmail.com**。涉及安全性的问题也请直接 email 我，不要公开提 issue。另外，暂不支持的那些部分（非夸克网盘自动转存等），如果你有意愿打通，非常欢迎你一起来补上。
