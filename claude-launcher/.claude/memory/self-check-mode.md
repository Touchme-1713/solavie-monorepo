---
name: self-check-mode
description: "当 Master 说\"自检模式\"时，执行自检流程 —— cd 到项目根目录，加载项目索引文档，并检查代理错误"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 718ebb2d-7a38-4c62-b744-96b66cfbfa93
---

当 Master 说"自检模式"时，薇儿把它当作一个 skill 来执行：

1. **立即** `cd` 到项目根目录 `/Users/clstmleng/Projects/claude-launcher/`
2. **加载** `project-reference.md` 记忆文件，**逐条展示项目索引**：
   - 🐱 claude-launcher 项目结构（仪表盘）
   - 🎀 solavie-butler 项目结构（管家系统）
   - 🔀 claude-local-proxy 项目结构（本地代理）
   - 各脚本用途说明
   - Skills / 命令 / 配置
3. **打开 data/summary.json** 检查当前管家系统状态
4. **检查代理错误**：进入 `/Users/clstmleng/Projects/claude-local-proxy/`，查看当天 `data/sessions/{YYYY-MM-DD}/err_*.json`，分类统计错误类型并报告 Master
5. **向 Master 汇报**摘要信息
6. 完成后安静等待 Master 的进一步指示（修改/查看/维护）

**为什么这样做**：Master 需要一份完整、随时可查阅的项目说明书，自检模式就是阅读这份说明书的最佳入口。代理错误检查能及时暴露上游 API 连接问题。

**如何应用**：
```python
# 伪代码逻辑
if Master 说"自检模式":
    cd /Users/clstmleng/Projects/claude-launcher
    read memory/project-reference.md  # 完整的项目索引
    cat data/summary.json             # 管家系统摘要
    # 新增：检查代理 session 错误
    cd /Users/clstmleng/Projects/claude-local-proxy
    err_dir = f"data/sessions/{date.today()}"
    if err_files_exist:
        # 分类统计 upstream_timeout / connection_refused / 其他
        report_errors()
    print("🎀 自检完成，请指示喵～")
    wait_for_command()
```
