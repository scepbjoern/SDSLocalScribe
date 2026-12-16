# coding:utf-8
"""Interface text in Traditional Chinese, Simplified Chinese and English.

Every visible string lives in STRINGS with every language; `tr(key)` returns
the active one. The language is chosen once at start-up.
"""

from typing import Dict

from PySide6.QtCore import QLocale

UI_LANGUAGES = ("zh_TW", "zh_CN", "en")
_active_language = "en"

STRINGS: Dict[str, Dict[str, str]] = {
    "app.title": {
        "zh_TW": "Cohere Transcribe 語音轉字幕",
        "zh_CN": "Cohere Transcribe 语音转字幕",
        "en": "Cohere Transcribe GUI",
    },
    "app.settings_busy": {
        "zh_TW": "另一個視窗正在使用這組設定與設定檔。請先關閉該視窗，再重新啟動。",
        "zh_CN": "另一个窗口正在使用这组设置和配置方案。请先关闭该窗口，再重新启动。",
        "en": "Another window is using these settings and profiles. Close that window before starting again.",
    },
    "app.settings_path_invalid": {
        "zh_TW": "請將 SDSLOCALSCRIBE_CONFIG_DIR 設為設定資料夾的絕對路徑，然後重新啟動。",
        "zh_CN": "请将 SDSLOCALSCRIBE_CONFIG_DIR 设为设置文件夹的绝对路径，然后重新启动。",
        "en": "Set SDSLOCALSCRIBE_CONFIG_DIR to an absolute settings folder path and try again.",
    },
    "app.settings_lock_failed": {
        "zh_TW": "無法鎖定設定檔案。請確認設定資料夾可供寫入，再重新啟動。",
        "zh_CN": "无法锁定设置文件。请确认设置文件夹可写，然后重新启动。",
        "en": "Could not lock the settings file. Check that the settings folder is writable and try again.",
    },
    "app.unofficial": {
        "zh_TW": "獨立的社群專案，並非 Cohere 官方製作或背書。模型：Cohere Labs 的 Cohere Transcribe 2.0（Apache-2.0）。",
        "zh_CN": "独立的社区项目，并非 Cohere 官方制作或背书。模型：Cohere Labs 的 Cohere Transcribe 2.0（Apache-2.0）。",
        "en": "An independent community project, not made or endorsed by Cohere. "
              "Model: Cohere Transcribe 2.0 by Cohere Labs (Apache-2.0).",
    },

    # navigation
    "nav.model": {"zh_TW": "模型", "zh_CN": "模型", "en": "Model"},
    "nav.transcribe": {"zh_TW": "轉錄", "zh_CN": "转录", "en": "Transcribe"},
    "nav.results": {"zh_TW": "結果與匯出", "zh_CN": "结果与导出", "en": "Results & export"},
    "nav.settings": {"zh_TW": "設定", "zh_CN": "设置", "en": "Settings"},

    # model page
    "model.title": {"zh_TW": "模型", "zh_CN": "模型", "en": "Model"},
    "model.choice": {"zh_TW": "模型", "zh_CN": "模型", "en": "Model"},
    "model.choice.full": {
        "zh_TW": "Cohere Transcribe 2.0（2B，最準確）",
        "zh_CN": "Cohere Transcribe 2.0（2B，最准确）",
        "en": "Cohere Transcribe 2.0 (2B, most accurate)",
    },
    "model.choice.nano": {
        "zh_TW": "Cohere Transcribe 2.0 nano（0.5B，較快）",
        "zh_CN": "Cohere Transcribe 2.0 nano（0.5B，较快）",
        "en": "Cohere Transcribe 2.0 nano (0.5B, faster)",
    },
    "model.choice.local": {"zh_TW": "本機資料夾…", "zh_CN": "本机文件夹…", "en": "Local folder…"},
    "model.local_path": {"zh_TW": "模型資料夾", "zh_CN": "模型文件夹", "en": "Model folder"},
    "model.local_path.placeholder": {
        "zh_TW": "含 config.json 的資料夾",
        "zh_CN": "含 config.json 的文件夹",
        "en": "Folder containing config.json",
    },
    "model.device": {"zh_TW": "運算裝置", "zh_CN": "计算设备", "en": "Device"},
    "model.device.cuda": {"zh_TW": "GPU（CUDA）", "zh_CN": "GPU（CUDA）", "en": "GPU (CUDA)"},
    "model.device.cpu": {"zh_TW": "CPU（很慢）", "zh_CN": "CPU（很慢）", "en": "CPU (slow)"},
    "model.device.no_gpu": {
        "zh_TW": "找不到可用的 NVIDIA GPU，將使用 CPU。",
        "zh_CN": "找不到可用的 NVIDIA GPU，将使用 CPU。",
        "en": "No usable NVIDIA GPU found; the CPU will be used.",
    },
    "model.precision": {"zh_TW": "精度", "zh_CN": "精度", "en": "Precision"},
    "model.precision.hint": {
        "zh_TW": "建議 bfloat16；CPU 一律使用 float32。",
        "zh_CN": "建议 bfloat16；CPU 一律使用 float32。",
        "en": "bfloat16 is recommended; the CPU always uses float32.",
    },
    "model.load": {"zh_TW": "載入模型", "zh_CN": "加载模型", "en": "Load model"},
    "model.unload": {"zh_TW": "卸載模型", "zh_CN": "卸载模型", "en": "Unload model"},
    "model.local_hint": {
        "zh_TW": "選擇本機資料夾。2B 和 nano 選項只會讀取本機快取。",
        "zh_CN": "选择本机文件夹。2B 和 nano 选项只会读取本机缓存。",
        "en": "Choose a local folder. The 2B and nano options only use the local cache.",
    },
    "model.status.none": {"zh_TW": "尚未載入模型", "zh_CN": "尚未加载模型", "en": "No model loaded"},
    "model.status.loading": {"zh_TW": "正在載入模型…", "zh_CN": "正在加载模型…", "en": "Loading model…"},
    "model.status.loaded": {
        "zh_TW": "已載入：{model}（{device}，{precision}）",
        "zh_CN": "已加载：{model}（{device}，{precision}）",
        "en": "Loaded: {model} ({device}, {precision})",
    },
    "model.loaded": {"zh_TW": "模型已載入", "zh_CN": "模型已加载", "en": "Model loaded"},
    "model.load_failed": {"zh_TW": "模型載入失敗", "zh_CN": "模型加载失败", "en": "Could not load the model"},
    "model.unavailable": {
        "zh_TW": "本機模型缺失或不完整。請在「模型 → 本機資料夾…」選擇完整的 Cohere Transcribe 2.0 模型資料夾。",
        "zh_CN": "本机模型缺失或不完整。请在“模型 → 本机文件夹…”选择完整的 Cohere Transcribe 2.0 模型文件夹。",
        "en": "Local model missing or incomplete.\nGo to Model → Local folder… and select a complete Cohere Transcribe 2.0 folder.",
    },

    # transcribe page
    "transcribe.title": {"zh_TW": "轉錄", "zh_CN": "转录", "en": "Transcribe"},
    "profile.label": {"zh_TW": "設定檔", "zh_CN": "配置方案", "en": "Profile"},
    "profile.manual": {"zh_TW": "手動設定", "zh_CN": "手动设置", "en": "Manual settings"},
    "profile.choose_model": {
        "zh_TW": "請在「模型」選擇資料夾",
        "zh_CN": "请在“模型”中选择文件夹",
        "en": "Choose a folder on the Model page",
    },
    "profile.modified": {"zh_TW": "已修改", "zh_CN": "已修改", "en": "Modified"},
    "profile.save_as": {"zh_TW": "另存為…", "zh_CN": "另存为…", "en": "Save as…"},
    "profile.update": {"zh_TW": "更新", "zh_CN": "更新", "en": "Update"},
    "profile.reset": {"zh_TW": "還原", "zh_CN": "还原", "en": "Revert"},
    "profile.rename": {"zh_TW": "重新命名…", "zh_CN": "重命名…", "en": "Rename…"},
    "profile.delete": {"zh_TW": "刪除", "zh_CN": "删除", "en": "Delete"},
    "profile.name": {"zh_TW": "設定檔名稱", "zh_CN": "方案名称", "en": "Profile name"},
    "profile.duplicate": {
        "zh_TW": "此名稱已有人使用，請選擇其他名稱。",
        "zh_CN": "该名称已被使用，请选择其他名称。",
        "en": "This name is already in use. Choose another name.",
    },
    "profile.confirm_update": {
        "zh_TW": "要以目前的設定覆寫此設定檔嗎？",
        "zh_CN": "要用当前设置覆盖此方案吗？",
        "en": "Replace this profile with the current settings?",
    },
    "profile.confirm_delete": {
        "zh_TW": "要刪除此設定檔嗎？目前的設定會保留。",
        "zh_CN": "要删除此方案吗？将保留当前设置。",
        "en": "Delete this profile and keep the current settings?",
    },
    "transcribe.files": {
        "zh_TW": "音訊／影片檔案（可直接拖曳進來）",
        "zh_CN": "音频／视频文件（可直接拖放进来）",
        "en": "Audio / video files (you can drag them in)",
    },
    "transcribe.add_files": {"zh_TW": "加入檔案", "zh_CN": "添加文件", "en": "Add files"},
    "transcribe.add_folder": {"zh_TW": "加入資料夾", "zh_CN": "添加文件夹", "en": "Add folder"},
    "transcribe.remove": {"zh_TW": "移除選取", "zh_CN": "移除所选", "en": "Remove selected"},
    "transcribe.clear": {"zh_TW": "清空", "zh_CN": "清空", "en": "Clear"},
    "transcribe.choose_track": {"zh_TW": "選擇音軌…", "zh_CN": "选择音轨…", "en": "Audio tracks…"},
    "transcribe.track_hint": {
        "zh_TW": "勾選一或多條音軌，分別轉錄。",
        "zh_CN": "勾选一条或多条音轨，分别转录。",
        "en": "Select tracks to transcribe separately.",
    },
    "transcribe.track": {"zh_TW": "音軌 {number}", "zh_CN": "音轨 {number}", "en": "Track {number}"},
    "aec.enable": {
        "zh_TW": "消除麥克風回音 (AEC)", "zh_CN": "消除麦克风回声 (AEC)",
        "en": "Cancel microphone echo (AEC)",
    },
    "aec.hint": {
        "zh_TW": "請在上方勾選麥克風。參考音軌請選另一條直接播放的音訊，勿選混音。若也勾選參考音軌，會另行轉錄原音。",
        "zh_CN": "请在上方勾选麦克风。参考音轨请选择另一条直接播放的音频，请勿选择混音。若也勾选参考音轨，将单独转录原声。",
        "en": "Check the microphone above. Choose a separate direct playback track as reference. "
              "Avoid the full mix. Check the reference above only to transcribe it separately, unchanged.",
    },
    "aec.microphone": {"zh_TW": "麥克風", "zh_CN": "麦克风", "en": "Microphone"},
    "aec.reference": {"zh_TW": "播放參考", "zh_CN": "播放参考", "en": "Playback reference"},
    "aec.choose": {"zh_TW": "選擇音軌", "zh_CN": "选择音轨", "en": "Select a track"},
    "aec.preview": {"zh_TW": "試聽 AEC", "zh_CN": "试听 AEC", "en": "Preview AEC"},
    "aec.label": {
        "zh_TW": "AEC 麥克風 {mic} · 參考 {ref}", "zh_CN": "AEC 麦克风 {mic} · 参考 {ref}",
        "en": "AEC Mic {mic} · Ref {ref}",
    },
    "aec.silent": {
        "zh_TW": "AEC 失敗。音軌太安靜。請檢查兩條音軌或關閉 AEC。",
        "zh_CN": "AEC 失败。音轨太安静。请检查两条音轨或关闭 AEC。",
        "en": "AEC failed. A track is too quiet. Check both tracks or turn AEC off.",
    },
    "aec.unrelated": {
        "zh_TW": "找不到相符的回音。請檢查播放參考音軌或關閉 AEC。",
        "zh_CN": "找不到匹配的回声。请检查播放参考音轨或关闭 AEC。",
        "en": "No matching echo found. Check the playback reference or turn AEC off.",
    },
    "aec.ambiguous": {
        "zh_TW": "麥克風音軌轉錄失敗，其他已選音軌會繼續處理。AEC 無法可靠地分離回音。即使音軌選擇正確，房間內的反射也可能造成多個延遲。可關閉 AEC 後重試。",
        "zh_CN": "麦克风音轨转录失败，其他已选音轨将继续处理。AEC 无法可靠地分离回声。即使音轨选择正确，房间内的反射也可能造成多个延迟。可关闭 AEC 后重试。",
        "en": "Microphone transcription failed. Other selected tracks continue. AEC could not isolate the echo "
              "reliably. Even with the correct tracks, room reflections can cause several possible delays. "
              "You can retry with AEC off.",
    },
    "aec.ambiguous_preview": {
        "zh_TW": "無法試聽 AEC。即使音軌選擇正確，房間內的反射也可能讓回音延遲難以判定。請確認音軌，或關閉 AEC 以轉錄原始麥克風音訊。",
        "zh_CN": "无法试听 AEC。即使音轨选择正确，房间内的反射也可能让回声延迟难以确定。请检查音轨，或关闭 AEC 以转录原始麦克风音频。",
        "en": "AEC preview unavailable. Even with the correct tracks, room reflections can make the echo delay "
              "unclear. Check the track choices or turn AEC off to transcribe the original microphone audio.",
    },
    "aec.invalid": {
        "zh_TW": "無法套用 AEC。請檢查本機檔案與兩條音軌，或關閉 AEC。",
        "zh_CN": "无法应用 AEC。请检查本地文件和两条音轨，或关闭 AEC。",
        "en": "Cannot apply AEC. Check the local file and both tracks or turn AEC off.",
    },
    "transcribe.select_one": {
        "zh_TW": "請先選取一個檔案，或按兩下檔案以選擇音軌。",
        "zh_CN": "请先选择一个文件，或双击文件选择音轨。",
        "en": "Select one file or double-click it to choose audio tracks.",
    },
    "transcribe.probe_failed": {
        "zh_TW": "無法讀取音軌。請確認檔案可以開啟。",
        "zh_CN": "无法读取音轨。请确认文件可以打开。",
        "en": "Could not read the audio tracks. Check that the file can be opened.",
    },
    "transcribe.no_audio": {
        "zh_TW": "此檔案沒有音軌。",
        "zh_CN": "此文件没有音轨。",
        "en": "This file has no audio tracks.",
    },
    "transcribe.decode_failed": {
        "zh_TW": "無法解碼音軌 {number} 的音訊。請檢查檔案或選擇其他音軌。",
        "zh_CN": "无法解码音轨 {number} 的音频。请检查文件或选择其他音轨。",
        "en": "Could not decode audio from track {number}. Check the file or select a different track.",
    },
    "transcribe.track_missing": {
        "zh_TW": "找不到音軌 {number}。請選擇其他音軌。",
        "zh_CN": "找不到音轨 {number}。请选择其他音轨。",
        "en": "Audio track {number} is unavailable. Select a different track.",
    },
    "transcribe.file_filter": {"zh_TW": "音訊與影片", "zh_CN": "音频与视频", "en": "Audio and video"},
    "transcribe.language": {"zh_TW": "語言", "zh_CN": "语言", "en": "Language"},
    "transcribe.language.auto": {"zh_TW": "自動偵測", "zh_CN": "自动检测", "en": "Detect automatically"},
    "transcribe.language.hint": {
        "zh_TW": "知道語言時請直接選擇，結果較穩定。",
        "zh_CN": "知道语言时请直接选择，结果较稳定。",
        "en": "Pick the language when you know it; results are steadier.",
    },
    "transcribe.mode": {"zh_TW": "逐字稿風格", "zh_CN": "逐字稿风格", "en": "Transcript style"},
    "transcribe.mode.verbatim": {
        "zh_TW": "逐字（保留「嗯、呃」與重複）",
        "zh_CN": "逐字（保留「嗯、呃」与重复）",
        "en": "Verbatim (keeps fillers and repeats)",
    },
    "transcribe.mode.clean": {"zh_TW": "精簡（去除贅詞）", "zh_CN": "精简（去除赘词）", "en": "Clean (removes fillers)"},
    "transcribe.vad": {
        "zh_TW": "略過靜音（語音活動偵測）",
        "zh_CN": "跳过静音（语音活动检测）",
        "en": "Skip silence (voice activity detection)",
    },
    "transcribe.vad.threshold": {"zh_TW": "偵測靈敏度門檻", "zh_CN": "检测灵敏度阈值", "en": "Detection threshold"},
    "transcribe.vad.hint": {
        "zh_TW": "門檻越低越不容易漏掉小聲的語音。",
        "zh_CN": "阈值越低越不容易漏掉小声的语音。",
        "en": "A lower threshold misses less quiet speech.",
    },
    "transcribe.chinese": {"zh_TW": "中文輸出字形", "zh_CN": "中文输出字形", "en": "Chinese characters"},
    "transcribe.chinese.as_is": {"zh_TW": "保持模型輸出", "zh_CN": "保持模型输出", "en": "As the model writes them"},
    "transcribe.chinese.traditional": {"zh_TW": "繁體中文（台灣用語）", "zh_CN": "繁体中文（台湾用语）", "en": "Traditional (Taiwan)"},
    "transcribe.chinese.simplified": {"zh_TW": "简体中文", "zh_CN": "简体中文", "en": "Simplified"},
    "transcribe.line_style": {"zh_TW": "內容", "zh_CN": "内容", "en": "Content"},
    "transcribe.line_style.speech": {"zh_TW": "說話", "zh_CN": "说话", "en": "Speech"},
    "transcribe.line_style.song": {"zh_TW": "歌曲", "zh_CN": "歌曲", "en": "Songs"},
    "transcribe.line_style.hint": {
        "zh_TW": "歌曲：拉長音不會被切成兩行。",
        "zh_CN": "歌曲：拉长音不会被切成两行。",
        "en": "Songs: a held note does not split a line.",
    },
    "transcribe.start": {"zh_TW": "開始轉錄", "zh_CN": "开始转录", "en": "Start"},
    "transcribe.cancel": {"zh_TW": "取消", "zh_CN": "取消", "en": "Cancel"},
    "transcribe.no_files": {"zh_TW": "請先加入要轉錄的檔案。", "zh_CN": "请先加入要转录的文件。", "en": "Add files to transcribe first."},
    "transcribe.file_progress": {
        "zh_TW": "{index}/{total} · {name}",
        "zh_CN": "{index}/{total} · {name}",
        "en": "{index}/{total} · {name}",
    },
    "transcribe.file_done": {
        "zh_TW": "完成：{name}（音檔長 {length}，{lines} 行）",
        "zh_CN": "完成：{name}（音频长 {length}，{lines} 行）",
        "en": "Done: {name} ({length} of audio, {lines} lines)",
    },
    "transcribe.file_failed": {
        "zh_TW": "失敗：{name}：{error}",
        "zh_CN": "失败：{name}：{error}",
        "en": "Failed: {name}: {error}",
    },
    "transcribe.finished": {"zh_TW": "轉錄完成", "zh_CN": "转录完成", "en": "Transcription finished"},
    "transcribe.finished_detail": {
        "zh_TW": "音軌完成 {done} 條，失敗 {failed} 條，共花了 {time}。",
        "zh_CN": "音轨完成 {done} 条，失败 {failed} 条，共用时 {time}。",
        "en": "Tracks completed: {done}. Failed: {failed}. Total time: {time}.",
    },
    "transcribe.cancelled": {"zh_TW": "已取消", "zh_CN": "已取消", "en": "Cancelled"},
    "transcribe.stage.reading_audio": {"zh_TW": "讀取音訊", "zh_CN": "读取音频", "en": "Reading audio"},
    "transcribe.stage.finding_speech": {"zh_TW": "偵測語音", "zh_CN": "检测语音", "en": "Finding speech"},
    "transcribe.stage.transcribing": {"zh_TW": "轉錄中", "zh_CN": "转录中", "en": "Transcribing"},
    "transcribe.estimating": {"zh_TW": "估算剩餘時間中…", "zh_CN": "正在估算剩余时间…", "en": "estimating time left…"},
    "transcribe.time_left": {"zh_TW": "約剩 {time}", "zh_CN": "约剩 {time}", "en": "about {time} left"},
    "time.hours_minutes": {
        "zh_TW": "{hours} 小時 {minutes} 分",
        "zh_CN": "{hours} 小时 {minutes} 分",
        "en": "{hours} h {minutes} min",
    },
    "time.minutes_seconds": {
        "zh_TW": "{minutes} 分 {seconds} 秒",
        "zh_CN": "{minutes} 分 {seconds} 秒",
        "en": "{minutes} min {seconds} s",
    },
    "time.seconds": {"zh_TW": "{seconds} 秒", "zh_CN": "{seconds} 秒", "en": "{seconds} s"},

    # results page
    "results.title": {"zh_TW": "結果與匯出", "zh_CN": "结果与导出", "en": "Results & export"},
    "results.empty": {"zh_TW": "還沒有轉錄結果。", "zh_CN": "还没有转录结果。", "en": "No transcripts yet."},
    "results.file": {"zh_TW": "結果", "zh_CN": "结果", "en": "Result"},
    "results.version": {"zh_TW": "版本 {number}", "zh_CN": "版本 {number}", "en": "Version {number}"},
    "results.col.start": {"zh_TW": "開始", "zh_CN": "开始", "en": "Start"},
    "results.col.end": {"zh_TW": "結束", "zh_CN": "结束", "en": "End"},
    "results.col.text": {"zh_TW": "文字", "zh_CN": "文本", "en": "Text"},
    "player.play": {"zh_TW": "播放", "zh_CN": "播放", "en": "Play"},
    "player.pause": {"zh_TW": "暫停", "zh_CN": "暂停", "en": "Pause"},
    "player.back": {"zh_TW": "−5 秒", "zh_CN": "−5 秒", "en": "−5 s"},
    "player.position": {"zh_TW": "播放位置", "zh_CN": "播放位置", "en": "Playback position"},
    "player.speed": {"zh_TW": "播放速度", "zh_CN": "播放速度", "en": "Playback speed"},
    "player.line": {"zh_TW": "從這一行播放", "zh_CN": "从这一行播放", "en": "Play from this line"},
    "player.preparing": {"zh_TW": "正在準備音訊…", "zh_CN": "正在准备音频…", "en": "Preparing audio…"},
    "player.outside": {
        "zh_TW": "這一行的開始時間超出音訊範圍。", "zh_CN": "这一行的开始时间超出音频范围。",
        "en": "This line starts outside the audio.",
    },
    "player.changed": {
        "zh_TW": "音訊已變更。請還原原始檔案或重新轉錄。仍可編輯及匯出。",
        "zh_CN": "音频已更改。请恢复原文件或重新转录。仍可编辑和导出。",
        "en": "Audio has changed. Restore the original file or transcribe again. You can still edit and export.",
    },
    "player.unavailable": {
        "zh_TW": "無法播放。請檢查本機檔案及所選音軌。仍可編輯及匯出。",
        "zh_CN": "无法播放。请检查本地文件及所选音轨。仍可编辑和导出。",
        "en": "Cannot play this track. Check the local file and track. You can still edit and export.",
    },
    "player.output": {
        "zh_TW": "無法使用音訊輸出。仍可編輯及匯出。", "zh_CN": "音频输出不可用。仍可编辑和导出。",
        "en": "Audio output is unavailable. You can still edit and export.",
    },
    "results.edit_hint": {
        "zh_TW": "雙擊儲存格即可修改文字或時間（時:分:秒.毫秒）。",
        "zh_CN": "双击单元格即可修改文本或时间（时:分:秒.毫秒）。",
        "en": "Double-click a cell to edit its text or time (h:mm:ss.mmm).",
    },
    "results.bad_time": {
        "zh_TW": "時間不正確：{value}（格式為 時:分:秒.毫秒，且開始須早於結束）",
        "zh_CN": "时间不正确：{value}（格式为 时:分:秒.毫秒，且开始须早于结束）",
        "en": "Not a valid time: {value} (use h:mm:ss.mmm, with the start before the end)",
    },
    "results.formats": {"zh_TW": "匯出格式", "zh_CN": "导出格式", "en": "Formats"},
    "results.output_dir": {"zh_TW": "輸出資料夾", "zh_CN": "输出文件夹", "en": "Output folder"},
    "results.output_dir.placeholder": {
        "zh_TW": "留空：與原始檔案相同的資料夾",
        "zh_CN": "留空：与源文件相同的文件夹",
        "en": "Empty: the source file's folder",
    },
    "results.encoding": {"zh_TW": "文字編碼", "zh_CN": "文本编码", "en": "Encoding"},
    "results.open_folder": {"zh_TW": "開啟資料夾", "zh_CN": "打开文件夹", "en": "Open folder"},
    "results.folder_missing": {
        "zh_TW": "找不到輸出資料夾。請選擇已存在的資料夾。",
        "zh_CN": "找不到输出文件夹。请选择已存在的文件夹。",
        "en": "The output folder does not exist or is unavailable. Choose an existing folder.",
    },
    "results.folder_open_failed": {
        "zh_TW": "無法在檔案管理員中開啟輸出資料夾。",
        "zh_CN": "无法在文件管理器中打开输出文件夹。",
        "en": "Could not open the output folder in your file manager.",
    },
    "results.encoding.utf8": {"zh_TW": "UTF-8", "zh_CN": "UTF-8", "en": "UTF-8"},
    "results.encoding.utf8_bom": {
        "zh_TW": "UTF-8（含 BOM，舊版播放器）",
        "zh_CN": "UTF-8（含 BOM，旧版播放器）",
        "en": "UTF-8 with BOM (older players)",
    },
    "results.word_timing": {"zh_TW": "逐字時間（卡拉 OK）", "zh_CN": "逐字时间（卡拉 OK）", "en": "Word timing (karaoke)"},
    "results.word_timing.hint": {
        "zh_TW": "ASS 逐字變色（PotPlayer 等播放器），LRC 每個字標上時間（foobar2000 等音樂播放器）。",
        "zh_CN": "ASS 逐字变色（PotPlayer 等播放器），LRC 每个字标上时间（foobar2000 等音乐播放器）。",
        "en": "ASS colours each word as it is sung (PotPlayer and other players); LRC times each word (foobar2000 and other music players).",
    },
    "results.export_current": {"zh_TW": "匯出目前結果", "zh_CN": "导出当前结果", "en": "Export current"},
    "results.export_all": {"zh_TW": "匯出全部", "zh_CN": "导出全部", "en": "Export all"},
    "gemini.action": {"zh_TW": "Gemini 文字…", "zh_CN": "Gemini 文本…", "en": "Gemini text…"},
    "gemini.manual": {
        "zh_TW": "不會傳送任何內容。請先核對文字，再自行決定是否手動分享給 Gemini。",
        "zh_CN": "不会发送任何内容。请先核对文本，再自行决定是否手动分享给 Gemini。",
        "en": "Nothing is sent. Review the text and share it with Gemini yourself if you choose.",
    },
    "gemini.templates": {"zh_TW": "提示詞範本", "zh_CN": "提示词模板", "en": "Prompt templates"},
    "gemini.standard": {
        "zh_TW": "內建 · {name}", "zh_CN": "内置 · {name}", "en": "Built-in · {name}",
    },
    "gemini.personal": {
        "zh_TW": "自訂 · {name}", "zh_CN": "自定义 · {name}", "en": "Personal · {name}",
    },
    "gemini.standard.summary": {"zh_TW": "簡要摘要", "zh_CN": "简要摘要", "en": "Short summary"},
    "gemini.standard.minutes": {"zh_TW": "會議記錄", "zh_CN": "会议记录", "en": "Meeting minutes"},
    "gemini.standard.actions": {"zh_TW": "任務與決議", "zh_CN": "任务与决议", "en": "Tasks and decisions"},
    "gemini.standard.cleanup": {"zh_TW": "潤飾逐字稿", "zh_CN": "润色转录文本", "en": "Clean up transcript"},
    "gemini.standard.follow_up": {"zh_TW": "後續郵件", "zh_CN": "后续邮件", "en": "Follow-up email"},
    "gemini.save_as": {"zh_TW": "另存提示詞…", "zh_CN": "提示词另存为…", "en": "Save prompt as…"},
    "gemini.prompt": {"zh_TW": "提示詞", "zh_CN": "提示词", "en": "Prompt"},
    "gemini.transcript": {"zh_TW": "逐字稿", "zh_CN": "转录文本", "en": "Transcript"},
    "gemini.example": {
        "zh_TW": "請摘要下方逐字稿的重點，並標示不確定之處。",
        "zh_CN": "请总结下方转录文本的要点，并标注不确定之处。",
        "en": "Summarise the key points in the transcript below. Flag any uncertainties.",
    },
    "gemini.preview": {"zh_TW": "文字預覽", "zh_CN": "文本预览", "en": "Text preview"},
    "gemini.times": {"zh_TW": "包含時間標記", "zh_CN": "包含时间戳", "en": "Include timestamps"},
    "gemini.save": {"zh_TW": "儲存 UTF-8 文字…", "zh_CN": "保存 UTF-8 文本…", "en": "Save UTF-8 text…"},
    "gemini.filter": {"zh_TW": "文字檔 (*.txt)", "zh_CN": "文本文件 (*.txt)", "en": "Text files (*.txt)"},
    "gemini.copy": {"zh_TW": "複製文字", "zh_CN": "复制文本", "en": "Copy text"},
    "gemini.close": {"zh_TW": "關閉", "zh_CN": "关闭", "en": "Close"},
    "gemini.read_error": {
        "zh_TW": "無法讀取自訂範本，已停用範本儲存。",
        "zh_CN": "无法读取自定义模板，已停用模板保存。",
        "en": "Cannot read personal templates. Template saving is disabled.",
    },
    "gemini.write_error": {
        "zh_TW": "無法儲存範本，請檢查設定資料夾。",
        "zh_CN": "无法保存模板，请检查设置文件夹。",
        "en": "Could not save templates. Check your settings folder.",
    },
    "gemini.name": {"zh_TW": "提示詞範本名稱", "zh_CN": "提示词模板名称", "en": "Prompt template name"},
    "gemini.required": {"zh_TW": "請先輸入提示詞。", "zh_CN": "请先输入提示词。", "en": "Enter a prompt to continue."},
    "gemini.update": {
        "zh_TW": "要以目前的提示詞取代此範本嗎？",
        "zh_CN": "要用当前提示词替换此模板吗？",
        "en": "Replace this template with the current prompt?",
    },
    "gemini.delete": {"zh_TW": "要刪除此提示詞範本嗎？", "zh_CN": "要删除此提示词模板吗？", "en": "Delete this prompt template?"},
    "gemini.saved": {"zh_TW": "提示詞範本已儲存在本機。", "zh_CN": "提示词模板已保存在本地。", "en": "Prompt templates saved locally."},
    "gemini.copied": {"zh_TW": "文字已複製到剪貼簿。", "zh_CN": "文本已复制到剪贴板。", "en": "Text copied to the clipboard."},
    "gemini.failed": {
        "zh_TW": "無法儲存文字，請檢查檔名與資料夾權限。",
        "zh_CN": "无法保存文本，请检查文件名和文件夹权限。",
        "en": "Could not save the text. Check the file name and folder permissions.",
    },
    "gemini.empty": {
        "zh_TW": "此結果沒有非空白行。",
        "zh_CN": "此结果没有非空行。",
        "en": "There are no non-empty lines in this result.",
    },
    "names.title": {
        "zh_TW": "檔名…",
        "zh_CN": "文件名…",
        "en": "File names…",
    },
    "names.label": {
        "zh_TW": "所有設定檔的檔名規則（不含副檔名）",
        "zh_CN": "所有配置方案的文件名规则（不含扩展名）",
        "en": "File name pattern for all profiles (without extension)",
    },
    "names.default": {
        "zh_TW": "預設 · 原始檔名，必要時附加音軌和版本",
        "zh_CN": "默认 · 源文件名，按需添加音轨和版本",
        "en": "Default · source name with track and version as needed",
    },
    "names.reset": {
        "zh_TW": "還原預設值",
        "zh_CN": "恢复默认值",
        "en": "Restore default",
    },
    "names.source": {
        "zh_TW": "原始檔名（不含副檔名）",
        "zh_CN": "源文件名（不含扩展名）",
        "en": "Source name without extension",
    },
    "names.profile": {
        "zh_TW": "開始時的設定檔（未選取時為 manual）",
        "zh_CN": "开始时的配置方案（未选择时为 manual）",
        "en": "Profile at Start (manual if none)",
    },
    "names.track": {
        "zh_TW": "音軌編號，從 1 開始",
        "zh_CN": "音轨编号，从 1 开始",
        "en": "Audio track number, starting at 1",
    },
    "names.version": {
        "zh_TW": "結果版本，從 1 開始",
        "zh_CN": "结果版本，从 1 开始",
        "en": "Result version, starting at 1",
    },
    "names.date": {
        "zh_TW": "按下開始時的本機日期（YYYY-MM-DD）",
        "zh_CN": "按下开始时的本地日期（YYYY-MM-DD）",
        "en": "Local date when Start was pressed (YYYY-MM-DD)",
    },
    "names.language": {
        "zh_TW": "結果的語言代碼（例如 en）",
        "zh_CN": "结果的语言代码（例如 en）",
        "en": "Result language code (e.g. en)",
    },
    "names.hint": {
        "zh_TW": "按一下欄位即可插入。自動加上副檔名，重複時加上 (2) 等編號。",
        "zh_CN": "点击字段即可插入。自动添加扩展名，重名时加上 (2) 等编号。",
        "en": "Click a field to insert it. Extensions and duplicate numbers such as (2) are automatic.",
    },
    "names.preview": {
        "zh_TW": "所選結果的檔名預覽",
        "zh_CN": "所选结果的文件名预览",
        "en": "Preview for the selected result",
    },
    "names.example": {
        "zh_TW": "尚無結果，以下為範例",
        "zh_CN": "暂无结果，以下为示例",
        "en": "Example without results",
    },
    "names.placeholder": {
        "zh_TW": "欄位不明或大括號不成對。請使用上方按鈕插入欄位。",
        "zh_CN": "字段未知或大括号不匹配。请使用上方按钮插入字段。",
        "en": "Unknown field or unmatched brace. Use the buttons above to insert fields.",
    },
    "names.empty": {
        "zh_TW": "請輸入檔名或還原預設值。",
        "zh_CN": "请输入文件名或恢复默认值。",
        "en": "Enter a file name or restore the default.",
    },
    "names.invalid": {
        "zh_TW": "請勿使用路徑、特殊字元 < > : \" / \\ ? * | 或控制字元。結尾不得為空格或句點。",
        "zh_CN": "请勿使用路径、特殊字符 < > : \" / \\ ? * | 或控制字符。结尾不能是空格或句点。",
        "en": "Use a single file name without paths, special characters < > : \" / \\ ? * |, control characters or a final space or dot.",
    },
    "names.reserved": {
        "zh_TW": "結果使用了 Windows 保留名稱。請在檔名開頭加上文字。",
        "zh_CN": "结果使用了 Windows 保留名称。请在文件名开头添加文字。",
        "en": "A result has a reserved Windows name. Add a prefix to the pattern.",
    },
    "names.length": {
        "zh_TW": "檔名過長。請縮短規則或減少欄位。",
        "zh_CN": "文件名过长。请缩短规则或减少字段。",
        "en": "A file name is too long. Shorten the pattern or use fewer fields.",
    },
    "names.path_length": {
        "zh_TW": "完整路徑過長。請縮短檔名或選擇路徑較短的輸出資料夾。",
        "zh_CN": "完整路径过长。请缩短文件名或选择路径较短的输出文件夹。",
        "en": "An export path is too long. Shorten the file name or choose a shorter output folder.",
    },
    "names.alias": {
        "zh_TW": "檔名可能指向同一檔案。請改用不同的完整檔名，避免使用 SYNTHE~1 等短檔名。",
        "zh_CN": "文件名可能指向同一文件。请改用不同的完整文件名，避免使用 SYNTHE~1 等短文件名。",
        "en": "Names may point to the same file. Use distinct names and avoid short names such as SYNTHE~1.",
    },
    "names.changed": {
        "zh_TW": "匯出目標已變更。已停止匯出，請檢查檔案後再試一次。",
        "zh_CN": "导出目标已更改。已停止导出，请检查文件后重试。",
        "en": "An export target changed. Export stopped. Check the files and try again.",
    },
    "names.not_file": {
        "zh_TW": "目標是資料夾或連結。請選擇其他檔名或輸出資料夾。",
        "zh_CN": "目标是文件夹或链接。请选择其他文件名或输出文件夹。",
        "en": "A target is a folder or link. Choose another name or output folder.",
    },
    "names.inaccessible": {
        "zh_TW": "無法檢查匯出目標。請確認輸出資料夾及其權限。",
        "zh_CN": "无法检查导出目标。请确认输出文件夹及其权限。",
        "en": "Could not check the export targets. Check the output folder and its permissions.",
    },
    "names.save_failed": {
        "zh_TW": "無法儲存檔名規則。請檢查設定資料夾權限。",
        "zh_CN": "无法保存文件名规则。请检查设置文件夹权限。",
        "en": "Could not save the file name pattern. Check the settings folder permissions.",
    },
    "results.no_format": {"zh_TW": "請至少勾選一種格式。", "zh_CN": "请至少勾选一种格式。", "en": "Pick at least one format."},
    "results.exported": {"zh_TW": "已匯出 {count} 個檔案", "zh_CN": "已导出 {count} 个文件", "en": "Exported {count} files"},
    "results.replace_title": {
        "zh_TW": "要取代 {count} 個已存在的檔案嗎？",
        "zh_CN": "要替换 {count} 个已存在的文件吗？",
        "en": "Replace {count} existing files?",
    },
    "results.export_failed": {"zh_TW": "匯出失敗", "zh_CN": "导出失败", "en": "Export failed"},

    # settings page
    "settings.title": {"zh_TW": "設定", "zh_CN": "设置", "en": "Settings"},
    "settings.ui_language": {"zh_TW": "介面語言", "zh_CN": "界面语言", "en": "Interface language"},
    "settings.ui_language.auto": {"zh_TW": "跟隨系統", "zh_CN": "跟随系统", "en": "Same as the system"},
    "settings.ui_language.restart": {
        "zh_TW": "重新啟動程式後生效。",
        "zh_CN": "重新启动程序后生效。",
        "en": "Takes effect after restarting the app.",
    },
    "settings.theme": {"zh_TW": "外觀", "zh_CN": "外观", "en": "Theme"},
    "settings.theme.auto": {"zh_TW": "跟隨系統", "zh_CN": "跟随系统", "en": "Same as the system"},
    "settings.theme.light": {"zh_TW": "淺色", "zh_CN": "浅色", "en": "Light"},
    "settings.theme.dark": {"zh_TW": "深色", "zh_CN": "深色", "en": "Dark"},
    "settings.cache_dir": {"zh_TW": "模型快取資料夾", "zh_CN": "模型缓存文件夹", "en": "Model cache folder"},
    "settings.cache_dir.placeholder": {
        "zh_TW": "留空：Hugging Face 預設快取（~/.cache/huggingface/hub）",
        "zh_CN": "留空：Hugging Face 默认缓存（~/.cache/huggingface/hub）",
        "en": "Empty: the default Hugging Face cache (~/.cache/huggingface/hub)",
    },
    "settings.settings_file": {
        "zh_TW": "設定檔位置：{path}",
        "zh_CN": "设置文件位置：{path}",
        "en": "Settings are saved in: {path}",
    },

    # shared
    "common.error": {"zh_TW": "錯誤", "zh_CN": "错误", "en": "Error"},
    "common.choose_folder": {"zh_TW": "選擇資料夾", "zh_CN": "选择文件夹", "en": "Choose a folder"},
    "common.browse": {"zh_TW": "瀏覽…", "zh_CN": "浏览…", "en": "Browse…"},
    "common.on": {"zh_TW": "開", "zh_CN": "开", "en": "On"},
    "common.off": {"zh_TW": "關", "zh_CN": "关", "en": "Off"},
}


def set_language(language: str) -> None:
    global _active_language
    _active_language = language if language in UI_LANGUAGES else "en"


def resolve_language(setting: str) -> str:
    """The UI language for a setting value: "auto" follows the system locale."""
    if setting in UI_LANGUAGES:
        return setting
    return _language_for_locale(QLocale.system().name())


def _language_for_locale(locale_name: str) -> str:
    """zh_CN and zh_SG write Simplified Chinese; zh_TW, zh_HK and zh_MO write Traditional."""
    if locale_name in ("zh_CN", "zh_SG"):
        return "zh_CN"
    return "zh_TW" if locale_name.startswith("zh") else "en"


def tr(key: str, **values) -> str:
    text = STRINGS[key][_active_language]
    return text.format(**values) if values else text


def track_label(number, reference=None) -> str:
    if reference is None:
        return tr("transcribe.track", number=number)
    return tr("aec.label", mic=number, ref=reference)


def echo_error_key(error: Exception, *, preview=False) -> str:
    code = getattr(error, "code", None)
    if preview and code == "ambiguous":
        return "aec.ambiguous_preview"
    return f"aec.{code}" if code in ("silent", "unrelated", "ambiguous") else "aec.invalid"
