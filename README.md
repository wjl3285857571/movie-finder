# movie-finder

> 给 AI Agent 的影视资源 + 字幕工作流 skill：**找片源 → 逐条验活 → 按画质排序 → 转存网盘 → 找字幕 → 上传字幕**

配套纯 Python 标准库 CLI（`scripts/mf.py`），把验活、画质排序、环境自检、字幕编码/时间轴比对、PanSou 与 BT 检索下沉成确定性脚本，减少 Agent 出错并节省上下文 token。

[English summary ↓](#english)

---

## 它解决什么问题

找一部想看的片，通常要踩四轮坑：

1. 去好几个资源站搜 → 参数各不相同、有的标着「有效」其实已死链或被版权清理成空壳
2. 挑一个存 → 发现低码 mp4 冒充 4K、或流媒体假 DV 压过碟版 Remux
3. 去字幕站找 → 被验证码拦住、下下来是 GB18030 乱码或台湾繁转简
4. 字幕和片源版本对不上 → 时间轴错位

这个 skill 把这 4 步串成一条流水线，并把机械环节做成 `scripts/mf.py` 命令行工具。

---

## 兼容范围与前置条件（先看这里）

| 客户端 | 支持程度 | 说明 |
|---|---|---|
| **Hermes Agent** | ✅ 原生完整支持 | 找片 + 字幕 + 可选装夸克官方 `quarkclouddrive` 解锁自动转存 |
| **Claude Code / Cursor 等** | ⚠️ 需自备工具 | 需客户端已配浏览器自动化（如 Playwright MCP）与联网搜索工具；夸克自动转存目前仅提供 Hermes 安装命令，未装时自动退化为「验活排序 + 给链接」 |
| **纯终端（不装 Skill）** | ✅ `scripts/mf.py` 独立可用 | `rank` / `doctor` / `subcheck` / `pansou` / `bt` / `verify --token-only` 零第三方依赖直接跑 |

---

## 支持的网盘

**搜索层面全部支持，自动转存目前只对夸克开箱即用：**

| 网盘 | 找链接 | 自动转存 | 说明 |
|---|---|---|---|
| **夸克网盘** | ✅ | ✅ **开箱即用**（Hermes） | 靠官方 [`quarkclouddrive`](#依赖与归属) skill 自动转存 / 追更 / 上传字幕 |
| 百度 / 115 / 迅雷 / 阿里 / UC / 光鸭 | ✅ | ⚠️ 需自备工具 | 抓到链接报给你，转存自己点 |
| **磁力 / BT** | ✅ | ✅ 夸克可离线解析 | `mf.py bt` 直出 magnet，夸克网盘可离线解析 |

---

## 安装

### 方式 1：Hermes Agent

```bash
git clone https://github.com/wjl3285857571/movie-finder.git \
  ~/.hermes/skills/media/movie-finder
```

### 方式 2：Claude Code / Cursor / 其他兼容 Agent Skills 的客户端

把**整个仓库目录**（必须包含 `SKILL.md`、`scripts/`、`references/`，**不要只复制 `SKILL.md`**）放到你客户端的 skills 目录下，目录名保持 `movie-finder`：

```bash
git clone https://github.com/wjl3285857571/movie-finder.git \
  <你的 skills 目录>/movie-finder
```

### 装完第一步：环境自检

```bash
cd <movie-finder 目录>
python3 scripts/mf.py doctor
# 如需顺带测站点连通性：
python3 scripts/mf.py doctor --net
```

### 可选：装夸克官方 skill 解锁自动转存与完整验活

```bash
# Hermes（首次使用会引导扫码授权一次）
hermes skills install quarkclouddrive
```

**不装也能用**：skill 会退化成「找链接 + 排序 + 报给你 + 你自己点」；`mf.py verify` 加 `--token-only` 即可免登录排死链。

---

## 依赖

| 依赖 | 用途 | 必需 |
|---|---|---|
| `python3` | 运行 `scripts/mf.py` 与单测 | ✅ |
| `curl` | 抓网页 / 下载字幕 | ✅（macOS / Linux 自带） |
| `bsdtar` 或 `unrar` / `7z` | 解压字幕 RAR / ZIP | ✅（macOS 自带 `bsdtar`；Linux 装 `libarchive-tools`） |
| `node` + `quarkclouddrive` | 夸克二层验活（查版权清理）与自动转存 | 可选（不装则 `verify` 用 `--token-only`，转存手动） |
| `Pillow`（`pip install pillow`） | 放大字幕站图片验证码供 Agent 识别 | 可选（没有就只能手输验证码） |
| `zhconv`（`pip install zhconv`） | `assrt.net` 繁体字幕转简体 | 可选（仅处理繁体 ASS 时需要） |
| 浏览器自动化工具 | 抓 SPA 资源站（showpaw / kkpans / zimuku） | 推荐（没有则部分 SPA 站点抓不到） |

---

## 个人配置（更新不冲突）

复制模板为 `references/personal.md`（已在 `.gitignore` 中忽略，`git pull` 更新不会产生冲突）：

```bash
cp references/personal.md.example references/personal.md
```

可按需修改：

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `preferred_netdisk` | `quark` | 目标网盘，可改 `baidu` / `115` / `xunlei` / `aliyun` |
| `delivery_dir` | `影视/影视资源` | 转存到网盘哪个目录（需已存在） |
| `subtitle_dir` | `~/Downloads/` | 字幕下载到本机哪个目录 |
| `quality_priority` | 杜比优先 → 分辨率 → Remux > BluRay > WEB-DL > WEBRip > HDTV | 画质排序偏好 |

---

## 脚本：`scripts/mf.py`（纯标准库单文件，可独立用）

`scripts/mf.py` 只依赖 Python 3 标准库，支持 6 个子命令：

### 1. `doctor`：一键自检依赖与站点连通性

```bash
python3 scripts/mf.py doctor
python3 scripts/mf.py doctor --net --json
```

### 2. `verify`：验夸克分享是活 / 死 / 半死

```bash
# 完整两层验活（第一层免登录 token + 第二层夸克 CLI 查版权清理）
python3 scripts/mf.py verify https://pan.quark.cn/s/<hash> [--json]

# 未装夸克 CLI / Node.js 时：只跑第一层免登录排死链（返回 token_ok / dead / unknown）
python3 scripts/mf.py verify https://pan.quark.cn/s/<hash> --token-only
```

- 完整模式五种状态：`alive` / `dead` / `half_dead`（正片被清理、只剩字幕图片）/ `token_ok`（仅 `--token-only`）/ `unknown`（字段拿不到或翻目录失败就不猜）。
- 如 `quark-drive.cjs` 不在默认路径，可通过环境变量 `MF_QUARK_CLI=/path/to/quark-drive.cjs` 指定。

### 3. `rank`：按画质给候选排序

```bash
python3 scripts/mf.py rank candidates.json    # 也可以从 stdin 管道输入 JSON
```

示例 `candidates.json`（每项最少给 `title`，`size` 可选）：

```json
[
  {"title": "Dune.2021.1080p.WEBRip.x264", "size": "3.2G"},
  {"title": "Dune.2021.2160p.UHD.BluRay.REMUX.HDR.HEVC.DTS-HD.MA", "size": "58.02G"},
  {"title": "Dune.2021.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC", "size": "17.5G"},
  {"title": "Dune.2021.HDTV.x264", "size": "1.4G"},
  {"title": "Dune.2021.2160p.UHD.BluRay.BDMV", "size": "90G"}
]
```

真实输出：

```text
#    RES    TIER     SIZE       TAGS         TITLE
1    2160p  WEB-DL   17.5 GB    DV/Atmos/HDR Dune.2021.2160p.WEB-DL.DDP5.1.Atmos.DV.HDR.HEVC
2    2160p  Remux    58.0 GB    HDR          Dune.2021.2160p.UHD.BluRay.REMUX.HDR.HEVC.DTS-HD.MA
3    1080p  WEBRip   3.2 GB     -            Dune.2021.1080p.WEBRip.x264
4    RES?   HDTV     1.4 GB     -            Dune.2021.HDTV.x264

不可直看（ISO / BDMV / 蓝光原盘，夸克解析不了）：
  - Dune.2021.2160p.UHD.BluRay.BDMV

⚠ 注意 DV 标签陷阱：当前第 1 名（WEB-DL）凭 DV 排在 Remux 之前；请核对实碟是否有 DV（如诺兰部分影片实碟无 DV），避免流媒体假 DV 压过碟版 Remux。

可排 4 条，不可直看 1 条
```

排序规则：**杜比优先（DV+Atmos > DV > 仅 Atmos > 无）→ 分辨率（2160p > 1080p > 720p > 未标 > 480p）→ 画质档位（Remux > BluRay > WEB-DL > WEBRip > HDTV > 其他）→ 有 HDR 优先 → 体积大优先**。纯 ISO / BDMV / 非 Remux 蓝光原盘自动分到「不可直看」，但含 `Remux` 字样（如 `4K蓝光原盘REMUX`）正常参与排序。

### 4. `subcheck`：字幕编码检测 / 转 UTF-8 / 时间轴抽样比对 / 用语判定

```bash
python3 scripts/mf.py subcheck sub_a.srt sub_b.srt --to-utf8
```

自动识别 `utf-8` / `gb18030` / `big5`、按时间点抽样判断两份字幕是否同一剪（绝不按序号误判）、识别大陆用语与台湾繁转简并给出推荐。

### 5. `pansou`：查 PanSou TG 频道网盘资源

```bash
python3 scripts/mf.py pansou "电子书关键词" --cloud quark --limit 15
# 支持自定义自建实例（默认公开实例 https://so.252035.xyz）：
MF_PANSOU_URL=https://your-pansou.example.com python3 scripts/mf.py pansou "关键词"
```

### 6. `bt`：磁力兜底检索（`torrentdownloads.me`）

```bash
python3 scripts/mf.py bt "Dune 2021 2160p" --limit 5
```

### 跑离线测试

```bash
python3 scripts/test_mf.py     # 29 个离线用例，不联网
```

### 维护者双份同步脚本（可选）

普通用户直接 `git pull` 更新即可。如果你维护「公开仓库 + 本地个人覆盖版」双副本，可用 `scripts/sync.sh`（默认以脚本所在仓库为源，要求目标目录已有 `references/personal.md`）：

```bash
bash scripts/sync.sh --dry-run   # 预览变更，不写盘
bash scripts/sync.sh             # 自动备份 + 同步 + md5 校验 + 跑单测
```

---

## 依赖与归属

| 部分 | 归属 |
|---|---|
| 找片方法论、字幕流程、`scripts/mf.py` | ✅ 本仓库 |
| `quarkclouddrive`（夸克转存 / 追更 / 上传 / 二层验活 CLI） | ❌ **夸克官方**第三方 skill，仅按 CLI 接口调用 |

---

## 已知限制

- **部分资源站有 Cloudflare Turnstile 人机验证**（如 time1080），自动化过不去，只能当判定站由用户手动点开
- **需要注册/回复才能看链接的站**（kuake5 / suenen / linux.do 等），Agent 拿不到明文链接
- **纯蓝光原盘 ISO / BDMV** 夸克解析差，会主动引导找 Remux 替代
- **非夸克网盘**只报链接，不自动转存
- **院线新片**（上映 3–4 周内）网盘通常无高清源，会如实说明而不是塞枪版

---

## 免责声明

本仓库**只做检索与转存辅助工具，不托管、不存储任何资源**：只检索公开分享链接，不存储、不上传任何受版权保护的文件。使用者应自行确认内容的合法性与版权状态，并仅用于个人学习研究。

## License

MIT

---

<a id="english"></a>
## English

**movie-finder** is an Agent Skill + zero-dependency Python CLI (`scripts/mf.py`) for finding movies/TV resources and matching Chinese/bilingual subtitles.

Pipeline: **search → verify every link → rank by quality → save to netdisk → fetch & verify subtitles → upload**.

- **Zero-dependency CLI (`scripts/mf.py`)**: `doctor` (env check), `verify` (Quark share liveness; supports `--token-only` without Quark CLI), `rank` (Dolby → Resolution → Tier → HDR → Size, with DV-trap warning), `subcheck` (encoding/UTF-8, timestamp sampling, mainland vs. converted-traditional wording), `pansou`, and `bt`.
- **Compatibility**: Native full automation on Hermes Agent (with optional official `quarkclouddrive` skill). Other Agent Skills clients (Claude Code / Cursor) work for search & subtitle workflows when paired with browser automation + web search tools.
- **Install**: Clone the full repo into your agent's skills directory, copy `references/personal.md.example` to `references/personal.md`, and run `python3 scripts/mf.py doctor`.

MIT licensed. Searches public shares only; hosts nothing.
