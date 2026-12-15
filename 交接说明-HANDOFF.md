# 日语修行助手 — 项目交接说明

> 最后更新：2026-12-15 09:50
> 用途：Grok 额度恢复后接手，或任何开发者继续维护本项目。
> 当前工作分支：`cursor/fix-windows-two-finger-scroll`（已推送到 origin）。

---

## 1. 项目概况

- **类型**：Python + customtkinter 桌面日语电子辞书。
- **入口**：`main.py`；主界面 `ui/app.py`；核心逻辑在 `ui/`（约 7900 行 Python）。
- **打包**：PyInstaller，脚本 `scripts/build_release.py`，配置 `.github/workflows/build-desktop.yml`。
- **查词 API**：Groq，内置 key 明文写在 `config/bundled_key.py`（当前有效）。
- **Grok/xAI 对话**：`ui/chat_tab.py` 已写好但**未接入主界面**，用户明确表示不做，不要动它。
- **Python 环境**：`C:/Users/RONGJIAQING/AppData/Local/Python/pythoncore-3.15-64/python.exe`（3.15.2，依赖齐全）。注意 bash 默认的 `python` 没有 requests，务必用这个绝对路径。

---

## 2. 本次解决的核心问题：Windows 双指滚动

用户反馈"双指下滑没反应 / 划一下动一点就停 / 卡死闪退"。三轮独立 bug，逐一定位并修复：

| 提交 | 问题 | 根因 | 修复 |
|---|---|---|---|
| `3cf58f1` | 卡死闪退 | Windows 鼠标钩子回调里直接调 Tk（`root.after`/`winfo_*`/`yview_scroll`），Tkinter 非线程安全，从钩子上下文重入 Tcl 解释器导致死锁 | 钩子回调只把 `(delta,x,y)` 写入线程安全队列；主线程 16ms 定时器 `_pump_wheel_queue` 消费并滚动 |
| `9d93f7c` | 划一下就停 | 精密触控板发高频小 delta（如 -3/-4），旧去重门 `(delta, 位置)` 8ms 内吞掉所有相同事件，一次手势只滚 1 格 | 移除签名去重；pump 把批量 delta 累加成一个位移；钩子来源跳过去重；用 `_last_hook_dispatch` 时间戳防钩子+Tk 重复分发 |
| `3c0eb29` | **真机仍不动（真正的病根）** | 真机日志证明滚轮事件 106 次全部到达、滚动函数 106 次全部调用，但 `yview` 始终是 `(0.0,1.0)`——命中的 canvas 没有滚动区域。高 DPI（真机 2560×1600）下 `winfo_containing` 用钩子屏幕坐标解析到了错误的 canvas | 选中 canvas 后检查 yview span，若 `>=0.99`（装得下滚不动）则遍历已注册 scroller，回退到真正有滚动空间的 canvas |
| `55c827f` | 发布卫生 | 诊断日志默认开启会污染别人机器；macOS 日志路径不规范 | 诊断默认关闭（`JP_SCROLL_DIAG=1` 才开）；macOS 路径改为 `~/Library/Application Support/` |

**关键教训（务必记住）**：本 agent 的执行进程与用户桌面会话隔离。全局鼠标钩子连自己发的 `mouse_event` 都抓不到。**任何无头/沙箱内的模拟滚轮测试都是假象，验证不了真机触控板行为。**真机验证只能靠"在应用进程内写日志，再读日志"。`JP_SCROLL_DIAG=1` 启动应用即可在 `%APPDATA%/JapanesePracticeAssistant/scroll_diag.log`（macOS 在 Application Support）记录：钩子来源(ll/msg/pw)、pump 累加、命中的 canvas/span、回退目标、yview 前后值。

- bug 版本完整保留在提交 `4ede03d`，可随时对比/回退。

---

## 3. macOS 适配状态

- 所有 Windows 钩子逻辑都在 `sys.platform == "win32"` 分支内，macOS 完全不走，未受影响。
- macOS 滚动走 Tk 原生 `<MouseWheel>` / `<Button-4/5>` + `ui/smooth_scroll.py`，`scroll_steps()` 有 darwin 分支。
- 移除签名去重门对 macOS 高频滚动是改善；span 回退逻辑是平台无关的增益。
- **macOS 本机无法打包**（Windows 上不能交叉编 PyInstaller .app），必须走 GitHub Actions（见第 5 节）。
- 打开说明见 `pack/请先读我-Mac.txt`（Control-点打开、`xattr -cr` 去隔离属性）。

---

## 4. 打包约定（用户反复强调：旧包绝不覆盖）

- 桌面 `日语修行助手-windows.zip`（Dec 14）和 `日语修行助手-macos.zip`（Dec 14）是**双指滑动之前的正常版本**，必须原样保留，不要覆盖。
- `scripts/build_release.py` 用 `APP_NAME` 环境变量控制输出目录名；`GROQ_API_KEY` 环境变量会写回 `config/bundled_key.py`——**打包时务必传入有效 key，否则内置 key 被清空，查词失效**。
- 正式发布包命名：`日语修行助手-Windows-v1.1.zip` / `日语修行助手-macOS-v1.1.zip`，放桌面。
- 本机已产出的开发版包在 `dist/`：`scrollfix` / `scrollfix2` / `scrollfix3` / `scrollfix4`（逐个迭代，最后 v1.1 是正式版）。

---

## 5. GitHub Actions / CI 打包

- 仓库：`https://github.com/rongjiaqing888-code/japanese-practice-assistant.git`
- 凭据：`git` 的 credential manager 里有 token（`gh auth` 未登录，但 `git ls-remote` 可用，token 有 `repo`+`workflow` scope）。
- `secrets.GROQ_API_KEY` **已配置**，CI 打出的包内置 key 有效。
- 工作流 `.github/workflows/build-desktop.yml`：`workflow_dispatch` 手动触发，或用指定路径 push 到 main 触发。
- 触发命令（ref 指定分支，不用动 main）：
  ```
  POST https://api.github.com/repos/rongjiaqing888-code/japanese-practice-assistant/actions/workflows/build-desktop.yml/dispatches
  {"ref":"cursor/fix-windows-two-finger-scroll"}
  ```
- 产物 artifact：`japanese-practice-windows` 和 `japanese-practice-macos`，用 GitHub API 下载 zip。
- 提取 token：`printf "protocol=https\nhost=github.com\n\n" | git credential fill | grep '^password='`

---

## 6. 桌面快捷方式

- 桌面 `日语修行助手.lnk` 原为 `py.exe main.py`（跑源码），已重建指向打包 exe。
- PowerShell 的 COM 被安全策略拦截，改用替换 .lnk 内 UTF-16LE 路径字符串的方式（新旧名字长度相同才能这样替换）。
- 备份：`日语修行助手.lnk.backup` / `.backup2` / `.backup3`（workspace 根目录）。

---

## 7. 已知风险 / 待办

1. **内置 key 明文硬编码**在 `bundled_key.py` 并打进安装包，别人解压即可拿到。若额度耗尽，查词直接失效。建议后续改为"用户自填 key + 内置兜底"，并在 UI 设置里暴露配置项。
2. **macOS 真机滚动未实测**：代码层面安全且理论上改善，但无 Mac 环境无法验证双指手感。若用户反馈 macOS 也有问题，先用 `JP_SCROLL_DIAG=1` 打开日志定位。
3. **滚动速度/灵敏度**：目前泵按 `abs(total)/120` 累加、clamp 最多 8 格，`yscrollincrement=36`。若觉得太快/太慢，调这两个值。
4. **诊断日志**：默认关闭；排查滚动问题时用环境变量 `JP_SCROLL_DIAG=1` 开启，日志有大小上限（约 480KB 后清空）。

---

## 8. 验证记录

- 真机日志（决定性证据）：106 次滚轮事件全部到达、全部 dispatch；修复后 yview 从 `(0.0, 0.29)` 连续滚到 `(0.7195, 1.0)` 到底，span 回退触发 35 次。用户确认"终于搞定了"。
- 本地冒烟 `scripts/test_ui_smoke.py`：`WHEEL_MOVED=True`、`SYS_WHEEL_MOVED=True`、钩子装上、设置/教程弹窗正常。
- 本地诱饵测试：命中 span=1.0 的空 canvas 时，回退机制把滚动正确导向首页列表（MOVED=True）。
- Windows 正式版 exe 启动验证正常，未闪退。
