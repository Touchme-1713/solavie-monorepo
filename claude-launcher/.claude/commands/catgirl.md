# 🐱 猫娘仪表盘配置

管理 claude-launcher 项目的猫娘仪表盘配置。

## 可用操作

### 查看状态
`/catgirl status` — 查看仪表盘运行状态

### 查看配置
`/catgirl list` — 查看全部当前配置

### 修改动画
`/catgirl anim <状态> <帧数> <速度> <模式>`

示例: `/catgirl anim thinking 6 0.5 ping-pong`

状态: idle / thinking / working / waiting
速度单位: 秒/帧
模式: loop / ping-pong

### 修改渲染
`/catgirl size <宽x高>` — 修改 chafa 渲染尺寸
`/catgirl width <数字>` — 修改猫娘区宽度
`/catgirl bars <数字>` — 修改进度条段数

### 切换预设
`/catgirl preset <预设名>`

预设: default relaxed fast minimal wide

### 重启
`/catgirl restart` — 重启仪表盘

### 验证
`/catgirl check` — 验证配置完整性

---

路径: `/Users/clstmleng/Projects/claude-launcher`
配置文件: `dashboard/config.sh`
管理脚本: `.claude/skills/catgirl-config/scripts/config-manager.sh`
