# Chunmomo Gallery

一个独立维护的图片整理与浏览项目，旨在提供更加便捷的资源索引、分类管理与浏览体验。

## 项目简介

本项目基于上游仓库进行独立重构，使用 TypeScript + Vite 构建静态前端、Python 管理资源与生成 JSON 索引，图片作为独立附件存放于 GitHub Releases，前端部署于 GitHub Pages。不需要后端、数据库或第三方云存储。

## 浏览与开发

- [在线图库](https://menggou1.github.io/chunmomo-gallery/)：经 CI 验证的 dev 预览，展示已上传并校验的上游相册，不是程序正式发行版。
- 支持相册搜索、排序与分类、按需加载、图片预览和键盘切换、移动端、失败重试、深浅主题、本地收藏与浏览记录。
- 图片资源 Release 使用 Pre-release；程序正式版本使用普通 Release，当前尚未发布程序正式版本。
- 首页只加载相册总索引，详情图片索引按需获取；运行时不查询 GitHub API，不包含写入 Token。

```powershell
npm ci
python -m pip install -r requirements-dev.txt
npm run dev
```

需要 Node 24+、Python 3.11+。本地打开 `http://127.0.0.1:5173/chunmomo-gallery/`。

## 文档与验证

- [架构说明](docs/ARCHITECTURE.md)
- [索引契约与版本机制](docs/INDEX.md)
- [资源管理 CLI 手册](docs/RESOURCES.md)
- [开发、分支与 CI 指南](CONTRIBUTING.md)
- [实施计划](docs/PLAN.md)
- [专题整改验收](docs/acceptance/tool-remediation-2026-11-28.md)
- [历史技术验证](docs/acceptance/2026-11-28.md)

资源管理默认只增不覆盖：上传和逐附件下载 SHA 校验全部成功后才更新索引。
授权见下方记录，来源上游仓库。正式索引不包含合成测试相册。
合成图片与测试索引位于独立的 integration 构建，测试 Release 为 `album-900001/900002`。

```powershell
npm run build:test
npm run test:browser
```

## 资源来源

### 资源发布授权记录

来源：[上游仓库](https://github.com/yanxiangrong/chunmomo)，提交 `a0b06351b2d871ec0e50cfcac251af224487b8f1`。

授权：相册图片可公开再分发，按授权条件不署名。

本项目涉及的图片资源整理自互联网公开可获取的图片，包括但不限于以下上游仓库：

- [yanxiangrong/chunmomo](https://github.com/yanxiangrong/chunmomo)

感谢原仓库维护者及相关创作者的贡献。

## 版权与免责声明

- 本项目仅供个人学习、技术研究与交流使用，不用于商业用途。
- 图片及相关作品的著作权、肖像权等合法权益归相应权利人所有。
- 互联网公开可获取的资源不代表其已获得自由转载或再分发授权。
- 若本项目涉及侵犯您的合法权益，请通过 GitHub Issues 或其他联系方式告知维护者。收到有效侵权通知后，将在 24 小时内删除相关侵权内容。
- 项目源代码的授权与图片资源的授权相互独立，任何代码许可证均不自动适用于第三方图片资源。

请尊重原创，支持正版，并依法合理使用相关资源。
