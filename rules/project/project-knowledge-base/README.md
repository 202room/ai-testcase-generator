# 项目知识库（Project Knowledge Base）

> 本目录存放具体项目的知识库文件，供 AI 按需加载，实现「测什么」的项目特定配置。

## 目录结构

```
project-knowledge-base/
├── README.md                    ← 本文件
├── your-project/                ← 替换为你的项目名
│   ├── project-overview.md      ← 项目概述：模块-页面清单、页面布局、跳转关系
│   ├── project-rules.md         ← 项目规则：业务规则、产品逻辑、数据规则
│   ├── api-exception-convention.md ← 接口异常约定：各模块异常处理方式
│   ├── module-tree.md           ← 模块树：完整的功能模块层级关系
│   ├── module-tree-summary.md   ← 模块树摘要：速查版
│   └── requirement-index.md     ← 需求索引：需求关键词 → 模块的映射索引
└── another-project/             ← 可扩展多个项目
    └── ...
```

## 使用方式

1. 在本目录下创建以项目名命名的子目录
2. 按照上述结构填充项目知识库文件
3. AI 会在解读需求后，通过 `requirement-index.md` 识别涉及的功能模块，按需加载对应原文段落

## 设计原则

- **全局规则** (`rules/global/`) 定义方法论 —— 跨项目通用
- **项目知识库** (`rules/project/`) 定义被测对象 —— 项目特定
- 两者分离，使框架可复用于不同项目

---

> ⚠️ 示例：上方的 `your-project/` 为占位模板，实际使用时替换为真实项目名并填充内容。
> 请勿将公司内部产品信息上传至公开仓库。
