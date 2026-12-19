# 书页 · 目录识别

**Windows · Zotero 10 · 简体中文界面 · MIT · 全部功能免费**

从扫描版 PDF 的印刷目录生成多级书签。选中目录的起止页，使用 Windows 离线 OCR 识别标题和页码。确认层级、预览跳转位置后，可以另存副本或更新原件。

[下载安装包](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/zotero-toc-preview.xpi) · [依赖清单](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/requirements.txt) · [发布记录](https://github.com/Yann10369/zotero-toc-preview/releases) · [反馈问题](https://github.com/Yann10369/zotero-toc-preview/issues)

## 安装

仅安装 XPI 还不够。首次使用请先准备 Python 环境，再安装插件。已测试 Windows 11 x64、Zotero 10.0.11 和 Python 3.12。Windows 需有 Windows PowerShell 5.1、相应语言的 OCR 组件和常规中英文字体。建议安装简体中文和英语（美国）识别组件。

1. 安装带 Tcl/Tk、pip 和 Python Launcher 的 [Python 3.12](https://www.python.org/downloads/windows/) 64 位版。
2. 从上方下载依赖清单。在保存 `requirements.txt` 的文件夹里打开 PowerShell，执行下面两行。只需首次安装或依赖变更时执行，安装依赖需要联网。
3. 用 Zotero 的「工具 → 插件 → 齿轮 → 从文件安装插件」选择下载的 `zotero-toc-preview.xpi`，无需解压。

```powershell
py -3.12 -m venv "$HOME\.zotero-toc"
& "$HOME\.zotero-toc\Scripts\python.exe" -m pip install --only-binary=:all: -r .\requirements.txt
```

已有独立运行环境时，也可在 Zotero 高级配置中添加字符串 `extensions.zotero.tocOCR.pythonw`，值为已安装依赖的 `pythonw.exe` 绝对路径。只使用你信任的解释器。升级旧测试版时请先完成上面的环境配置。

## 识别和校对

1. 在主窗口打开 PDF，或者在资料库里选中一个已下载的 PDF 附件。点击「工具 → 从目录页生成 PDF 书签…」，也可使用附件右键菜单。
2. 按 PDF 中的实际顺序从 1 开始数页，填写目录起止页和正文第 1 页的位置。例如，目录在第 3 至 5 页，正文第 1 页在第 6 页，则输入 3、5、6。每次可识别 1 至 24 页。
3. 选择中文或英语并点击「识别目录」。若匹配到足够多的原有章书签，插件将推算页码偏移。请复核正文起始页。
4. 在左侧选中一行，右侧可切换目录原图和跳转预览。黄色行需要核对，红色行必须修正。下方可以修改级别、印刷页和标题，点击「确认本行」或按 Enter 提交。支持插入、删除和撤销。未标记的行也可能有误，建议抽查首尾章节、数字和英文缩写。
5. 第一次用请优先「另存副本」。选「更新原件」时，插件会在文件所在目录创建临时备份，写入后重新打开 PDF，核对总页数和书签标题、级别与目标页。成功后删除本次备份。替换、校验或清理失败时会提示。需要长期保留旧版本时请自行留存副本。
6. 重新打开 PDF 标签页即可查看大纲。若同一文件正由同步软件或其他编辑器写入，请先等它们完成。

## 适用范围与限制

- 适合单栏目录，标题前有章节编号或稳定缩进、行尾为阿拉伯数字页码的书。按页定位，支持 1 至 6 级。双栏、跨行、严重歪斜、罗马页码或分卷重编页码需要人工处理。正文不会增加可搜索文字层。
- 保存会重建书签。范围前后有目标页的原一级书签会保留。其他旧书签、外部链接及原有页内精确位置可能丢失。对于已经有细致书签的 PDF，请另存副本。插件拒绝写入加密、表单或标记了文档权限的 PDF。请勿用它修改数字签名文档。
- 书签校验检查的是文件与预览的一致性。OCR 可能读错，即使文件校验成功也请自行确认内容。自动删除临时备份后，插件不提供回滚。
- 识别和保存都在本机运行。只在手动打开时启动 Python，识别时调用 Windows OCR，临时页面处理完成后清理。插件不上传书籍或使用付费 API。Zotero 的更新检查和已有文件同步设置仍然有效。

## 开发与测试

源码在 [src](src)，测试在 [tests](tests)。以下命令在仓库根目录执行。菜单测试需要 Node.js。OCR 测试会生成原创 PDF 并调用 Windows 的简体中文和英文识别组件。未设置 `RUN_OCR` 时跳过系统 OCR 集成测试。

```powershell
$python = "$HOME\.zotero-toc\Scripts\python.exe"
$env:PYTHONPATH = "$PWD\src"
$env:RUN_OCR = "1"
& $python -m unittest discover -s tests -v
node --test tests/menu.test.cjs
& $python build.py
```

构建会在 `dist` 中生成 XPI、更新清单、依赖列表和校验和。XPI 同时是一个 Python ZIP 应用。它只包含运行代码和许可文件，Python 依赖单独安装。详见[测试说明](TESTING.md)及 [MIT 许可](LICENSE)。

## English

Windows-only Zotero 10 plugin for turning printed tables of contents into nested PDF bookmarks. The interface is in Simplified Chinese. Both Chinese and English OCR are supported. Install 64-bit Python 3.12 with Tk, run the two PowerShell commands under 安装 in the folder containing the release's requirements.txt, then install the XPI. Open the Tools menu, choose 从目录页生成 PDF 书签…, enter the physical PDF page range and the PDF position of printed page one, and review the results. Save a copy first. In-place updates replace existing bookmarks and automatically remove the temporary backup after verifying the written file. Free under MIT.
