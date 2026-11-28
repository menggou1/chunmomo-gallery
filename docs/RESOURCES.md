# 资源管理手册

安装 Python 3.11+，在仓库根目录执行 `python -m pip install -r requirements-dev.txt`。
CLI 在仓库内使用 `python -m gallery`，或 editable 安装后的 `gallery` 命令。
图片放在仓库外，或被忽略的 `.test-data` 目录中，绝不能 git add -f 图片。

```text
local-albums/
  023 原有相册名称/
    album.json
    任意原文件名.jpg
    另一张.png
```

`album.json` 必须有以下授权记录；tags 可省略。公开可访问或出现在上游仓库均不构成再分发授权。
维护者必须核实 evidence 的实际依据，工具只能强制字段和明确授权标记，不能替人完成法律核实。

```json
{
  "redistributable": true,
  "source": "作品原始来源",
  "license": "具体授权条件",
  "author": "权利人",
  "evidence": "授权文件或可追溯记录的位置与说明",
  "tags": ["分类"]
}
```

```powershell
python -m gallery scan 'D:/albums/023 原有相册名称' --dry-run
python -m gallery scan 'D:/albums/023 原有相册名称'
python -m gallery sync 'D:/albums/023 原有相册名称' --dry-run
python -m gallery sync 'D:/albums/023 原有相册名称' --target dev --log .gallery/sync.json
python -m gallery rebuild 'D:/albums' --dry-run
python -m gallery rebuild 'D:/albums' --target dev --log .gallery/rebuild.json
python -m gallery validate public/data
python -m gallery verify --log .gallery/verify.json
```

`scan` 提取目录编号、原名、真实编码、尺寸、字节与 SHA。相同 SHA 在同一相册只保留一次，
报告重复源文件；跨相册相同 SHA 报告 sharedHashes，保留各自附件。
非图片文件忽略，无法解码的图片扩展名文件直接报错，不悄悄遗漏。
Dry-run 不认证、不请求网络、不写编号、锁、日志或索引；sync/rebuild 的 dry-run 同样检查授权。
scan 可检查未授权资源，但不会上传。

`sync` 维护单相册并保留其他索引；`rebuild` 以输入根目录中的全体相册为准重建索引。
rebuild 会在 dry-run 汇总 removedFromIndex。若有相册将退出索引，默认阻止执行；只有显式指定
`--allow-prune --confirm menggou1/chunmomo-gallery` 才能进行索引裁剪。执行前务必检查 dry-run 与 Git diff。
它不会删除任何远程附件或 Release。删除源文件后留下编号空洞和远程旧附件。
更改图片内容视为新 SHA，分配新编号，不覆盖旧编号；重命名同一内容不改编号。

编号登记册默认 `resources/registry/{id}.json`，保存 SHA→附件名和从不倒退的 next，不含图片二进制。
**每次资源更新把整个登记册与索引一并提交并备份，包括已经删除图片的 tombstone。**
丢失登记册不能靠现存图片推断曾用过的最大号；停止上传并恢复备份，不要删远程对象解决冲突。
若需要迁移到新机器，先同步 Git 中登记册；使用自定义 --state 时从原机复制备份，先 scan/dry-run，再 verify。
PID 锁为 state 下 `.operation.lock`，崩溃后先确认对应进程已退出，再手工移除锁文件。
不要并行使用不同 state 目录维护同一目标仓库。

工具创建 `album-023` Pre-release，Title 为 `023 原有相册名称`，正文记录授权依据。
已有普通 Release 或 draft 会被拒绝；相同附件先逐字节下载核对 SHA 和大小，匹配则跳过。
相同附件名但不同内容直接停止，绝不 clobber。无删除和覆盖命令，破坏性动作不在 CLI 支持范围内。
已有 Release 标题与本地相册身份不符也会拒绝，避免将同编号相册改作其他作品。
重试瞬时网络/429/5xx，上传超时先重新查询远程附件，避免重复 POST。
分页查询全部附件；失败后非零退出并保留已上传附件/编号，再次运行原命令即可恢复。
已经上传但索引未更新的附件是预期中间状态。

正式索引在整批校验通过后暂存生成、自检并切换。若出现 `data.previous`，先检查当前 data 与
previous 的完整性；恢复完整的一份后再继续，不要让工具静默覆盖恢复材料。
stdout 输出 JSON 汇总，stderr 输出逐附件操作；`--log` 保存无凭据的 JSON 结果。
无内容变化的重复执行保留既有索引字节与 updatedAt，仍会重新校验远程附件。

认证依次读取 GH_TOKEN/GITHUB_TOKEN、`gh auth token`、Git HTTPS credential helper。
Token 仅留进程内，最低需要目标仓库 contents 写权限，不写源码、日志、前端或索引。
GitHub Actions 可用作业级 `github.token`，避免持久化个人令牌。
任何命令的 `--repository` 都是明确目标，默认仅 `menggou1/chunmomo-gallery`，不会访问上游写接口。

合成样例通过 `python -m scripts.make_demo --count 15` 生成，30 个不同 SHA 的原创几何图片，
声明 CC0-1.0；图片二进制留在本地和两个 Pre-release，Git 只记录索引与生成代码。
当前 001/002 是合成测试相册，不声称对应上游同号作品。后续引入上游同号相册前必须先制定
样例退役/编号迁移方案，不能把新作品上传覆盖样例附件。
