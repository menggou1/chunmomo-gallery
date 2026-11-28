# 最终资源与索引验收

日期：2026-11-28。基线：dev `a03df355328e2b62f46ffd5a2a0e8c891ca1aedc`。

## 资源结果

| 项目 | 实测结果 |
| --- | ---: |
| 正式相册 / Pre-release | 227 |
| 图片位置 / uploaded 附件 | 11,546 |
| 实际图片容量（字节） | 2,091,270,094 |
| 不同 SHA-256 | 10,492 |
| 缺失、额外、starter 附件 | 0 |
| 空相册、未完整相册 | 0 |
| 正式索引中的合成相册 | 0 |

来源上游仓库，固定提交 `a0b06351b2d871ec0e50cfcac251af224487b8f1`；
授权见 [README](../../README.md#资源发布授权记录)。授权档案覆盖该提交的全部相册，
索引中的来源、授权及署名条件逐册与档案核对；公开可访问性及压缩格式不作为授权依据。

逐张从缓存源文件复核 Git blob SHA、实际格式、宽高、字节数及 SHA-256，
按上游 Markdown 顺序与最终详细索引比较；逐册检查 Release 原始名称、Tag、Pre-release 状态及完整附件集合，
逐附件比较 uploaded 状态、字节数与服务器 SHA-256（缺少摘要时下载验算）。
相同 SHA 的源文件仍保留各自索引位置和独立附件编号，没有为消除重复内容而重编号。
原名称中的容量保留在名称内，统计使用实际 WebP 字节数。

上游原有编号缺口为 `106、124、128、157、211、212、224、232`，未补造相册。
原有 160 份详细索引、168 份已登记编号文件与基线逐字节一致；最终登记册覆盖 227 本相册，
所有索引文件名均与登记册中的 SHA 绑定一致。新增同步 67 本相册、4,377 个图片位置。
本次验收未上传、覆盖、删除或重编号远程附件。

原导入进程已退出；原执行会话没有保留可读取的操作系统退出码。
最终运行检查点记录的 169 本相册、9,219 个图片位置均为 verified，覆盖所有新增同步相册；
另以完整上游清单独立复核全部 227 本、11,546 个位置，通过后将正式检查点标记 complete，待导入列表清空。
运行日志的范围不等于全量资源范围，最终结果以全量复核为准。

机器可读证据：

- [全量上游、附件和索引核对](import-reconciliation.json)
- [远程附件与索引一致性](real-resource-verification.json)
- [编号登记册与进程检查点核对](final-registry-verification.json)
- [最终检查点](../../resources/import-checkpoint.json)
- [完整上游清单](../../resources/upstream-inventory.json)

## 本地回归结果

现有界面、架构和功能保持不变；补充正式浏览器用例对首页总数及详情编号、名称、图片数的断言。

- Python 单元测试：19 通过；TypeScript 单元测试：4 通过。
- Ruff、ESLint、类型检查、JSON Schema / 索引一致性、Schema 漂移检查、正式构建及独立测试构建通过。
- Git 全历史二进制图片检查通过。
- 独立 integration 浏览器测试：28 通过，0 跳过、失败或 flaky。
- 正式完整索引浏览器测试：8 通过，0 跳过、失败或 flaky。
- 浏览器覆盖 Chromium、Firefox、WebKit，以及 iPhone 13 尺寸的 Chromium 移动模拟。
- 覆盖搜索、排序、实际分类、收藏、浏览历史、主题、详情、原图比例、预览、键盘、懒加载、失败重试，
  以及两个独立测试 Release 的六张不同资源并发解码。
- 正式资源浏览器用例直接访问真实 Release 图片，不拦截或替换图片响应；桌面六列及移动无横向溢出检查通过。

[浏览器汇总](final-browser-evidence.json)记录实际执行时间及重试注释。
截图保留于 `test-results/production-{chromium,firefox,webkit,mobile}-{home,theme,album,preview}.png`，
远程 CI 的 browser-evidence artifact 同时保留截图与完整 Playwright 报告；图片不提交 Git。
桌面、移动首页截图已人工检查，首屏显示完整总数及相册网格。

dev、main 的远程门禁须分别检查对应提交的 CI 和 Pages 作业，随后对线上所有索引及构建文件逐字节比较，
并在真实 Pages 地址执行正式浏览器用例。对应运行链接与最终提交由交付结果列出。
移动模拟及 WebKit 测试不等于真机或真实 Safari 测试；此次没有声称完成真机验收。

## 线上验收阻断

dev 资源同步提交 `dc87e330dd4f5ea3a7f1ddb8d80aacae474a101c` 的
[Gallery CI 与 Pages 部署](https://github.com/menggou1/chunmomo-gallery/actions/runs/46146040112)均成功。
但逐文件比较线上完整构建时，连接
`https://menggou1.github.io/chunmomo-gallery/data/albums/063.json`
发生 `requests.exceptions.ConnectTimeout`（连接超时阈值 15 秒）。
该步骤未生成全量成功报告，不能认定线上全部索引与已测试构建一致。
这次失败没有证明文件内容错误，亦不能当作一致性验证通过。

实际 Pages 地址的正式浏览器回归共 8 项：7 项通过、1 项失败，0 跳过或 flaky。
Chromium、Firefox、移动 Chromium 的全部用例以及 WebKit 交互用例通过；
WebKit 首页用例中 `album-002/001.webp` 封面在一次重试后，仍未在 90 秒等待内达到图片解码就绪状态。
Trace 记录原请求与重试请求均收到 GitHub 302 跳转；当前证据不能确定最终图片未就绪的根因。
保留原有超时和成功判定条件，没有重跑以覆盖该失败。
失败截图与 trace 保留在 `test-results/production/runs/production-production-cont-19871-d-compact-required-controls-webkit/`。

因此停止 main 合并，main 保持 `dcae76b38e8b8af3ea006c36739bc16636943bf4`。
未触发新的 main CI 或 main Pages 部署。资源 Release 与已完整验证的正式索引保留，未重传附件。
后续须重新通过线上全量文件比较及浏览器验收，再继续 main 合并和部署验收；没有降低校验标准。
失败及已通过的线上测试结果见 [部署验收记录](final-deployment-verification.json)。
