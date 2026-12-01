# 架构

目标是分离项目读写、字例数据、图像处理、排版几何与 Qt 控件。现阶段部分业务逻辑仍在 app.py；改动时按职责逐步提取，避免为了分层而一次性重写。

以下 Python 模块和 UI 资源位于 copybook/。

| 模块 | 当前职责 |
| --- | --- |
| app.py | 主窗口、三个工作页、项目读写、字例操作、自动区域候选和 PDF 导出 |
| app_menu.py、window_chrome.py | 顶栏菜单、毛笔图标、启动标志和窗口控制 |
| project_tree.py | 作品集、作品和拓片层级，支持复制、移动及删除；树节点保留原片引用 |
| qt_canvas.py | 图片显示、选框绘制、鼠标事件及消息对话框 |
| segmentation.py | 通过亮度投影定位行列，按连通笔画调整候选框 |
| ocr.py | 本地 Tesseract 繁体单字识别和后台任务，优先加载项目 .ocr-data 下的繁体模型 |
| icons.py | 共享 SVG 操作图标；撤销和重做沿用 CrystalX 路径 |
| region_editor.py | 原图区域后处理、透明、自由圈选去污和旋转裁切 |
| library.py | 字库缩略图、搜索、勾选与字例详情 |
| page_render.py | 分页、字形几何及共享字形和文本绘制 |
| layout_panel.py | 页面设置、共享排版坐标、格线与预览 |
| ui_reference/widgets、assets | 从 CrystalX 和 UI_repository 迁移的主题与通用控件资源 |
| launch.vbs、tools/launch_app.pyw | Windows 无黑框入口，优先使用项目 .venv |

.r2c 是自包含项目文件，内嵌原始图片、字例的原图区域与释文、后处理参数及透明 PNG、练习文字和版面设置。旧版 JSON 项目可从原 images 目录读取现存原片。字例裁剪以原始图像像素为准。页面使用毫米，生成 PDF 时才换算为点。项目、导入、导出目录分别由 QSettings 管理，属于用户偏好。
