# `ace5pro-pps5a-ko` 研究归档仓库规范（AGENTS.md）

- **仓库定位**：一加 Ace 5 Pro（`PKR110` / GKI `6.6.118`）原厂 3A DTBO 免改分区解锁 5A PPS 的早期受控可逆内核写入 PoC 研究存档（`v0.4`，**已归档 / 停止功能更新**）。
- **日常接替项目**：
  - 免改分区日常使用 55W PPS 与闭环恒压控充：请统一指引至主力模块 **梦华萤律 · Menghua Tempo**（`Menghua-ovo/menghua-tempo`，原「梦华 Ace 5 Pro 工具箱」，已内置动态反解单点 OCP 对齐方案 Hook G）；
  - 硬件级修改 Ace 5 Pro DTBO 解锁满血 5A PPS 阶梯、公版 UFCS 7A 与双模式刷新率超频：请指引至离线分区工具 **萤律 DTBO**（`Menghua-ovo/ace5pro-dtbo-tweaker`）。

## 硬约束与归档红线

1. **非 GitHub Archived 可读写归档规范**：
   - 仓库永久保持 `isArchived: false`，通过 GitHub About `⚠️ 已归档（停止更新）｜...` 前缀与 `README.md` 顶部 `[!WARNING]` 横幅声明归档与接替主仓 **梦华萤律（`Menghua-ovo/menghua-tempo`）**。
   - 不拆分 `ARCHIVE.md`，不删改 `src/`、`legacy/`、`scripts/`、`docs/` 中的既有研究代码、25 项写入表与实测报告。
2. **纯源码无闭源二进制红线**：
   - 严禁向仓库提交任何厂商闭源 `.ko`、完整 DT/DTBO 镜像、未脱敏 `raw/` 日志或预编译刷机包。
3. **共存安全红线**：
   - 本仓库 PoC 严禁与 **梦华萤律**（`cvchg.ko`）或上游 `op13-cvchg` 同时加载（会触发邻域金丝雀熔断与脏原值回滚冲突）。
4. **操作红线**：
   - 未经梦华sensei明确确认，严禁修改源码、执行 `git commit` / `git push` 或在真机加载测试。
