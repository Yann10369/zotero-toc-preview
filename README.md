# 书页 · 目录识别

[![Zotero 中文社区 · 已收录](https://zotero-chinese.com/badges/listed.svg)](https://zotero-chinese.com/plugins/)
[![syt2 插件市场 · 已收录](https://img.shields.io/badge/syt2%20%E6%8F%92%E4%BB%B6%E5%B8%82%E5%9C%BA-%E5%B7%B2%E6%94%B6%E5%BD%95-24805a?style=flat-square)](https://github.com/syt2/zotero-addons)

**把扫描版教材里的印刷目录变成可点击的多级 PDF 书签。**

Windows · Zotero 10.x · Python 3.12 · 简体中文界面 · 免费开源

[安装指南](#安装) · [下载 XPI](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/zotero-toc-preview.xpi) · [使用说明](#识别和校对) · [English](#english)

有些扫描版教材有完整的目录，Zotero 的大纲里却没有书签，或只列到章。想读「4.2.1 最短路径算法」，还得翻回目录查页码，再算上封面和前言占了几页。

在「书页」里选中目录页，识别、校对并保存，就能从大纲直接跳到小节。例如，原来只有「第 4 章 网络层」一个书签，补全后可以展开到第三级。

```text
第 4 章 网络层
├── 4.1 网络层概述
└── 4.2 路由选择
    ├── 4.2.1 最短路径算法
    └── 4.2.2 距离向量算法
```

如果正文第 1 页在 PDF 第 6 页，目录里标为第 83 页的「4.2.1 最短路径算法」就会跳到 **PDF 第 88 页**。保存前可以预览这一页，确认跳转位置。

## 为什么用「书页」

- **只识别目录页。** 一本 500 页的书，如果目录占 6 页，就只对这 6 页做 OCR。手动打开插件时才启动 Python，无需在后台扫描整本书。
- **保存前预览跳转位置。** 对照目录原图修改标题、层级和页码，再用「跳转预览」确认打开的是目标页面。可以另存副本，也可以更新原件。
- **书签跟着 PDF 走。** 最多支持 6 级书签，直接写入 PDF。把文件复制到其他设备，用支持 PDF 书签的阅读器也能按章节跳转。
- **本地识别，免费开源。** 安装好依赖后，简体中文和英语识别均可离线运行。无需上传书籍或购买 API 服务。项目采用 [MIT 许可](LICENSE)。

最适合**单栏目录**，标题带编号或有规律的缩进，行尾有阿拉伯数字页码。双栏目录、分卷重新编号等情况请先看[适用范围与限制](#适用范围与限制)。

## 安装

仅支持 **Windows 和 Zotero 10.x**，界面为简体中文。除 XPI 外，还需要独立的 **Python 3.12** 环境。已在 Windows 11 x64、Zotero 10.0.11 和 Python 3.12 上测试。

1. 确认系统有 Windows PowerShell 5.1、常规中英文字体和对应语言的 Windows OCR 组件。建议安装简体中文和英语（美国）识别组件。
2. 安装带 Tcl/Tk、pip 和 Python Launcher 的 [Python 3.12](https://www.python.org/downloads/windows/) 64 位版。
3. 下载[依赖清单 requirements.txt](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/requirements.txt)，在下载目录里打开 PowerShell，执行下面两行。安装依赖需要联网，仅首次安装或依赖变更时需要执行。

   ```powershell
   py -3.12 -m venv "$HOME\.zotero-toc"
   & "$HOME\.zotero-toc\Scripts\python.exe" -m pip install --only-binary=:all: -r .\requirements.txt
   ```

4. 下载[插件安装包 zotero-toc-preview.xpi](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/zotero-toc-preview.xpi)。在 Zotero 中打开「工具 → 插件 → 齿轮 → 从文件安装插件」，选择下载的 XPI 文件，无需解压。

完成前 3 步后，也可以从 [Zotero 中文社区的「书页」详情页](https://zotero-chinese.com/plugins/Yann10369/zotero-toc-preview) 下载 XPI，或在 [syt2 插件市场](https://github.com/syt2/zotero-addons/blob/main/doc/README-CN.md) 中搜索「书页」直接安装。

已有独立运行环境时，也可在 Zotero 高级配置中添加字符串 `extensions.zotero.tocOCR.pythonw`，值为已安装依赖的 `pythonw.exe` 绝对路径。只使用你信任的解释器。升级旧测试版时请先完成上面的环境配置。

## 识别和校对

1. 在主窗口打开 PDF，或者在资料库里选中一个已下载的 PDF 附件。点击「工具 → 从目录页生成 PDF 书签…」，也可使用附件右键菜单。
2. 按 PDF 中的实际顺序从 1 开始数页，填写目录起止页和正文第 1 页的位置。例如，目录在第 3 至 5 页，正文第 1 页在第 6 页，则输入 3、5、6。每次可识别 1 至 24 页。
3. 选择简体中文或英语并点击「识别目录」。若有足够多的章标题与原书签匹配，插件将推算页码偏移。请复核正文起始页。
4. 在左侧选中一行，右侧可切换目录原图和跳转预览。黄色行需要核对，红色行必须修正。下方可以修改级别、印刷页和标题，点击「确认本行」或按 Enter 提交。支持插入、删除和撤销。未标记的行也可能有误，建议抽查首尾章节、数字和英文缩写。
5. 首次使用建议选择「另存副本」。选「更新原件」时，插件会在文件所在目录创建临时备份，写入后重新打开 PDF，核对总页数和书签标题、级别与目标页。成功后删除本次备份。替换、校验或清理失败时会提示。需要长期保留旧版本时请自行留存副本。
6. 重新打开 PDF 标签页即可查看大纲。若同一文件正由同步软件或其他编辑器写入，请先等它们完成。

## 适用范围与限制

- 书签按页定位，支持 1 至 6 级。双栏、跨行、严重歪斜、罗马页码或分卷重编页码需要人工处理。正文不会增加可搜索文字层。
- 保存会重建书签。如果原有一级书签指向新书签覆盖范围之前或之后的页面，插件会保留它们。其他旧书签、外部链接及原有页内精确位置可能丢失。对于已经有细致书签的 PDF，请另存副本。插件拒绝写入加密、表单或标记了文档权限的 PDF。请勿用它修改数字签名文档。
- 校验只能确认写入的书签与预览一致。OCR 可能读错标题或页码，请在保存前核对。自动删除临时备份后，插件不提供回滚。
- 插件在本机识别和保存，处理完成后清理临时页面。Zotero 的更新检查和已有文件同步设置仍然有效。

[发布记录](https://github.com/Yann10369/zotero-toc-preview/releases) · [反馈问题](https://github.com/Yann10369/zotero-toc-preview/issues)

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

**Zotero TOC Preview turns a scanned table of contents into clickable, nested PDF bookmarks.**

Many scanned textbooks list every subsection on paper, yet Zotero’s outline shows only chapters or is empty. Select the contents pages, and the plugin uses Windows OCR to read just those pages. If a 500-page book has six contents pages, only six pages go through OCR. Recognition runs locally and works offline after setup. The plugin is free under the [MIT license](LICENSE).

Compare titles, levels and page numbers with the scan, then preview where each bookmark will take you. The bookmarks are saved in the PDF, so they also work in other readers that support PDF bookmarks. Single-column contents with numbered or indented headings and page numbers at the end of each line work best.

### Get started

1. Use Windows and Zotero 10.x. The interface is in Simplified Chinese. Install 64-bit Python 3.12 with Tk, pip and the Python Launcher, plus the Windows OCR language pack for Simplified Chinese or US English.
2. Download [requirements.txt](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/requirements.txt). Open PowerShell in that folder, run the two commands in the [installation section](#安装), then install the [XPI](https://github.com/Yann10369/zotero-toc-preview/releases/latest/download/zotero-toc-preview.xpi) in Zotero.
3. Open a PDF and choose **Tools → 从目录页生成 PDF 书签…**. Enter the first and last contents pages and the position of printed page 1, counting from the first page of the PDF. Choose the OCR language and click **识别目录**.
4. Review the results and save a copy first. Saving rebuilds the bookmark tree. In-place updates create a temporary backup and delete it once the plugin reopens the PDF and verifies the saved bookmarks against the preview. This check cannot catch OCR errors.
