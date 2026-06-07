# 🪝 注册状态信号钩子 · 操作指南

## 问题

仪表盘的猫娘状态切换信号（`/tmp/claude-catgirl-state`）没有自动写入，原因是：

- `hooks/hooks.json` 定义了四个钩子事件（UserPromptSubmit→thinking / PostToolUse→working / SessionStart→idle / Stop→idle）
- 但 Claude 的 **settings.local.json** 中没有引用这个 hooks 文件
- 目前靠 fallback 机制（session JSON + CPU 推断）兜底，响应有延迟

## 解决

### 打开文件

```
/Users/clstmleng/Projects/claude-launcher/.claude/settings.local.json
```

### 修改内容

**当前内容（末尾）**：

```json
    ]
  }
}
```

**改为**：

```json
    ]
  },
  "hooks": "hooks/hooks.json"
}
```

### 完整对比

**改前**：
```json
{
  "permissions": {
    "allow": [
      "WebSearch",
      "Bash(...)",
      ...
      "Bash(tmux list-windows *)"
    ]
  }
}
```

**改后**：
```json
{
  "permissions": {
    "allow": [
      "WebSearch",
      "Bash(...)",
      ...
      "Bash(tmux list-windows *)"
    ]
  },
  "hooks": "hooks/hooks.json"
}
```

### 改动说明

- **第 51 行**：`]` 的下一行 `}` 后面加一个逗号 `,`
- **新增一行**：`"hooks": "hooks/hooks.json"`
- 注意 hooks 的路径是**相对于 settings.local.json 所在目录**（即 `claude-launcher/.claude/` 目录的相对路径），所以 `hooks/hooks.json` 是指向 `claude-launcher/hooks/hooks.json`

### 验证

成功后，重新启动 Claude Code 会话时，Claude 会自动读取 hooks 配置。之后每次 Master 提交问题或薇儿使用工具时，仪表盘的猫娘状态就会自动切换喵～
