<p align="center"><img src="cohere_gui/assets/app_icon.svg" alt="" width="96"></p>

<h1 align="center">Cohere Transcribe 语音转字幕</h1>

<p align="center">
把音频和视频转成字幕。全部在你自己的电脑上运行，不会上传任何文件。<br>
<a href="README.md">English</a> | <a href="README.zh-TW.md">繁體中文</a> | <b>简体中文</b>
</p>

![结果与导出页](docs/images/results-zh_CN.png)

使用 [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) 语音识别模型。
这是独立的社区项目，并非 Cohere 官方制作。

## 下载与安装（Windows）

> 如需仅加载本机模型，请[从源代码运行本版本](#从源代码运行)。下方链接的上游 Windows 版本可能会自动下载模型。

1. 到[最新版本](https://github.com/nbswords/cohere-transcribe-gui/releases/latest)下载**两个** .zip 文件：`….part1.zip` 和 `….part2.zip`。
2. 两个文件都**解压到同一个文件夹**：在文件上点右键 →“全部解压缩”→ 两次都选同一个目标位置。
3. 打开 `CohereTranscribeGUI` 文件夹，双击 **CohereTranscribeGUI.exe**。
   如果出现“Windows 已保护你的电脑”，点“更多信息”→“仍要运行”。

> 为什么是两个文件？程序约 5 GB，而 GitHub 每个文件最大 2 GB。

| 需要 | |
| --- | --- |
| 系统 | Windows 10 或 11（64 位）。Linux 请看[从源代码运行](#从源代码运行) |
| 显卡 | NVIDIA，显存 8 GB 以上（nano 模型 4 GB），驱动程序 570 版以上。没有也能用 CPU，但慢很多 |
| 硬盘空间 | 约 13 GB。装好后可删除 .zip 文件，剩约 10 GB |

## 功能

- 一次转录多个音频或视频文件（mp3、wav、m4a、flac、mp4、mkv、mov 等）
- 14 种语言，也能自动检测：中文、英语、日语、韩语、西班牙语、法语、德语、意大利语、葡萄牙语、荷兰语、波兰语、希腊语、阿拉伯语、越南语
- 导出 SRT、VTT、TXT、LRC、ASS、SMI
- 卡拉 OK：ASS 逐字变色（PotPlayer、mpv、VLC），LRC 每个字标上时间（foobar2000 等音乐播放器）
- 导出前可以直接修改字幕的文字和时间
- 中文可转成繁体（台湾用语）或简体
- 界面语言：English、繁體中文、简体中文

不支持说话人标记和翻译（模型本身没有这两项功能）。

## 使用方法

![转录页](docs/images/transcribe-zh_CN.png)

第一次转录前，打开 **模型 → 本机文件夹…**，选择完整的 Cohere Transcribe 2.0（2B 或 nano）模型文件夹，其中应包含 `config.json`、权重、处理器和分词器文件以及 `alignment_tokenizer/`。2B 和 nano 选项仅读取本机 Hugging Face 缓存中经过测试的版本。本版本的 **开始转录** 和 **加载模型** 均不会下载模型。

1. **转录**：添加文件（也可以直接拖进窗口），选择语言，点 **开始转录**。
2. 在**结果与导出**中双击修改字幕，勾选格式后导出。所有配置方案共用**输出文件夹**，关闭程序时会保存此设置。留空时，字幕会保存在各自的源文件旁边。
3. **模型**：切换模型或改用 CPU。
4. **设置**（左下角齿轮）：界面语言、浅色或深色外观。

**试听校对（源码版）。** 在**结果与导出**中点一行旁的 ▶，从该行当前的开始时间播放。可以暂停、后退 5 秒、拖动进度条或选择速度（1× 为正常速度）。双击文字或时间即可编辑。首次播放时，程序会从本地文件将转录所用的音轨读入内存，保留开头的延迟。请将原文件保留在原处。切换结果会停止播放。音轨或音频输出不可用时，仍可编辑和导出。

**音轨（源码版）。** 在**转录**中双击文件，或选中文件后点**选择音轨…**。勾选一条或多条音轨。默认使用音轨 1，编号只计算音频流。点**开始转录**时会固定本批次的选择。移除后重新添加文件会恢复默认选择。配置方案不会保存音轨选择。每条音轨都保留自己的时间轴和起始延迟。程序会逐条报告缺失或无法读取的音轨，并继续处理其他音轨。

在**结果与导出**中选择要试听或编辑的音轨。重新转录会更新未编辑的结果。已编辑的结果和带编号的新版本会保留到关闭窗口。**导出当前结果**只导出所选结果，**导出全部**包括所有版本。音轨 1 沿用源文件名，其他音轨使用类似 `talk_track-2.srt` 的名称。第二版会加上 `_v2`。覆盖已有文件前请核对确认提示。

**文件名（源码版）。** 在**结果与导出 → 文件名…** 中输入规则，或点击字段插入。例如 `{source}_{profile}_{date}_{language}_T{track}_v{version}` 依次使用不含扩展名的源文件名、按下开始时选择的配置方案（未选择时为 `manual`）、按下开始时的本地日期（YYYY-MM-DD）、结果语言代码、音轨编号和结果版本。两种编号都从 1 开始。之后切换配置方案不会改变已有结果的信息。

请预览所选结果的文件名。请勿填入文件夹或扩展名，各格式会自动添加扩展名。字段中 Windows 不允许的字符会替换为下划线。同一文件夹内如有重名，后续结果会加上 ` (2)`、` (3)` 等编号，单独导出时也一样。覆盖前请确认路径。点击确定会将所有配置方案共用的规则保存到与 `settings.json` 同一文件夹的 `export-names.json`。选择**恢复默认值 → 确定**可恢复自动添加音轨和版本后缀。

在 Windows 上，完整路径应少于 260 个 UTF-16 代码单元，请避免使用类似 `SYNTHE~1` 的 8.3 短文件名。预览还会检查同一文件夹中的临时文件路径长度。若确认期间目标发生变化，导出将停止。请检查文件后重试。

**手动导出 Gemini 文本（源码版）。** 在**结果与导出**中选择音轨和版本，点击 **Gemini 文本…**。编辑提示词，按需勾选时间戳并预览。预览使用修正后的内容，跳过已清空的行。**保存 UTF-8 文本…** 会在导出名称后加上 `_gemini.txt`。建议名称无效时，请自行输入文件名。请选择本地位置并核对覆盖提示。点击**复制文本**才会将预览复制到剪贴板。程序不会向 Gemini 发送任何内容。自行分享前请检查敏感信息。

点击**提示词另存为…** 为可重复使用的提示词命名。选择模板即可加载、更新、重命名或删除。点击**还原**可放弃草稿并恢复所选模板的提示词。仅模板名称和提示词保存在与 `settings.json` 同一文件夹的 `prompt-templates.json` 中，所有配置方案共用。请勿在要保存的提示词中填写隐私内容。

**本地配置方案（源码版）。** 在**模型**中选择模型或文件夹、计算设备和精度。在**转录**中设置语言、逐字稿风格、静音检测及阈值、中文输出字形和内容类型。点**另存为…**为这组设置命名。点**开始转录**前选择方案。切换方案会保留文件列表、结果、导出选项和应用设置。加载模型和转录期间无法切换方案。

**已修改**表示当前设置与所选方案不同。点**还原**恢复原值，点**更新**并确认后覆盖方案。也可以对所选方案进行**重命名…**或**删除**。退出时会分别保存方案和当前设置。模型文件夹移动后，请在**模型**中重新选择文件夹并更新方案。

小技巧：

- **知道语言就直接选**，结果比自动检测稳定。
- 显存不够，或想要更快，改用 **nano** 模型。
- 旧播放器把中文或日文显示成乱码时，导出编码改选“UTF-8（含 BOM，旧版播放器）”。
- 小声或耳语很多的录音，请保持“跳过静音”关闭（默认就是关闭）。
- **歌曲与卡拉 OK**：“内容”选“歌曲”，拉长音就不会被切成两行；导出 ASS 或 LRC 前打开“逐字时间（卡拉 OK）”。歌声的错字比说话多，导出前请先检查文字。

## 常见问题

| 问题 | 解决方法 |
| --- | --- |
| 本机模型缺失或不完整 | 在 **模型 → 本机文件夹…** 选择完整的模型文件夹。使用缓存时，请检查 **设置 → 模型缓存文件夹**，或直接选择快照文件夹。 |
| 出现“CUDA out of memory” | 关闭其他使用显卡的程序，或在 **模型** 页改用 nano。 |
| 只用 CPU、速度很慢 | 把 NVIDIA 驱动程序更新到 570 版以上。 |
| 进度条停住一阵子 | 通常是笑声或拖长的声音正在重新转录，稍等就会继续。 |
| 其他问题 | 源代码版的 `app.log` 与**设置**页面显示的设置文件在同一文件夹中。 |

## 准确度：与 Whisper 比较

用公开的 FLEURS 朗读录音（每种语言一个 10–14 分钟的长文件）在 RTX 4070 Ti 上测试。错误率越低越好；🥇 表示该栏最佳。

| 模型 | 错误率（英 / 西 / 中 / 日 / 韩） | 速度（实时的几倍） |
| --- | --- | --- |
| Whisper large-v3 | 19.5% / 20.0% / 44.9% / 36.1% / 33.8% | 7 倍 |
| Whisper large-v3-turbo | 12.2% / 4.3% / 10.6% / 13.6% / 17.7% | 48 倍 |
| **Cohere Transcribe 2.0（本程序默认）** | 🥇 **6.4% / 3.5% / 7.5% / 4.4% / 3.4%** | 87 倍 |
| Cohere Transcribe 2.0 nano | 7.1% / 4.1% / 9.4% / 6.4% / 3.7% | 🥇 152 倍 |

Whisper 是用 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 1.1.1（多数 Whisper 程序使用的库）的默认设置运行。
开启跳过静音、或用调校过的 faster-whisper-GUI 设置时，Whisper 在部分语言更好，但英语会差很多（68%）；所有长文件仍是 Cohere 最准。

速度是和录音本身的长度相比：87 倍代表 10 分钟的录音约 7 秒转完。

朗读录音很干净；有噪音、音乐或日常对话时，结果可能不同。测试方法、所有设置和完整数据见 [benchmarks/](benchmarks/README.md)（英文）。

## 从源代码运行

**Windows 已有环境。** 双击 `SDSLocalScribe.cmd` 即可使用同一目录中已准备好的 `.venv`。启动器不会安装任何软件。如需使用单独的环境，请将以下内容保存为源代码目录外的私人 `.cmd` 文件，替换示例路径后双击运行。

```bat
@echo off
setlocal
set "SDSLOCALSCRIBE_VENV=D:\Python environments\Speech"
call "D:\Source code\SDSLocalScribe\SDSLocalScribe.cmd"
```

所有启动方式默认使用独立的 `settings.json`，Windows 位于 `%LOCALAPPDATA%\SDSLocalScribe`，Linux 位于 `~/.config/SDSLocalScribe`。不会导入上游版本的设置。如需单独保存一组配置方案，请在 `call` 前添加 `set "SDSLOCALSCRIBE_CONFIG_DIR=D:\My settings\Speech"`，指定源代码目录外的专用文件夹绝对路径。每个设置文件同一时间只能由一个窗口使用。

**新建环境。** 请在本版本的源代码根目录运行以下命令。需要 git 和 [uv](https://docs.astral.sh/uv/)。

**Windows**（PowerShell；安装 uv：`winget install astral-sh.uv`）：

```powershell
.\setup_env.ps1
.\run_gui.ps1
```

**Linux**（安装 uv：`curl -LsSf https://astral.sh/uv/install.sh | sh`）：

```bash
./setup_env.sh
./run_gui.sh
```

NVIDIA 驱动程序较旧时，安装改用 `-Torch cu126`（Linux：`--torch cu126`）；没有 NVIDIA 显卡用 `cpu`。
Linux 上窗口打不开、错误信息提到 "xcb" 时，运行 `sudo apt install libxcb-cursor0`。

<details>
<summary>给开发者</summary>

- 测试：`.venv\Scripts\python -m unittest discover tests`（Linux：`.venv/bin/python`），不需要模型或 GPU。
- 构建 Windows 发布版：`.\packaging\build_exe.ps1 -Version 1.0.0`，输出到 `dist\`。
- **模型缓存文件夹** 留空时使用 Hugging Face 默认缓存。
- `transformers` 固定在一个测试过的开发版 commit，因为 Cohere Transcribe 2.0 还没进正式版。

| 文件夹 | 内容 |
| --- | --- |
| `cohere_asr/` | 识别引擎（不含界面）：读取音频、切段、模型、重复循环处理、逐字时间、切行、繁简转换、字幕输出 |
| `cohere_gui/` | PySide6 / QFluentWidgets 界面 |
| `benchmarks/` | 准确度比较的脚本 |
| `packaging/` | Windows 发布版的构建 |
| `tests/` | 单元测试 |

</details>

## 许可与致谢

- 本程序源自 CheshireCC 的 [faster-whisper-GUI](https://github.com/CheshireCC/faster-whisper-GUI)，许可为 **AGPL-3.0**（见 [LICENSE](LICENSE)）。
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) 由 Cohere Labs 制作（Apache-2.0），模型文件需另行准备。
- 使用 [PySide6](https://doc.qt.io/qtforpython-6/)、[QFluentWidgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)、[Silero VAD](https://github.com/snakers4/silero-vad)、[OpenCC](https://github.com/yichen0831/opencc-python)。
