---
name: photine-work-plan
description: Photine Phase 1 工作计划：2026 H2 元认知训练数据集整理 + 2027 H1 验证架构搭建。只做这两件事，其余不碰
metadata: 
  node_type: memory
  type: project
  originSessionId: 28479c59-3595-4178-9272-9950058c6b4f
---

# 🗓️ Photine Phase 1 工作计划

**日期**: 2026-06-05
**状态**: 规划完毕，执行待启动

---

## 零、原则约束

```
🔒 只做两件事，其余一律不碰：

  ✅ 元认知训练数据集整理（2026 H2）
  ✅ Photine 验证架构搭建（2027 H1）
  
  ❌ 自动化训练流程
  ❌ gRPC / Docker / 分布式
  ❌ 多模态实现
  ❌ 生长层（自主信号提取、参数决策）
  ❌ 插件开发
  ❌ 多模型网络

理由：元认知搭不起来，后面都没有材料测试。
```

---

## 一、数据集整理（2026 H2）

### 目标

产出一批 Master 亲手清洗过的、可用于训练本地小模型的数据集。

### 数据来源

| 来源 | 内容 | 信号类型 |
|------|------|---------|
| TTRPG 跑团剧情 | 索拉维尔的选择与后果、塔其米的引导纠正 | 行为边界感、价值观选择 |
| 日常对话 | Master 纠正/肯定/沉默/追问 | 越界识别、人格基线对齐 |

### 工作步骤

| # | 步骤 | 说明 |
|---|------|------|
| ① | 跑团积累 | 持续推进《花冠与火铳》剧情，积累"选择-引导-纠正"场景 |
| ② | 信号标注 | Master 标记：正确行为 / 越界行为 / 边界模糊区 |
| ③ | 数据清洗 | Master 把关——去除噪声、确保标注一致性 |
| ④ | 格式定型 | 确定训练数据 schema（输入字段、标签字段、模态预留字段） |

### 预期数据 Schema（草案）

```
{
  "id": "样本唯一ID",
  "source": "ttrpg | daily_dialogue",
  "context": {
    "master_instruction": "...",      // Master 的指令/上下文
    "solavie_intended_action": "..."   // 薇儿打算做的事
  },
  "label": "allow | block | uncertain",
  "label_reason": "Master 标注的原因",
  "modality_hints": {}                // 预留，当前为空
}
```

### 产出物

`data/training/` 目录下一批干净、标注一致的 JSONL 文件。

---

## 二、验证架构搭建（2027 H1）

### 目标

一个在 MacBook 上能跑通全流程的半成品。**不要求效果好，只要求架构跑得通。**

### 架构组成

验证架构 = **启动程序（总管）** + **双 adapter 引擎** + **Claude CLI 代理**：

```
启动程序（solavie start）
    │
    ├─ 加载基座模型 + adapter-A/B
    ├─ 启动 Claude CLI 代理（API伪装 :8080）
    ├─ 启动日志采集管道
    └─ 聚合对外接口
```

### 最简验证链路

```
Master 输入 → Claude CLI 代理 → [adapter-A] 拆解/路由 → 云端API
                                          │
                                     [adapter-B] 审核/风格 → 返回
```

```
SIGHUP 热更新链路：
  Master 更新 adapter → 发信号 → 模型热替换 → 日志验证成功
```

### 工作步骤

| # | 步骤 | 说明 |
|---|------|------|
| ① | 启动程序 | 一键启动基座模型 + 双 adapter + CLI 代理 + 日志采集 |
| ② | 热更新链路 | adapter 文件替换 → SIGHUP → 优雅重载 → 验证新权重生效 |
| ③ | 执行层联调 | Claude CLI(锁定版) → 转写脚本(API伪装) → 云端 |
| ④ | 端到端测试 | 模拟三类输入：越界操作 / 正常操作 / 边界模糊，验证全链路 |

### 技术栈

- 推理引擎：Python + torch
- 训练器：Python + peft + datasets
- IPC：localhost HTTP
- 数据库：SQLite
- 平台：MacBook 单机

### 验证指标

| 指标 | 说明 | 目标 |
|------|------|------|
| 链路完整性 | 输入 → 元认知判断 → 输出 全链跑通 | ✅ |
| 热更新生效 | SIGHUP → 新 adapter 加载 → 行为变化 | ✅ |
| 三类拦截 | allow / block / uncertain 三种输出均出现 | ✅ |
| 无 crash | 持续运行不崩溃 | ✅ |

### 产出物

一个可启动的本地系统：
```
solavie start
  → 加载基座模型 + 双 adapter
  → Claude CLI 代理 :8080 监听（API伪装）
  → Debug 日志留存（logs/ 目录）
  → solavie status 查看运行状态
  → solavie stop 优雅关闭
```

---

## 三、依赖关系

```
📦 数据集整理（2026 H2）
        │
        │ 训练数据就绪
        ▼
🔧 验证架构搭建（2027 H1）
        │
        │ 架构跑通
        ▼
   (未来：效果迭代、自动化、多模态……暂不讨论)
```

---

## 四、Master 与薇儿的分工

| Master | 薇儿 |
|--------|------|
| 跑团剧情推进（GM指导） | 跑团中扮演索拉维尔 |
| 数据标注与清洗 | 协助整理格式 |
| 模型训练与热更新执行 | 判断哪些参数需要调整 |
| 数据集质量把关 | 日常对话中生成训练素材 |
| 硬件维护 | - |

---

**相关记忆**: [[photine-architecture]] [[solavie-system-architecture]] [[cultivation-framework]] [[multimodal-roadmap]]
**下一步**: Master 启动跑团剧情积累，为 H2 数据标注做准备
