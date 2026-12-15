<p align="center"><img src="cohere_gui/assets/app_icon.svg" alt="" width="96"></p>

<h1 align="center">Cohere Transcribe 語音轉字幕</h1>

<p align="center">
把音訊和影片轉成字幕。全部在你自己的電腦上執行，不會上傳任何檔案。<br>
<a href="README.md">English</a> | <b>繁體中文</b> | <a href="README.zh-CN.md">简体中文</a>
</p>

![結果與匯出頁](docs/images/results-zh_TW.png)

使用 [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) 語音辨識模型。
這是獨立的社群專案，並非 Cohere 官方製作。

## 下載與安裝（Windows）

> 如需只載入本機模型，請[從原始碼執行本版本](#從原始碼執行)。下方連結的上游 Windows 版本可能會自動下載模型。

1. 到[最新版本](https://github.com/nbswords/cohere-transcribe-gui/releases/latest)下載**兩個** .zip 檔：`….part1.zip` 和 `….part2.zip`。
2. 兩個檔都**解壓縮到同一個資料夾**：在檔案上按右鍵 →「全部解壓縮」→ 兩次都選同一個目的地。
3. 打開 `CohereTranscribeGUI` 資料夾，雙擊 **CohereTranscribeGUI.exe**。
   如果出現「Windows 已保護您的電腦」，按「其他資訊」→「仍要執行」。

> 為什麼是兩個檔？程式約 5 GB，而 GitHub 每個檔案最大 2 GB。

| 需要 | |
| --- | --- |
| 系統 | Windows 10 或 11（64 位元）。Linux 請看[從原始碼執行](#從原始碼執行) |
| 顯示卡 | NVIDIA，顯示記憶體 8 GB 以上（nano 模型 4 GB），驅動程式 570 版以上。沒有也能用 CPU，但慢很多 |
| 硬碟空間 | 約 13 GB。裝好後可刪掉 .zip 檔，剩約 10 GB |

## 功能

- 一次轉錄多個音訊或影片檔（mp3、wav、m4a、flac、mp4、mkv、mov 等）
- 14 種語言，也能自動偵測：中文、英文、日文、韓文、西班牙文、法文、德文、義大利文、葡萄牙文、荷蘭文、波蘭文、希臘文、阿拉伯文、越南文
- 匯出 SRT、VTT、TXT、LRC、ASS、SMI
- 卡拉 OK：ASS 逐字變色（PotPlayer、mpv、VLC），LRC 每個字標上時間（foobar2000 等音樂播放器）
- 匯出前可以直接修改字幕的文字和時間
- 中文可轉成繁體（台灣用語）或簡體
- 介面語言：English、繁體中文、简体中文

不支援說話者標記和翻譯（模型本身沒有這兩項功能）。

## 使用方式

![轉錄頁](docs/images/transcribe-zh_TW.png)

第一次轉錄前，開啟 **模型 → 本機資料夾…**，選擇完整的 Cohere Transcribe 2.0（2B 或 nano）模型資料夾，其中應包含 `config.json`、權重、處理器和分詞器檔案以及 `alignment_tokenizer/`。2B 和 nano 選項只讀取本機 Hugging Face 快取中經過測試的版本。本版本的 **開始轉錄** 和 **載入模型** 均不會下載模型。

1. **轉錄**：加入檔案（也可以直接拖進視窗），選擇語言，按 **開始轉錄**。
2. 在**結果與匯出**中按兩下修改字幕，勾選格式後匯出。所有設定檔共用**輸出資料夾**，關閉程式時會儲存此設定。留空時，字幕會存在各自的原始檔案旁邊。
3. **模型**：切換模型或改用 CPU。
4. **設定**（左下角齒輪）：介面語言、淺色或深色外觀。

**試聽校對（原始碼版）。** 在**結果與匯出**中按一行旁的 ▶，從該行目前的開始時間播放。可暫停、退回 5 秒、拖曳進度列或選擇速度（1× 為正常速度）。按兩下文字或時間即可編輯。首次播放時，程式會從本機檔案將轉錄所用的音軌讀入記憶體，保留開頭的延遲。請將原始檔案保留在原處。切換結果會停止播放。音軌或音訊輸出無法使用時，仍可編輯及匯出。

**音軌（原始碼版）。** 在**轉錄**中按兩下檔案，或選取檔案後按**選擇音軌…**。勾選一或多條音軌。預設使用音軌 1，編號只計算音訊串流。按**開始轉錄**時會固定這批檔案的選擇。移除後重新加入檔案會恢復預設選擇。設定檔不會儲存音軌選擇。每條音軌都保留自己的時間軸與起始延遲。程式會逐條回報遺失或無法讀取的音軌，並繼續處理其他音軌。

在**結果與匯出**中選擇要試聽或編輯的音軌。重新轉錄會更新未編輯的結果。已編輯的結果和有編號的新版本會保留到關閉視窗。**匯出目前結果**只匯出所選結果，**匯出全部**包含所有版本。音軌 1 沿用原始檔名，其他音軌使用類似 `talk_track-2.srt` 的名稱。第二版會加上 `_v2`。覆寫現有檔案前請核對確認提示。

**檔名（原始碼版）。** 在**結果與匯出 → 檔名…** 中輸入規則，或按一下欄位插入。例如 `{source}_{profile}_{date}_{language}_T{track}_v{version}` 依序使用不含副檔名的原始檔名、按下開始時選取的設定檔（未選取時為 `manual`）、按下開始時的本機日期（YYYY-MM-DD）、結果語言代碼、音軌編號及結果版本。兩種編號都從 1 開始。之後切換設定檔不會改變既有結果的資訊。

請預覽所選結果的檔名。請勿填入資料夾或副檔名，各格式會自動加上副檔名。欄位中 Windows 不允許的字元會換成底線。同一資料夾內若有重名，後續結果會加上 ` (2)`、` (3)` 等編號，單獨匯出時亦同。覆寫前請確認路徑。按下確定會將所有設定檔共用的規則儲存到與 `settings.json` 同一資料夾的 `export-names.json`。選擇**還原預設值 → 確定**可恢復自動加上音軌和版本後綴。

在 Windows 上，完整路徑應少於 260 個 UTF-16 程式碼單元，請避免使用類似 `SYNTHE~1` 的 8.3 短檔名。預覽也會檢查同一資料夾中的暫存檔路徑長度。若確認期間目標發生變更，匯出將停止。請檢查檔案後再試一次。

**手動匯出 Gemini 文字（原始碼版）。** 在**結果與匯出**中選取音軌和版本，按一下 **Gemini 文字…**。編輯提示詞，視需要勾選時間標記並預覽。預覽使用修正後的內容，跳過已清空的行。**儲存 UTF-8 文字…** 會在匯出名稱後加上 `_gemini.txt`。建議名稱無效時，請自行輸入檔名。請選擇本機位置並核對覆寫提示。按一下**複製文字**才會將預覽複製到剪貼簿。程式不會向 Gemini 傳送任何內容。自行分享前請檢查敏感資訊。

按一下**另存提示詞…** 為可重複使用的提示詞命名。選取範本即可載入、更新、重新命名或刪除。按一下**還原**可捨棄草稿並回復所選範本的提示詞。僅範本名稱和提示詞儲存在與 `settings.json` 同一資料夾的 `prompt-templates.json` 中，所有設定檔共用。請勿在要儲存的提示詞中填寫隱私內容。

**本機設定檔（原始碼版）。** 在**模型**中選擇模型或資料夾、運算裝置和精度。在**轉錄**中設定語言、逐字稿風格、靜音偵測及門檻、中文輸出字形和內容類型。按**另存為…**為這組設定命名。按**開始轉錄**前選擇設定檔。切換設定檔會保留檔案清單、結果、匯出選項和應用程式設定。載入模型和轉錄期間無法切換設定檔。

**已修改**表示目前設定與所選設定檔不同。按**還原**恢復原值，按**更新**並確認後覆寫設定檔。也可以對所選設定檔進行**重新命名…**或**刪除**。結束程式時會分別儲存設定檔和目前設定。模型資料夾移動後，請在**模型**中重新選擇資料夾並更新設定檔。

小技巧：

- **知道語言就直接選**，結果比自動偵測穩定。
- 顯示記憶體不夠，或想要更快，改用 **nano** 模型。
- 舊播放器把中文或日文顯示成亂碼時，匯出編碼改選「UTF-8（含 BOM，舊版播放器）」。
- 小聲或耳語很多的錄音，請保持「略過靜音」關閉（預設就是關閉）。
- **歌曲與卡拉 OK**：「內容」選「歌曲」，拉長音就不會被切成兩行；匯出 ASS 或 LRC 前打開「逐字時間（卡拉 OK）」。歌聲的錯字比說話多，匯出前請先檢查文字。

## 常見問題

| 問題 | 解決方式 |
| --- | --- |
| 本機模型缺失或不完整 | 在 **模型 → 本機資料夾…** 選擇完整的模型資料夾。使用快取時，請檢查 **設定 → 模型快取資料夾**，或直接選擇快照資料夾。 |
| 出現「CUDA out of memory」 | 關掉其他使用顯示卡的程式，或在 **模型** 頁改用 nano。 |
| 只用 CPU、速度很慢 | 把 NVIDIA 驅動程式更新到 570 版以上。 |
| 進度列停住一陣子 | 通常是笑聲或拉長的聲音正在重新轉錄，等一下就會繼續。 |
| 其他問題 | 原始碼版的 `app.log` 與**設定**頁面顯示的設定檔案在同一資料夾中。 |

## 準確度：與 Whisper 比較

用公開的 FLEURS 朗讀錄音（每種語言一個 10–14 分鐘的長檔）在 RTX 4070 Ti 上測試。錯誤率越低越好；🥇 表示該欄最佳。

| 模型 | 錯誤率（英 / 西 / 中 / 日 / 韓） | 速度（即時的幾倍） |
| --- | --- | --- |
| Whisper large-v3 | 19.5% / 20.0% / 44.9% / 36.1% / 33.8% | 7 倍 |
| Whisper large-v3-turbo | 12.2% / 4.3% / 10.6% / 13.6% / 17.7% | 48 倍 |
| **Cohere Transcribe 2.0（本程式預設）** | 🥇 **6.4% / 3.5% / 7.5% / 4.4% / 3.4%** | 87 倍 |
| Cohere Transcribe 2.0 nano | 7.1% / 4.1% / 9.4% / 6.4% / 3.7% | 🥇 152 倍 |

Whisper 是用 [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 1.1.1（多數 Whisper 程式使用的函式庫）的預設設定執行。
開啟略過靜音、或用調校過的 faster-whisper-GUI 設定時，Whisper 在部分語言較好，但英文會差很多（68%）；所有長檔仍是 Cohere 最準。

速度是和錄音本身的長度相比：87 倍代表 10 分鐘的錄音約 7 秒轉完。

朗讀錄音很乾淨；有雜音、音樂或日常對話時，結果可能不同。測試方法、所有設定和完整數據見 [benchmarks/](benchmarks/README.md)（英文）。

## 從原始碼執行

**Windows 已有環境。** 按兩下 `SDSLocalScribe.cmd` 即可使用同一目錄中已備妥的 `.venv`。啟動器不會安裝任何軟體。如需使用獨立環境，請將以下內容另存為原始碼目錄外的私人 `.cmd` 檔案，替換範例路徑後按兩下執行。

```bat
@echo off
setlocal
set "SDSLOCALSCRIBE_VENV=D:\Python environments\Speech"
call "D:\Source code\SDSLocalScribe\SDSLocalScribe.cmd"
```

所有啟動方式預設使用獨立的 `settings.json`，Windows 位於 `%LOCALAPPDATA%\SDSLocalScribe`，Linux 位於 `~/.config/SDSLocalScribe`。不會匯入上游版本的設定。如需另外儲存一組設定檔，請在 `call` 前加入 `set "SDSLOCALSCRIBE_CONFIG_DIR=D:\My settings\Speech"`，指定原始碼目錄外專用資料夾的絕對路徑。每個設定檔案同一時間只能由一個視窗使用。

**建立新環境。** 請在本版本的原始碼根目錄執行以下指令。需要 git 和 [uv](https://docs.astral.sh/uv/)。

**Windows**（PowerShell；安裝 uv：`winget install astral-sh.uv`）：

```powershell
.\setup_env.ps1
.\run_gui.ps1
```

**Linux**（安裝 uv：`curl -LsSf https://astral.sh/uv/install.sh | sh`）：

```bash
./setup_env.sh
./run_gui.sh
```

NVIDIA 驅動程式較舊時，安裝改用 `-Torch cu126`（Linux：`--torch cu126`）；沒有 NVIDIA 顯示卡用 `cpu`。
Linux 上視窗打不開、錯誤訊息提到 "xcb" 時，執行 `sudo apt install libxcb-cursor0`。

<details>
<summary>給開發者</summary>

- 測試：`.venv\Scripts\python -m unittest discover tests`（Linux：`.venv/bin/python`），不需要模型或 GPU。
- 建置 Windows 發行版：`.\packaging\build_exe.ps1 -Version 1.0.0`，輸出到 `dist\`。
- **模型快取資料夾** 留空時使用 Hugging Face 預設快取。
- `transformers` 固定在一個測試過的開發版 commit，因為 Cohere Transcribe 2.0 還沒進正式版。

| 資料夾 | 內容 |
| --- | --- |
| `cohere_asr/` | 辨識引擎（不含介面）：讀取音訊、切段、模型、重複迴圈處理、逐字時間、切行、繁簡轉換、字幕輸出 |
| `cohere_gui/` | PySide6 / QFluentWidgets 介面 |
| `benchmarks/` | 準確度比較的腳本 |
| `packaging/` | Windows 發行版的建置 |
| `tests/` | 單元測試 |

</details>

## 授權與致謝

- 本程式源自 CheshireCC 的 [faster-whisper-GUI](https://github.com/CheshireCC/faster-whisper-GUI)，授權為 **AGPL-3.0**（見 [LICENSE](LICENSE)）。
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) 由 Cohere Labs 製作（Apache-2.0），模型檔案需另行準備。
- 使用 [PySide6](https://doc.qt.io/qtforpython-6/)、[QFluentWidgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)、[Silero VAD](https://github.com/snakers4/silero-vad)、[OpenCC](https://github.com/yichen0831/opencc-python)。
