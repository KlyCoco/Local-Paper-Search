# 协作约定

## 提交信息

使用一行标题，格式为“英文动作短语：中文具体说明”。使用全角冒号，英文用动词开头，中文写明本次改动涉及的功能或行为。

```text
Set up project structure：建立前后端目录并约定首版接口
Add fuzzy search：支持使用同义词检索并返回命中片段
Fix duplicate imports：跳过已导入的相同文件
```

接口的字段、路径或响应发生变化时，在同一提交中更新 [API 文档](docs/api.md)。个人文献、运行生成的数据库和本机环境配置由根目录的 `.gitignore` 排除。
