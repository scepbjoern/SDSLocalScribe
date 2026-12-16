<p align="center"><img src="cohere_gui/assets/app_icon.svg" alt="" width="96"></p>

<h1 align="center">Cohere Transcribe GUI</h1>

<p align="center">
Turn audio and video into subtitles. Everything runs on your own computer; nothing is uploaded.<br>
<b>English</b> | <a href="README.zh-TW.md">繁體中文</a> | <a href="README.zh-CN.md">简体中文</a>
</p>

![The Results & export page](docs/images/results-en.png)

Uses the [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) speech recognition model.
This is an independent community project, not made by Cohere.

## Download and install (Windows)

> For local-only loading, [run this version from source](#run-from-source). The upstream Windows release linked below may download models automatically.

1. From the [latest release](https://github.com/nbswords/cohere-transcribe-gui/releases/latest), download **both** .zip files: `….part1.zip` and `….part2.zip`.
2. Extract **both into the same folder**: right-click a file → **Extract All…** → choose the same destination both times.
3. Open the `CohereTranscribeGUI` folder and double-click **CohereTranscribeGUI.exe**.
   If Windows says "Windows protected your PC", click **More info** → **Run anyway**.

> Why two files? The app is about 5 GB, and GitHub allows at most 2 GB per file.

| You need | |
| --- | --- |
| System | Windows 10 or 11, 64-bit. For Linux, see [Run from source](#run-from-source) |
| Graphics card | NVIDIA with 8 GB of memory or more (4 GB for the nano model), driver 570 or later. Without one it runs on the CPU, much slower |
| Disk space | About 13 GB. Delete the .zip files after installing to get back to about 10 GB |

## Features

- Transcribes many audio or video files at once (mp3, wav, m4a, flac, mp4, mkv, mov, …)
- 14 languages, or detects the language for you: Arabic, Chinese, Dutch, English, French, German, Greek, Italian, Japanese, Korean, Polish, Portuguese, Spanish, Vietnamese
- Exports SRT, VTT, TXT, LRC, ASS and SMI
- Karaoke: ASS that colours each word as it is sung (PotPlayer, mpv, VLC) and LRC with a time on every word (foobar2000 and other music players)
- Lets you fix subtitle text and times before exporting
- Can convert Chinese to Traditional (Taiwan wording) or Simplified
- Interface in English, 繁體中文 and 简体中文

It does not label speakers or translate (the model does neither).

## How to use it

![The Transcribe page](docs/images/transcribe-en.png)

Before the first transcription, open **Model → Local folder…** and select a complete Cohere Transcribe 2.0 (2B or nano) folder containing `config.json`, weights, processor and tokenizer files, and `alignment_tokenizer/`. The named 2B and nano options use only the tested revisions in the local Hugging Face cache. **Start** and **Load model** never download models in this version.

1. **Transcribe**: add files (or drag them onto the window), pick the language, press **Start**.
2. On **Results & export**, double-click to correct subtitles, select formats and export. **Output folder** applies to all profiles and is saved when you close the app. Leave it empty to export next to each source file.
3. **Model** lets you switch models or use the CPU.
4. **Settings** (gear, bottom left): interface language and light or dark theme.

**Listen while reviewing (source version).** On **Results & export**, click ▶ beside a line to play from its current start time. Pause, go back five seconds, drag the slider or choose a speed (1× is normal). Double-click text or times to edit. The first play prepares the transcribed track in memory from the local file, including any initial delay. Keep the original file in place. Changing results stops playback. If the track or audio output is unavailable, you can still edit and export.

**Audio tracks (source version).** Double-click a file on **Transcribe** or select it and click **Audio tracks…**. Check one or more tracks. Track 1 is the default and counts only audio streams. **Start** fixes the selection for the batch. Removing and adding the file resets it. Profiles do not store track choices. Each track keeps its own timing, including any initial delay. Missing or unreadable tracks are reported individually. The other tracks continue.

On **Results & export**, choose a track to review or edit. Running it again refreshes an untouched result. An edited result stays available alongside a new numbered version until you close the window. **Export current** writes the selected result. **Export all** includes every version. Track 1 keeps the source name. Other tracks use names such as `talk_track-2.srt`, with `_v2` added for a second version. Check the replacement prompt before overwriting existing files.

**Acoustic echo cancellation (AEC, source version).** Off by default. In **Audio tracks…**, check the microphone for transcription. Enable **Cancel microphone echo (AEC)** and choose both tracks by number and title. Use the direct playback signal as reference. A full mix contains the microphone and can remove local speech. Check the reference above only if you also want its original transcript. These choices belong to this file only.

Click **Preview AEC** to listen before loading a model. **Start** applies the same processing before voice detection and transcription, preserving the microphone timeline. The result player checks both input tracks and the processed samples. Preparation uses memory and can take time on long recordings. No audio copy is saved. Original and processed results stay separate. Even custom export names include a suffix such as `_AEC-mic-2-ref-3`.

With voice detection off, only AEC microphone jobs split at runs of at least 1.5 seconds of exact digital silence. Each adjacent segment keeps 300 ms of silence and its original time offset. Playback and verification use the full recording.

This Python example uses a loaded `CohereTranscriber` named `engine`, microphone track 2 and direct playback track 3.

```python
from cohere_asr.request import EchoCancellation, TranscriptionRequest

path = "meeting.mkv"
request = TranscriptionRequest(audio_tracks={path: 2},
                               echo_cancellation={path: EchoCancellation(microphone=2, reference=3)})
result = engine.transcribe(path, request)
```

For both transcripts use `audio_tracks={path: (2, 3)}` and `engine.transcribe_files([path], request, events)`. A poor match can fail the microphone job. Noise, changing delays or overlapping speech can leave echo or affect local speech. Listen and verify speaker attribution before export.

**Synthetic ASR check.** One 48-second recording used two pitches of a German synthetic voice, 16 kHz mono PCM tracks and a simulated 72 ms echo with reflections and reverberation. Cohere Transcribe 2.0 (2B) ran locally on CUDA with bfloat16, German verbatim and voice detection off. Counts use aligned word midpoints and omit 0.5 seconds on each side of transitions.

| Input | Echo only, 0–11.5 s | Near only, 12.5–21.5 s | Double-talk, 22.5–35.5 s | Echo only, 36.5–48 s |
|---|---:|---:|---:|---:|
| Original microphone | 21 | 21 | 23 | 21 |
| AEC microphone | 0 | 21 | 23 | 0 |
| Direct playback | 21 | 0 | 26 | 21 |

The microphone word sequences before and after AEC matched in both middle windows after case folding and punctuation removal. Transcribing playback alongside the microphone preserved the counts and the original playback samples.

A second check reconstructed the microphone and playback tracks exactly (0 differences in 768,000 samples per track). For double-talk (22.5 ≤ word midpoint < 35.5 s), the comparison used recognition of the isolated synthetic near voice at the same level. Words were normalized with NFKC, case folding and alphanumeric filtering. At the original level, both microphone runs matched all 23 comparison words with zero edits. With the near voice 12 dB quieter and unchanged echo and playback, the original microphone needed 27 edits against 23 words and AEC needed zero. The comparison used model output without a human transcript. This single example cannot establish speaker identity or accuracy on real conversations. See [signal tests and limits](docs/echo.md), especially for quiet speech.

**File names (source version).** In **Results & export → File names…**, type a pattern or click fields to insert them. For example, `{source}_{profile}_{date}_{language}_T{track}_v{version}` uses the source name without its extension, the profile selected at Start (`manual` if none), the local Start date (YYYY-MM-DD), the result language code, audio track number and result version. Both numbers start at 1. Switching profiles later leaves the result details unchanged.

Check the preview for the selected result. Leave out folders and extensions. Each format adds its own extension. Windows-unsafe characters in field values become underscores. If names coincide in one output folder, later results get ` (2)`, ` (3)` and so on, even when exporting just one result. Confirm existing paths before replacing them. **OK** saves the pattern for all profiles in `export-names.json` beside `settings.json`. **Restore default → OK** returns to automatic track and version suffixes.

On Windows, keep the full path below 260 UTF-16 units and avoid names resembling 8.3 aliases such as `SYNTHE~1`. The preview also checks space for a temporary file in the same folder. If a target changes during confirmation, export stops. Check the files before retrying.

**Manual Gemini export (source version).** Select the track and version in **Results & export → Gemini text…**. Edit the prompt, optionally include timestamps and review the preview. It uses the corrected lines and skips cleared ones. **Save UTF-8 text…** suggests the export name with `_gemini.txt` appended. If the suggestion is invalid, choose your own file name. Choose a local destination and check any replacement prompt. **Copy text** puts the preview on the clipboard only when clicked. The app sends nothing to Gemini. Review sensitive details before sharing the text yourself.

**Prompt templates.** The template list includes five built-in prompts in Swiss Standard German for a short summary, meeting minutes, tasks and decisions, transcript cleanup, and a follow-up email. Edit the selected prompt in the draft, use **Revert** to restore it, or select **Save prompt as…** to keep an editable personal copy.

**Open the output folder.** Select **Open folder** next to **Output folder** to open the configured folder in your file manager. With a blank field, the button opens the selected result's source folder. The folder must already exist.

Use **Save prompt as…** to name a reusable prompt. Select a template to load, update, rename or delete it. **Revert** restores the selected prompt and discards your draft. Only template names and prompt text are stored in `prompt-templates.json` beside `settings.json`, shared across profiles. Keep private content out of the prompt if you save it.

**Local profiles (source version).** Choose the model or folder, device and precision on **Model**. On **Transcribe**, set the language, transcript style, silence detection and threshold, Chinese characters and content type. Use **Save as…** to name this combination. Select a profile before pressing **Start**. Switching profiles keeps your files, results, export options and app settings in place. Profile controls are locked during loading and transcription.

**Modified** means the current values differ from the saved profile. **Revert** restores it. **Update** replaces it after confirmation. Use **Rename…** or **Delete** for the selected profile. Closing the app saves profiles and current values separately. If a folder moves, select it again on **Model** and update the profile.

Tips:

- **Pick the language when you know it.** Results are steadier than with automatic detection.
- Use the **nano** model on smaller graphics cards or when speed matters most.
- If an older player shows Chinese or Japanese as garbled text, export with "UTF-8 with BOM (older players)".
- For recordings with a lot of quiet or whispered speech, keep **Skip silence** off (it is off by default).
- **Songs and karaoke**: set **Content** to **Songs** so held notes do not split lines, then turn on **Word timing (karaoke)** before exporting ASS or LRC. Sung lyrics have more mistakes than speech, so check the text first.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| Local model missing or incomplete | Choose a complete model folder under **Model → Local folder…**. For a cached model, check **Settings → Model cache folder** or select its snapshot folder directly. |
| "CUDA out of memory" | Close other programs that use the graphics card, or switch to nano on the **Model** page. |
| It only uses the CPU and is slow | Update the NVIDIA driver to version 570 or later. |
| The progress bar stops for a while | Usually laughter or a drawn-out sound being transcribed again; it continues on its own. |
| Something else | In the source version, find `app.log` next to the settings file shown on **Settings**. |

## Accuracy compared with Whisper

Tested on public FLEURS read-speech recordings (one 10–14 minute file per language) on an RTX 4070 Ti. Lower error rates are better; 🥇 marks the best in each column.

| Model | Error rate (en / es / zh / ja / ko) | Speed (× real time) |
| --- | --- | --- |
| Whisper large-v3 | 19.5% / 20.0% / 44.9% / 36.1% / 33.8% | 7× |
| Whisper large-v3-turbo | 12.2% / 4.3% / 10.6% / 13.6% / 17.7% | 48× |
| **Cohere Transcribe 2.0 (this app's default)** | 🥇 **6.4% / 3.5% / 7.5% / 4.4% / 3.4%** | 87× |
| Cohere Transcribe 2.0 nano | 7.1% / 4.1% / 9.4% / 6.4% / 3.7% | 🥇 152× |

Whisper was run with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 1.1.1, the library most Whisper apps use, at its default settings.
With silence skipping or tuned faster-whisper-GUI settings Whisper did better on some languages but much worse on English (68%); Cohere stayed ahead on every long file.

Speed is compared with the audio's own length: 87× means a 10-minute recording takes about 7 seconds.

Read speech is clean; noise, music or casual conversation can change the results. See [benchmarks/](benchmarks/README.md) for the method, every setup and all numbers.

## Run from source

**Windows with an existing environment.** Double-click `SDSLocalScribe.cmd` to use the prepared `.venv` beside it. The launcher installs nothing. To reuse a separate environment, save this as a private `.cmd` outside the checkout, replace the example paths and double-click it.

```bat
@echo off
setlocal
set "SDSLOCALSCRIBE_VENV=D:\Python environments\Speech"
call "D:\Source code\SDSLocalScribe\SDSLocalScribe.cmd"
```

All launch methods use a separate `settings.json` in `%LOCALAPPDATA%\SDSLocalScribe` on Windows or `~/.config/SDSLocalScribe` on Linux by default. Upstream settings are never imported. For a separate set of profiles, add `set "SDSLOCALSCRIBE_CONFIG_DIR=D:\My settings\Speech"` before `call`. Choose a dedicated absolute folder outside the checkout. Only one window can use each settings file at a time.

**New environment.** Run these commands from the root of this source tree. You need git and [uv](https://docs.astral.sh/uv/).

**Windows** (PowerShell; install uv with `winget install astral-sh.uv`):

```powershell
.\setup_env.ps1
.\run_gui.ps1
```

**Linux** (install uv with `curl -LsSf https://astral.sh/uv/install.sh | sh`):

```bash
./setup_env.sh
./run_gui.sh
```

With an older NVIDIA driver, set up with `-Torch cu126` (Linux: `--torch cu126`); without an NVIDIA card, use `cpu`.
If the window does not open on Linux and the error mentions "xcb", run `sudo apt install libxcb-cursor0`.

<details>
<summary>For developers</summary>

- Tests: `.venv\Scripts\python -m unittest discover tests` (Linux: `.venv/bin/python`). None needs the model or a GPU.
- Build the Windows release: `.\packaging\build_exe.ps1 -Version 1.0.0`; it writes to `dist\`.
- An empty **Model cache folder** uses the default Hugging Face cache.
- `transformers` is pinned to a tested development commit, because Cohere Transcribe 2.0 is not in a release yet.

| Folder | What is in it |
| --- | --- |
| `cohere_asr/` | The engine, with no GUI code: audio loading, cutting into pieces, the model, repetition-loop recovery, word timing, line breaking, Chinese conversion, subtitle writers |
| `cohere_gui/` | The PySide6 / QFluentWidgets interface |
| `benchmarks/` | The scripts behind the accuracy comparison |
| `packaging/` | The Windows release build |
| `tests/` | Unit tests |

</details>

## License and credits

- This app grew out of [faster-whisper-GUI](https://github.com/CheshireCC/faster-whisper-GUI) by CheshireCC and keeps its license, **AGPL-3.0** (see [LICENSE](LICENSE)).
- [Cohere Transcribe 2.0](https://huggingface.co/CohereLabs/cohere-transcribe-2.0) is made by Cohere Labs (Apache-2.0). Model files must be supplied separately.
- Built with [PySide6](https://doc.qt.io/qtforpython-6/), [QFluentWidgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets), [Silero VAD](https://github.com/snakers4/silero-vad) and [OpenCC](https://github.com/yichen0831/opencc-python).
