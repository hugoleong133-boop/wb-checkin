# WorkBuddy 每日签到 · 脱离「电脑常开 + magpie 常开」

三个方案，按「电脑关机也能签」的能力从强到弱排。核心脚本只有一个 `wb_checkin.py`（纯 Python 标准库，零依赖，已在本机对着真实接口实测通过）。

## 方案对比

| 方案 | 电脑关机也能签 | 成本 | 一次配置耗时 | 适用 |
|---|---|---|---|---|
| **A. GitHub Actions 定时** | ✅ | 免费 | ~10 分钟 | 首选，无任何常开设备 |
| **B. VPS / NAS / 树莓派 cron** | ✅ | ¥0~25/月 | ~20 分钟 | 已有常开机器 |
| **C. Windows 定时唤醒** | ❌ 仅睡眠/休眠 | 免费 | 2 分钟 | 只想省电不想关机 |
| D. 把 magpie 整体搬到常开设备 | ✅ | 同 B | 1~2 小时 | 想连聊天也走远端网关 |

**关键约束（必读）**：WorkBuddy 的 `access token` 有效期约 26 天，`refresh token` 是轮换的。
**谁刷新 token，谁就是唯一持有者**。所以：
- 脚本默认**只读 access、不刷新**（安全，不会和 magpie 抢）；
- token 快过期前（脚本会打印「token剩N天」），在电脑上跑一次 `sync-tokens.ps1` 把新 token 推到云端即可；
- 如果你打算电脑**长期不开**，那就让云端脚本用 `--refresh` 自己续，并把该账号**只交给云端**（本地 magpie 不再持有它），避免两边互相把 refresh 刷废。

---

## 方案 A：GitHub Actions（推荐）

### 1. 建私有仓库并推文件

```powershell
cd D:\Ai\DSH\程序\wb-checkin
git init -b main
copy ..\wb_checkin.py .\wb_checkin.py
git add -A; git commit -m "wb checkin"
gh repo create wb-checkin --private --source . --push
```

### 2. 把账号 token 存进 secret（不落盘到仓库）

```powershell
# 用附带的同步脚本，一步生成并写入 secret
.\sync-tokens.ps1 -Repo <你的用户名>/wb-checkin
```

### 3. 手动跑一次验证

```powershell
gh workflow run wb-checkin.yml --repo <你的用户名>/wb-checkin
gh run watch --repo <你的用户名>/wb-checkin
```

之后每天北京时间 00:05、00:40 自动跑两次（幂等），失败 GitHub 会邮件通知仓库 owner。

**注意**
- GitHub 定时任务在高峰期可能延迟几分钟到一小时，签到不要求精确到秒，无影响。
- 仓库连续 60 天无提交，GitHub 会自动停用 schedule；随便一次 commit 或每月跑一次 `sync-tokens.ps1` 即可保活。
- 必须**私有**仓库；secret 里的 token 等价于账号登录态。

---

## 方案 B：VPS / NAS / 树莓派

```bash
# 服务器上（Debian/Ubuntu 例）
sudo mkdir -p /opt/wb-checkin /etc/wb-checkin
sudo cp wb_checkin.py /opt/wb-checkin/
sudo cp accounts.json /etc/wb-checkin/accounts.json
sudo chmod 600 /etc/wb-checkin/accounts.json

# 先手动验证
sudo python3 /opt/wb-checkin/wb_checkin.py --accounts /etc/wb-checkin/accounts.json

# 装 systemd 定时器
sudo cp systemd/wb-checkin.service systemd/wb-checkin.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now wb-checkin.timer
systemctl list-timers | grep wb-checkin
```

测试：`sudo systemctl start wb-checkin.service && journalctl -u wb-checkin -n 30`

不想用 systemd 就一行 cron：

```cron
5 0 * * * /usr/bin/python3 /opt/wb-checkin/wb_checkin.py --accounts /etc/wb-checkin/accounts.json >> /var/log/wb-checkin.log 2>&1
```

`accounts.json` 用本机导出：`python wb_checkin.py --from-magpie --export accounts.json`

---

## 方案 C：Windows 定时唤醒（免费，仅睡眠/休眠）

```powershell
# 管理员 PowerShell
cd D:\Ai\DSH\程序\wb-checkin
.\install-windows-task.ps1
# 卸载：.\install-windows-task.ps1 -Uninstall
```

原理：计划任务勾选「唤醒计算机运行此任务」，00:05 唤醒 → 跑签到 → 系统按原电源计划再次睡眠。**彻底关机无效**（那需要 BIOS RTC 定时开机）。

---

## 方案 D：把 magpie 整体搬到常开设备（架构最干净）

账号 token 只有 magpie 一个持有者，没有任何 token 同步/轮换冲突；本地电脑关机也照常 00:00 签到，本地 DSH 只是连远端网关。

```bash
# 服务器
magpie serve                     # 或 magpie daemon install
magpie accounts add workbuddy    # 或 magpie accounts import <file>
# 用 https + gateway-key 暴露给本机
magpie https on
magpie gateway-key add mypc
```

本地 DSH 的 provider `magpie` 改 `baseURL` 指向服务器、填 gateway-key。改动大，适合你本来就想让 AI 走远端的情况。

---

## 脚本速查

```powershell
python wb_checkin.py --from-magpie                      # 用本机 magpie 凭据签到
python wb_checkin.py --from-magpie --export acc.json    # 导出到别处用（含活 token）
python wb_checkin.py --accounts acc.json                # 用导出文件签到
python wb_checkin.py --accounts acc.json --refresh --save   # 自续期并回写
python wb_checkin.py --accounts acc.json --json         # 机器可读
```

退出码：`0` 成功/已签；`1` 有失败；`3` token 失效需重新导出。

Windows 控制台中文可能乱码，先 `chcp 65001` 或设 `$env:PYTHONIOENCODING='utf-8'`。

---

## 安全

- `acc.json` / secret 里是**可直接登录账号的活 token**。放私有仓库 secret / `chmod 600` 文件，别提交、别外发。
- 泄露即等于账号被盗用；届时在 WorkBuddy 客户端重新登录会让旧 token 失效。
- 脚本只访问 `copilot.tencent.com` 与 `/v2/billing/meter/*`、`/v2/plugin/auth/token/refresh`，无其他外联。
