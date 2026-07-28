# 项目规则总则

> **Framework**: test-case-generation-framework
> **License**: MIT

---

## 一、覆盖策略

当 project 层和 global 层规则冲突时：

```
project 层 > global 层
```

具体覆盖关系：

| global 层 | 被 project 层覆盖的文件 | 覆盖方式 |
|-----------|----------------------|---------|
| exception-library.md | 项目知识库/{平台}/api-exception-convention.md | 项目约定完全替代通用异常处理方式 |
| scenario-design-strategy.md | 项目知识库/{平台}/project-rules.md | 项目规则补充到场景检查清单中 |
| scenario-design-strategy.md（检查7） | 项目规则补充到场景检查清单中的子模块类型方向种子 |
| 任何通用假设 | 项目特性/*.md | 平台/设备/机型特定行为替代通用假设 |

## 二、文件未填写时的行为

- 如果 project 层某文件为空或为模板占位符 → 回退使用 global 层的通用规则
- 如果 project 层某文件不存在 → 跳过该维度的检查
- 如果 `国内/` 有值而 `海外/` 为空 → 海外场景标记为「⚠️ 需人工确认海外差异」

## 三、项目知识库的作用范围

### 3.1 知识库结构

```
project/project-knowledge-base/
├── 国内/                       ← 国内 APP 知识库（当前主用）
│   ├── project-overview.md              ← 页面树型结构、布局、跳转关系
│   ├── module-tree.md                   ← 功能模块→子模块层级关系
│   ├── project-rules.md                 ← 业务规则、产品逻辑、数据规则
│   ├── api-exception-convention.md      ← 异常处理方式（Toast/弹窗/内联等）
│   （子模块类型方向种子已整合到 global/3-methodology/scenario-design-strategy.md 检查7）
│
└── 海外/                       ← 海外 APP 知识库（已删除，待后续重新拓展）
    ├── （待拓展）
```

### 3.2 各文件在流程中的使用

| 阶段 | 使用的文件 | 用途 |
|------|-----------|------|
| 阶段 1：需求解读 | project-overview.md | 页面清单辅助判断功能点涉及页面 |
| 阶段 1：需求解读 | module-tree.md | 模块→子模块层级参考，辅助PRD功能模块识别 |
| 阶段 1：需求解读 | scenario-design-strategy.md（检查7） | 子模块类型识别，辅助提取清单中的子模块类型字段 |
| 阶段 2：生成 XMIND | project-overview.md | 页面清单、跳转关系、布局描述 |
| 阶段 2：生成 XMIND | module-tree.md | 模块→子模块层级参考 |
| 阶段 2：生成 XMIND | project-rules.md | 业务规则约束、数据边界值 |
| 阶段 2：生成 XMIND | api-exception-convention.md | 异常场景的预期结果格式 |
| 阶段 2：生成 XMIND | scenario-design-strategy.md（检查7） | 子模块类型→测试方向种子展开 |
| 阶段 2.5：建议补充XMIND | scenario-design-strategy.md（检查7） | 对照子模块类型方向种子检查覆盖度 |
| 阶段 4：生成测试用例 | project-overview.md | 步骤中的页面名和跳转描述 |
| 阶段 4：生成测试用例 | project-rules.md | 预期结果中的业务规则校验 |
| 阶段 4.5：建议补充用例 | scenario-design-strategy.md（检查7） | 对照子模块类型方向种子检查覆盖度 |

### 3.3 知识库优先级

```
project/project-knowledge-base/{平台}/ > global/
```

具体逻辑：
1. 默认使用 `国内/` 知识库
2. 用户指定"按海外 APP 生成"时，使用 `海外/` 知识库
3. 如果平台目录中文件为空 → 回退使用 global/ 层的通用规则
4. 如果平台目录中某文件不存在 → 跳过该维度的检查

## 四、项目特性的作用范围

project/project-features/ 中的信息在以下场景被使用：

| 特性文件 | 何时使用 |
|---------|---------|
| platform-differences.md | 需求涉及国内 APP 和海外 APP 差异时，为差异点生成独立场景 |
| device-differences.md | 需求涉及不同摄像头设备类型（WiFi/低功耗 × 单目/双目/三目）时，生成设备差异场景 |
| model-differences.md | 需求涉及 iOS / Android / 鸿蒙 HarmonyOS 差异时，生成机型差异场景（暂不做区分） |

## 五、国内 vs 海外的差异处理

当需求同时涉及国内和海外时：

1. **共用场景**：页面结构相同的场景，使用默认（国内）知识库
2. **差异场景**：`project/project-features/platform-differences.md` 中列出了差异点，AI 为每个差异点生成独立用例
3. **仅在海外存在的功能**：使用 `海外/` 知识库，场景标记为「海外专有」
4. **仅在国內存在的功能**：使用 `国内/` 知识库，场景标记为「国内专有」
