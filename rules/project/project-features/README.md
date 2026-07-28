# 项目特性（Project Features）

> 本目录存放项目特定的差异化配置，AI 在生成测试场景时会按需加载。

## 目录结构

```
project-features/
├── README.md                  ← 本文件
├── model-differences.md       ← 机型差异（iOS / Android / 鸿蒙）
├── device-differences.md      ← 设备类型差异（按自己的产品分类填充）
└── platform-differences.md    ← 多平台差异（如国内版 / 海外版）
```

## 使用方式

1. 根据实际项目需求，填充对应的差异文件
2. AI 在生成场景时，如果需求涉及多机型/多设备/多平台，会为差异点生成独立的用例
3. 空文件或未填充的模板 → AI 回退使用 global 层的通用规则

---

> ⚠️ 示例文件 `model-differences.md` 为模板占位，实际使用时填充真实内容。
> 请勿将公司内部产品信息上传至公开仓库。
