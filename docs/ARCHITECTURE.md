# 架构

源码和 JSON 索引在 Git；图片只在 Releases；Pages 提供 Vite 静态产物。
浏览器请求路径：`albums.json → albums/{id}.json → GitHub Release 独立附件`。
首页不请求 manifest 或详情索引。相册卡片每次最多 12 本，详情每次最多 12 张；
IntersectionObserver 在视口附近 240px 内才赋予图片地址，同时使用原生 lazy loading 和 async decoding。
大图预览只加载当前图片，不预取整本相册。

模块边界：

| 模块 | 职责 |
| --- | --- |
| `gallery/scanner.py` | 按实际编码识别图片，尺寸、大小、SHA，稳定编号与重复检测 |
| `gallery/github.py` | 认证、分页、重试、非覆盖上传、逐附件下载校验 |
| `gallery/indexer.py` | 合并或重建整棵索引，暂存校验后替换；失败回滚 |
| `gallery/contracts.py` | Schema 与跨文件一致性检查 |
| `src/data.ts` | 读取静态 JSON、运行时契约检查、URL 构造、搜索筛选排序 |
| `src/ui.ts` | 可复用图片状态与重试、DOM 安全构造 |
| `src/storage.ts` | 版本化本地设置；异常存储不会阻塞浏览 |
| `src/main.ts` | 路由、相册与预览交互；异步代次检查阻止旧请求覆盖新页面 |

前端无 GitHub API 调用、登录逻辑、写入凭据或服务端运行依赖。
收藏和最近 50 本相册记录留在设备 localStorage；主题随设备偏好初始化，可手动切换。
关闭浏览器无后台任务；不包含跨设备同步和离线图片缓存。

Python 程序是维护者本地工具，不进入浏览器构建。写操作以 PID 文件锁串行执行。
正式索引只在整个批次上传并逐项下载 SHA 校验通过后更新；上传失败可留下远程未引用附件，
但不会更新索引。再次执行会读取远程附件列表并校验已有项，继续缺项。

本地目录交换期间不供线上读取；Pages 每次部署完整不可变 dist 构建。
索引更新锁依赖共用的 `--state` 目录；多台电脑或多个不同 state 目录之间需要维护者协调。
GitHub 原生限流、区域可达性、浏览器缓存和网络延迟仍影响图片交付；界面提供错误和重试。
