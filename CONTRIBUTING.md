# 开发贡献指南

Node 24+、Python 3.11+；建议在独立 Python 虚拟环境安装依赖。

```powershell
npm ci
python -m pip install -r requirements-dev.txt
npm run dev
```

本地地址 `http://127.0.0.1:5173/chunmomo-gallery/`，部署 base 固定为仓库 Pages 路径。

分支机制：main 为审核后的稳定源码；dev 为集成与经 CI 门禁的公开预览；从 dev 创建
`codex/<topic>` 或其他团队专题分支。功能测试通过后快进/合入 dev；不得将未验证功能直接推 main。
PR、main 合并和程序正式 Release 由维护者单独决定，开发完成不自动执行。
提交遵循 Conventional Commits，例如 `feat: add album viewer`，程序版本遵循 SemVer。
当前 package 0.1.0 为未正式发布的开发版本。资源 album-* 始终为 Pre-release，不提升程序版本。
已经推送的资源标签不移动或复用。

提交前运行：

```powershell
python -m ruff check gallery scripts tests/test_gallery.py
npm run lint
npm run typecheck
python -m unittest discover -s tests -v
npm test
python -m gallery validate public/data
npm run build
npm run build:test
python -m scripts.make_demo --count 15
npx playwright install chromium firefox webkit
npm run test:browser
python scripts/check_git.py
```

集成测试使用独立 integration 构建，普通交互加载本地合成图片，六图并发交付测试访问真实测试 Release。
正式构建使用 `GALLERY_PRODUCTION=1 npm run test:browser`（PowerShell 中用 `$env:GALLERY_PRODUCTION='1'`），
全部图片请求访问真实 Release。两套测试覆盖 Chromium/Firefox/WebKit 与 Chromium 移动设备模拟。
需网络；WebKit 引擎结果不等于真实 Safari，移动模拟不等于真实 iPhone 验收。
`GALLERY_URL` 可指定已部署 Pages 站点进行正式资源测试；测试不写服务器。
测试报告、trace 与截图存于 test-results/ 与 playwright-report/；不提交图片，CI 上传为 artifact。

Gallery CI 顺序执行检查、类型、Python/TS 单测、Schema 漂移、索引校验、构建和浏览器测试。
任一步失败不上传可部署产物，不部署。deploy 只取同一次 check 的 dist artifact。
dev/main push 通过后才部署 Pages；专题分支和 PR 仅检查。
首次启用需把 Pages source 从 legacy branch 调整为 GitHub Actions，github-pages environment
允许 dev 和 main 部署。若将来只希望展示稳定版，将 deploy 条件限制 main，并让 dev 使用独立预览。
可在仓库规则中为 main/dev 配置必需状态 `Validate and test`；当前工作流本身不会绕过维护者合并审核。

保留 LICENSE 和 README 版权说明。代码 MIT 不意味着图片 MIT，新增索引必须带可追溯授权。
不得提交图片/凭据；工具将检查可达 Git 历史中的图片魔数，伪造扩展名也无法绕过。
