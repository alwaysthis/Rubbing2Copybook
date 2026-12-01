# 拓字成帖（Rubbing2Copybook）

> **Development agents:** Before making any changes, read all documents in [.memory/](.memory/README.md) and follow the project guidance. After changes, update the relevant memory documents and [CHANGELOG.md](CHANGELOG.md).

将碑帖拓片制作成可自由排版、适合打印的书法练习字帖。

## 启动

安装 Python 3 后，在项目目录运行：

```powershell
python -m pip install -r requirements.txt
python -m copybook
```

Windows 可以双击 `launch.vbs` 无黑框启动，优先使用项目目录下的 `.venv`。运行 `tools/CreateShortcut.ps1` 可生成带毛笔图标的本地快捷方式。

## 使用流程

1. 新建或打开 `.r2c` 项目。在「编辑 → 拓片」批量导入图片，可通过作品树或翻页按钮切换原片。
2. 自动切分或手绘选框。右键进入后处理，或通过「匹配释文」按阅读顺序批量关联原字。匹配结果先暂存，点「应用并保存」才收录，繁体和异体字原样保存。
3. 在字库搜索原字、作品或拓片。点击眼睛展开预览，点击三点查看全部字例。可逐字勾选或全选后批量删除字例。
4. 在排版页输入练习内容，调整纸张、字格、间距和字例选取策略。可跳过缺字、用系统字体补字或忽略标点。导出 PDF 后按实际大小打印。

`.r2c` 可单独移动或备份，内嵌原片、切分、字例和排版设置。旧版 JSON 项目可读取原目录中尚存的图片，保存后写入项目文件。

## 繁体识别

在字例后处理窗口点「识别释文」，校对候选后再保存。OCR 在本机运行，需要 [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) 和繁体模型 `chi_tra`。程序可使用系统 Tesseract 的语言数据，或从项目根目录的 `.ocr-data/chi_tra.traineddata` 加载模型。模型和用户项目不随仓库分发。

## 许可证

详见 [LICENSE](LICENSE)。界面主题与部分 Qt 控件来自本地 CrystalX 和 UI_repository 的参考实现。
