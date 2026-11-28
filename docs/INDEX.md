# JSON 数据契约 v1

规范的可执行定义在 `schemas/*.schema.json`，生成器 `scripts/generate_schemas.py`。
Draft-07，所有字段明确必填且拒绝未知字段。`schemaVersion` 为整数 1；客户端拒绝未知版本并提示，
不尝试容错解释未来数据。破坏性变更提升 schemaVersion 并同步客户端；应用版本遵循独立 SemVer。

| 文件 | 字段 |
| --- | --- |
| `manifest.json` | schemaVersion、updatedAt（UTC）、repository（owner/repo）、albumCount、imageCount、uniqueImageCount、totalBytes |
| `albums.json` | schemaVersion、updatedAt、repository、albums（摘要数组） |
| `albums/{id}.json` | schemaVersion、摘要所有字段、images |
| 相册摘要 | id、name（原始名称）、releaseTag、cover（附件名）、imageCount、totalBytes、tags、provenance |
| 图片 | filename、order、width、height、bytes、sha256、format |
| provenance | redistributable（必须 true）、source、license、author、evidence（授权依据） |

ID 是保留原编号的数字字符串，至少三位，Release Tag 为 `album-{id}`。
附件为至少三位的单相册唯一编号加真实扩展名，支持 jpg/png/webp/gif/avif。
order 为显示顺序，与稳定附件编号独立；调整顺序不重命名已发布附件。SHA 为小写 64 位十六进制。
宽高为原文件像素，大小为字节。封面必须是清单内附件。

```text
https://github.com/{repository}/releases/download/{releaseTag}/{filename}
```

Python 校验摘要与详情、计数/容量/唯一 SHA 总计、重复相册/图片编号、格式/顺序、孤立 JSON
及 manifest/catalog 仓库和生成时间一致性。浏览器独立校验总索引 Schema、重复相册、标签，
进入详情时校验 Schema、摘要一致性、重复编号、格式与计数容量；跨相册全量校验留给 CI，避免首页加载所有索引。

执行 `python -m gallery validate public/data`。CI 同时检查生成器输出是否漂移。
空图库允许 albums 为空，manifest 各总数为零；单个相册必须至少一张图片。
索引不得手工录入尚未上传或校验失败的资源。
