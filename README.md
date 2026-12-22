# StarKeep

**把 GitHub 收藏的代码和发布包备份到自己的 Windows 电脑。** 可以从 Star 列表导入，也可以只跟踪几个指定仓库。每次备份都能看到哪些项目更新了，以及它们占了多少空间。

[下载 1zzz 冬至版](https://github.com/easonn1/StarKeep/releases/latest/download/StarKeep-1zzz.exe) · [下载简洁版](https://github.com/easonn1/StarKeep/releases/latest/download/StarKeep.exe) · [查看发布说明](https://github.com/easonn1/StarKeep/releases/latest) · [下载 SHA-256 校验值](https://github.com/easonn1/StarKeep/releases/latest/download/SHA256SUMS.txt)

## 两种外观，一份备份配置

**1zzz 冬至版**从 Logo 的青花瓷碗和金色字样取色。浅色模式用瓷白衬托青花蓝，深色模式用暖金标出当前页面和已开启的仓库。点左下角的模式按钮，侧栏、窗口和托盘图标会一起切换。

![冬至版浅色模式，青花蓝统计栏和金色花蕊](winter_art/preview-light.png)

![冬至版深色模式，深靛蓝底和暖金色开关](winter_art/preview-dark.png)

**简洁版**保留原有的独立统计卡片和彩色仓库标识。两版共用设置、日志和备份目录。切换版本时，请先右键托盘图标选择「退出」，再打开另一个版本。

![简洁版仓库总览](docs/overview.png)

> 截图使用演示数据。应用默认关闭定时备份和自动清理，启动时仅扫描本地目录。

## 第一次备份

1. 下载并运行 `StarKeep-1zzz.exe` 或 `StarKeep.exe`，无需安装 Python。要同步 Git 仓库，请先安装 [Git for Windows](https://git-scm.com/download/win)。只备份发布包时可以取消「同步 Git 仓库」。
2. 打开「备份设置」，选择专用文件夹，填写 GitHub 用户名并保存。若只想备份指定项目，用户名留空，直接在首页添加 `作者/仓库名` 或 GitHub 链接。
3. 点击「同步 Star」预览收藏。取消勾选可以暂停某个项目，不会删除已有文件。**每次备份都会刷新填写账号的 Star，新收藏默认启用。** 如果只想下载少量仓库，推荐使用手动列表。
4. 点击「立即备份」。在「运行日志」查看克隆、快进更新、文件下载和跳过原因。双击仓库行可以打开对应的 GitHub 页面。

## 选择要保存的内容

![备份设置，包括账号、保存位置、下载类型、版本保留数量和定时选项](docs/settings.png)

| 选项 | 适合的场景 |
| --- | --- |
| 同步 Git 仓库 | 在本地阅读源码和查看提交历史。已有仓库只对 origin 上游做快进合并，工作区有改动时跳过合并 |
| Windows x64 安装包 + 源码 ZIP | 日常使用。按文件名识别 x64、amd64、x86_64 或 win64 等标记，可能漏掉未标注架构的通用安装包 |
| 全部附件 + 源码 ZIP | 需要其他平台的安装包、便携版或校验文件，磁盘占用可能明显增加 |
| 仅源码 ZIP | 只保存最新正式发布对应的源码快照 |
| 不下载发布包 | 只同步 Git，不保存安装包 |

**定时备份**按系统本地时间执行。关闭窗口后程序留在系统托盘，右键托盘图标可以退出。程序完全退出或尚未启动时不会定时执行，也不会注册开机启动或修改 Windows 计划任务。任务期间调整的仓库勾选状态从下一次备份生效。

## 管理历史版本

- 在设置里选择全部保留，或保留最近 1、2、3 版。默认保留 2 版。只拉取最新发布，不会补下载早期版本。
- 打开「空间管理 → 检查旧版本」预览可清理的目录，勾选并确认后移入回收站。版本按发布记录中的时间排序。回收站内的文件仍占磁盘空间。
- 自动清理需要单独开启。只有成功备份新发布且通过本地校验后，才会处理同一仓库中带有文件哈希、内容未变的旧版。原脚本生成的无哈希目录仅供手动核对。
- 「查找重复文件」先比较大小，再对同尺寸的发布文件计算 SHA-256。结果仅供核对，不会自动删除。
- 占用统计包含可识别的 Git 仓库和发布目录，按文件大小估算。没有远程源的目录、改名副本和未识别文件不计入。

![深色模式下的 StarKeep 仓库列表](docs/dark.png)

## 本地数据和使用限制

- 默认目录为 `%USERPROFILE%\GitHub Backups`。首次运行如果检测到 `D:\github backup` 里的 `sync_backup.py` 和 `config.json`，会沿用该目录、账号和 SSH 偏好。不会导入旧令牌或启用旧任务。
- 设置和运行日志位于 `%LOCALAPPDATA%\StarKeep`。旧版目录格式为 `仓库名 标签 Latest`，保留其中的 `release_info.json` 才能识别版本。不同作者的同名仓库请分目录备份。
- 面向公开仓库。匿名 API 请求遇到 403 时会尝试本机已登录的 GitHub CLI。也可在启动前设置仅供 GitHub API 使用的 `STARKEEP_TOKEN` 环境变量。不要把令牌、日志或个人配置提交到仓库。
- Git 同步使用普通克隆，未单独归档 Issues、PR、Wiki、子模块和所有 LFS 对象。远程分支分叉时保留本地历史并报告 Git 失败，仍会尝试备份发布包。
- 两个 EXE 均未做代码签名。下载后可在 PowerShell 执行 `Get-FileHash .\StarKeep.exe -Algorithm SHA256`，冬至版请把文件名换为 `StarKeep-1zzz.exe`，与同一版本的 `SHA256SUMS.txt` 比较。

## 从源码运行和打包

在 Windows x64、Python 3.12 和 PowerShell 7 环境下，从仓库根目录运行以下命令。

```powershell
python -m venv tmp/env
$python = '.\tmp\env\Scripts\python.exe'
& $python -m pip install -r requirements.txt
& $python -m unittest -v
& $python app.py
# 从托盘退出后打包
.\build.ps1 -Python $python
# 打包冬至版
.\build.ps1 -Python $python -Winter
```

构建脚本会先运行测试。简洁版生成 `StarKeep.exe` 和 `SHA256SUMS.txt`，冬至版生成 `StarKeep-1zzz.exe` 和 `StarKeep-1zzz.sha256`。冬至版打包后检查两张 Logo 的分辨率和体积，只嵌入 264 × 264 的图标，不包含预览截图。

界面位于 `app.py`，备份和清理由 `engine.py` 管理，`sync.py` 沿用原备份脚本的 Git 和下载逻辑。第三方组件说明见 [notices](notices/README.md)。
