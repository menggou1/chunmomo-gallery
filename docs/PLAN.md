# 实施计划与边界（2026-11-28）

基线：远程 main `dcae76b38e8b8af3ea006c36739bc16636943bf4`；本地从初始化提交快进同步。
远程原来只有 main，技术验证 Tag `assets-test-v0.0.1`。API 确认仍为 Fork，parent 为
`yanxiangrong/chunmomo`。Pages 原为 main 根目录 legacy 模式。没有读取或写入上游资源。

实施顺序：

1. 从远程 main 建立 dev，再建立 `codex/gallery-foundation` 专题分支；保留版权与 MIT。
2. 建立 Draft-07 v1 契约，Python/AJV 共享，增加跨文件一致性校验。
3. 模块化扫描、编号、授权检查、GitHub 传输、校验和索引发布；本地状态保存恢复信息。
4. TypeScript + Vite 原生 DOM 前端；响应式双主题、按需索引与图片、收藏和历史。
5. 原创合成图片实际上传两个 Pre-release；故障注入、恢复、幂等及多浏览器测试。
6. CI 全门禁；只部署该次 CI 已验证的 dist；dev 为当前预览部署来源，正式版本仍需 main 审核。
7. 文档与验收证据，专题提交，dev 快进至相同提交后推送；不自动创建 PR、合并 main 或发布程序版本。

执行中的新增问题与实际结果记录于 [验收报告](acceptance/2026-11-28.md)。
