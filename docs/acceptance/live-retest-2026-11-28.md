# 线上阻断项专项复测

基线：远程 dev `f15f3956507ef98bbca2cbe88fcf10f480d467e7`。日期：2026-11-28。
此前的 [失败记录](final-deployment-verification.json)原样保留。

## 线上文件一致性

`063.json` 独立首次请求返回 HTTP 200，无重定向，9,570 字节，
SHA-256 为 `0b9e7bcdbcde4bf50c37e956d7cb1a85f03886861b14f05b52d05e0b8a8d22fd`，
与本地已验证构建逐字节一致。

完整比较 232 个线上构建文件，包括 manifest、相册总索引、全部 227 份相册详细索引，以及 HTML、JS、CSS，全部一致。
其中 `data/albums/001.json` 首次连接发生 ConnectTimeout（15 秒），有限重试后通过。
每个文件最多 3 次请求，连接/读取超时维持 15/90 秒；HTTP 200 的内容不一致不会当作瞬时网络故障重试。
使用持久连接减少反复建连，所有尝试均写入报告；没有跳过任何文件或模拟响应。

详见 [逐文件及逐次尝试记录](live-retest-pages.json)。
复现命令：

```powershell
python -m scripts.verify_pages --commit <待验证提交SHA> --report .gallery/pages-verification.json
```

## WebKit 相册 002 封面

对 `album-002/001.webp` 进行了三轮全新浏览器上下文测试，每轮分别使用真实页面加载器和同源的原生 Image。
六次均首次通过，无请求失败或 UI 重试。
每次记录 GitHub 302 → Release 附件 200、完整响应体、load 事件、decode 调用和成功事件。
解码尺寸均为 1600 × 2401；响应体 267,292 字节，SHA-256 与详细索引一致。

没有复现图片解码或应用状态处理缺陷，因此没有修改前端程序。
旧失败记录只有跳转及最终未就绪状态，不能据此单独还原其历史网络故障来源；本轮没有尚未恢复的图片加载失败。
诊断日志已去除重定向 URL 的签名查询参数，截图和 trace 保留在被忽略的 `.gallery` 目录，图片不进入 Git。

详见 [HTTP、加载和解码事件](webkit-cover-diagnostic.json)。

```powershell
node scripts/diagnose_webkit.mjs .gallery/webkit-cover-diagnostic.json
```

## 完整线上回归及失败归因

现有 8 个正式用例全部完成，0 跳过、0 最终失败：7 项首次通过，1 项经一次重试通过（报告如实标为 flaky）。
首次失败发生在 WebKit 用例启动阶段的 `apiRequestContext.get('data/albums.json')`，为 TCP 建立连接 ETIMEDOUT；
页面脚本尚未运行，失败原因属于测试客户端网络连接，而非图片解码或应用逻辑。
该用例完整重试一次后通过；首次失败和重试的原始 JSON（含请求日志及错误堆栈）已单独保存，没有覆盖首次失败记录。
该次连接失败的临时截图和 trace 被后续本地测试的同名报告目录覆盖，未作为留存证据；
六次 WebKit 图片专项诊断的独立截图和 trace 均保留。
相册 002 首页用例首次通过。全部现有断言、90 秒图片就绪等待、页面 30 秒失败提示及测试内容保持不变。

详见 [浏览器汇总及首次失败记录](live-retest-browser.json)。
本轮复测中出现的连接超时均已恢复，未留下原因不明且尚未通过的验收项。

## 资源、授权及版本

重新执行全量来源、远程附件和正式索引复核：227 本、11,546 个位置、2,091,270,094 字节，全部通过。
SHA-256、原始名称和顺序、尺寸及附件 uploaded 状态匹配；无空相册、starter、缺失或多余正式资源。
授权见 [README](../../README.md#资源发布授权记录)，档案覆盖固定上游提交，逐册来源和授权引用一致；
公开可访问性和压缩格式未被当作授权依据。本次没有上传、覆盖、删除或重编号图片。

前端 package、lockfile 和 Python 工具版本同步为 1.0.0；[中文 Release Notes](../releases/v1.0.0.md)已准备。
合并和正式发布仍须对应提交的 dev/main CI、Pages 部署及最终线上构建验证全部通过。
