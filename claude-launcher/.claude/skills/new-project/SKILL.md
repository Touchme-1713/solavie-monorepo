---
name: new-project
description: 自动创建新项目结构。当 Master 说"新建项目"、"新建项目 xxx"、"新项目 xxx"时触发。
allowed-tools:
  - Bash
  - Write
  - Edit
---

# 🏗️ 新建项目 Skill

## 触发方式

Master 说以下任一关键词时触发：
- "**新建项目** xxx"
- "**新项目** xxx"
- "**创建项目** xxx"

## 执行流程

### Step 1：解析参数

从 Master 的话里提取：
- **项目名**：`Projects/<name>/` 目录名（小写 kebab-case）
- **描述**（可选）：项目一句话说明

如果 Master 没说描述，弹个确认："Master~ 这个项目是做什么的喵？"

### Step 2：创建目录结构

```bash
mkdir -p ~/Projects/<name>/{doc,data}
```

结构：
```
Projects/<name>/
├── README.md      # 项目说明文件（由薇儿生成）
├── doc/            # 配置说明书、设计文档
└── data/           # 运行时数据（按需使用）
```

### Step 3：创建 README.md

README.md 包含：
```markdown
# <项目名>

> <项目描述>

## 目录结构

```
├── doc/    # 配置说明书、设计文档
└── data/   # 运行时数据
```

## 快速开始

<!-- Master 后续补充 -->
```

### Step 4：管家系统登记

在 `Projects/solavie-butler/data/projects.json` 中新增一条项目记录：

```json
{
  "id": "p<YYMMDDHHMMSS>",
  "name": "<项目名>",
  "desc": "<项目描述>",
  "status": "active",
  "created_at": "<ISO 时间戳>",
  "updated_at": "<ISO 时间戳>"
}
```

### Step 5：更新 CLAUDE.md

在 `CLAUDE.md` 末尾的 **项目索引** 章节新增一行：

```markdown
- `<name>/` — <描述>
```

### Step 6：提交 Git

```
git add . && git commit -m "🏗️ 新建项目 <name>：<描述>喵~"
```

## 注意事项

- 项目名统一使用**小写 kebab-case**（如 `claude-local-proxy`）
- 只创建文档结构，不生成项目代码
- 创建完成后向 Master 汇报目录树
