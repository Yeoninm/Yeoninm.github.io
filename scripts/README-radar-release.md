# 公开行情验收候选

工程检查以 ba227c29 为基线。页面候选 [6fe37c67](https://github.com/Yeoninm/Yeoninm.github.io/commit/6fe37c67d80e63fb4016d7438c628d12a91429fd) 基于 cfe59690，保留原页面的显示逻辑。两个分支只供复验。生产配置、访问权限、发布流程和每日数据未改动。

## 记录批准

1. Dot 核对成员、主题、名称、来源、观察时点、预测窗口和首次记录。在仓库外以 `python3 -B scripts/radar_current.py --market US --entry "$ENTRY" --directory "$DATA" --proposal "$PROPOSAL"` 生成待审版本。保留生成时间和完整记录，只在私有目录保存提案。该步骤不更新行情，也不获得批准。
2. 由另一位验收者对照具体证据核实。仅 schema、域名或记录内自行声明 verified 均不足以批准。核对过去的每条记录及新增内容，对规范化后的整个文件计算 SHA-256，按市场登记审核版本、来源提交、核实者和摘要。按键排序、UTF-8、无缩进、不转义中文，数组不重排。内容变更需要重新审核。当前只允许 cfe59690 的三市场内容，以及已经核过的美股和币种旧记录作为回退。摘要绑定可防内容被替换，不能证明来源事实，也不防可信代码被替换。
3. 验收者审核后再更新可信版本的 `assets/radar-current.js` 中 reviewed 对应市场清单和缓存版本，保留旧摘要用于已经保存的回退。Python 从可信工程副本加载同一登记。浏览器联网及写入端仅接受最后一项。严禁从待部署目录直接生成批准清单、把待审 SHA 当批准或以预览代码覆盖线上。正式流程接入前由 Dot 继续原有每日数据更新。
4. 已审核的新版本可在候选数据目录运行 `python3 -B scripts/radar_current.py --market US --entry "$PROPOSAL" --directory "$DATA" --install-reviewed`。验证通过且严格续接上一版才原子替换，不能改写旧历史。每次准备新版本时生产包都需单独验收。没有新版本的自动批准权限。

## 构建后检查

在干净临时目录用 Jekyll 3.10.0、Primer、生产模式及 Pages 兼容插件构建页面候选，站点地址和仓库使用 cfe59690 对应设置。只在临时构建的配置覆盖层排除 scripts、AGENTS.md 和 dot-publish-test-20261220.md。当前本地对照使用离线元数据并固定 build_revision 为 cfe59690090c9c0e86d389fe718e4ae91e2b6931。使用不同构建环境时应先独立检查差异并复核清单。

```sh
python3 -B -m unittest discover -s scripts -p test_radar_current.py
python3 -B -m unittest discover -s scripts -p test_radar_product.py
python3 -B scripts/radar_product.py --data "$CANDIDATE/assets/data" --site "$BUILT_SITE"
```

scripts/radar-release.json 是独立锁定的 120 项清单。每个键为区分大小写的站内相对路径 UTF-8 摘要，值为文件内容摘要。其他页面与 cfe59690 同环境构建逐字节对照，允许变动范围为 market-radar.html、assets 下的 radar.css、radar.js、radar-audit.js、radar-history.js 与 radar-current.js。检查全部产物、每个相对路径及内容，拒绝软硬链接、多出文件、缺文件和字节变动。原模板构建直接包含 scripts 时必须拒绝。仅运行 --data 只能证明记录校验通过。清单只适用已核版本，不能放宽为自动接受新构建。

目前没有在 CI 或 Pages 强制。后续需由所有者批准实际发布设置，按原权限在可信作业中先构建隔离目录，再从独立可信提交读取校验器和清单，检查通过后仅交付同一不可变产物，禁止另行重建。未经批准不切换 Pages 来源，不新增权限。
