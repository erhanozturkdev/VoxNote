# User Guide

- [The main window](#the-main-window)
- [Starting and stopping a recording](#starting-and-stopping-a-recording)
- [What the status means](#what-the-status-means)
- [Choosing a microphone](#choosing-a-microphone)
- [How speech is split into segments](#how-speech-is-split-into-segments)
- [Understanding detected languages](#understanding-detected-languages)
- [Improving accuracy](#improving-accuracy)
- [Changing the save folder](#changing-the-save-folder)
- [Changing the file name](#changing-the-file-name)
- [Selecting the export format](#selecting-the-export-format)
- [Saving automatically or on request](#saving-automatically-or-on-request)
- [Choosing what a document contains](#choosing-what-a-document-contains)
- [The edge bar](#the-edge-bar)
- [Shortcuts that work everywhere](#shortcuts-that-work-everywhere)
- [Finding and opening exported files](#finding-and-opening-exported-files)
- [If saving fails](#if-saving-fails)
- [Recovering a session after a crash](#recovering-a-session-after-a-crash)
- [Settings reference](#settings-reference)
- [Appearance: light, dark or system](#appearance-light-dark-or-system)
- [Help inside the application](#help-inside-the-application)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Working offline](#working-offline)
- [Tips for good results](#tips-for-good-results)

## The main window

![Main window](images/main-recording.png)

From top to bottom:

1. **Transcript** – the languages detected in this session, the appearance,
   **Help** and **Settings** buttons, and below them the text recognised so
   far. The **strip** on the left draws your voice; every sentence stands
   beside the moment it was spoken.
2. **Now** – the elapsed time, the large button that starts and stops the
   recording, the current status, the microphone selection with its refresh
   button, and **Copy Text** and **Save As…**.
3. **Output** – the file name that will be used, or the saved file with **Open
   File** and **Open Folder**; the save folder with a button to open it and
   one to change it; the file format and the **Document Content** button; the
   speech model with the device it runs on; and **Save automatically**.

### Reading the strip

| On the strip | Meaning |
| --- | --- |
| Red strokes | Speech that was heard but is not written yet |
| Dark strokes | Speech whose words are in the transcript |
| Grey strokes | Sound that is not speech, or silence |
| Torn edges with a time | A long silence that was cut out, and how long it was |
| Thin line to a sentence | The sentence had to move down a little; the line shows where it belongs |

The view follows the recording. Scroll up to read something earlier: it then
stays there until you scroll back to the end. The strip is drawn from loudness
values that are kept in memory only and never saved.

The content never becomes wider than about 1120 pixels. In a maximised window
it stays in the middle with empty margins left and right; the reasons are
explained in [DESIGN_RATIONALE.md](DESIGN_RATIONALE.md).

Messages that need your attention appear above the transcript
(problems with the microphone or the model) or in the Output section (results
of saving). They do not block the window.

## Starting and stopping a recording

1. Wait until the status shows **Ready** and the last line shows the model,
   for example `Model: large-v3-turbo · GPU (NVIDIA CUDA, float16)`. While the model is
   loading, **Start Recording** is disabled; its tooltip tells you why.
2. Press **Start Recording** or `Ctrl+R`. The status changes to **Recording**
   and the timer starts.
3. Speak. The strip draws your voice, in red while its words are still to be
   written. Each time you pause, the utterance you just finished is
   recognised and added to the transcript.
4. Press the same button, now **Stop Recording**, or `Ctrl+E`.
   - The microphone is released immediately.
   - Speech that was still being processed is **not** discarded: the status
     shows **Processing speech** until everything has been recognised.
   - The transcript is then saved automatically (**Saving file**) and the
     status changes to **Completed**. The Output section shows the full path
     of the new file.

Only one recording can run at a time. While a recording is running or being
processed, a second one cannot be started, and the microphone selection and
**Settings** are disabled.

Closing the window during a recording asks whether to stop and save first.
Nothing is thrown away without asking.

## What the status means

| Status | Meaning |
| --- | --- |
| Ready | Nothing is running. You can start a recording. |
| Recording | The microphone is open and VoxNote is listening. |
| Recording · speech detected | Speech is being captured right now. |
| Processing speech | Recording has stopped; remaining speech is being recognised. If more than a second of speech is waiting, the remaining amount is shown. |
| Saving file | The transcript is being written to disk. |
| Completed | The session is finished. Either a file was saved (its path is shown) or no speech was detected and no file was created. |
| Error | Something failed. A message explains what happened and what you can do. The transcript, if any, is still available. |

## Choosing a microphone

The **Microphone** list in the main window shows all input devices.

- **System default microphone** follows the device selected in the Windows
  sound settings. This is the initial choice.
- Select a specific device to always use it, even when the Windows default
  changes.
- The refresh button (the circular arrow) looks for devices that were
  connected after VoxNote started.
- If the selected microphone is not connected when you start a recording,
  the system default is used instead.

Your choice is remembered. The microphone is chosen only here, in the main
window.

Watch the strip to check that the right microphone is active: the strokes
should become clearly wider when you speak. If they stay narrow, see
[TROUBLESHOOTING.md](TROUBLESHOOTING.md#microphone-problems).

## How speech is split into segments

VoxNote listens for speech and ignores silence.

- An utterance **starts** when speech is detected. A short stretch of audio
  from just before that moment is included, so the first syllable is complete.
- **Short pauses** (by default up to 1.2 seconds) stay inside the utterance,
  so a breath in the middle of a long sentence does not split it.
- The utterance **ends** after a longer pause. It is then recognised and
  appears in the transcript, with the time at which it started.
- Sounds shorter than a quarter of a second, such as a click, are ignored.
- If you speak for a long time without pausing, the utterance is cut at the
  next short pause once it approaches 28 seconds, because the recognition
  model works on at most 30 seconds at a time.

If your sentences are split too often, increase **Pause that ends a
segment** in **Settings › Recording**. If text appears too late, decrease it.

## Understanding detected languages

VoxNote does not ask which language you speak. For every utterance the model
estimates the language and the utterance is written in that language.

- The transcript shows a heading with the language name each time the
  language changes.
- The line next to the globe symbol above the transcript lists every language
  of the session, in the order in which each was first detected with
  confidence. The same list is
  written into the exported file.
- You can switch languages between utterances. Make a short pause when you
  switch, so that the two languages end up in separate utterances.

Things to know:

- Detection works per utterance. A sentence that mixes two languages is
  treated as one language, and words from the other language may come out
  translated or garbled.
- One-word utterances are hard to identify. When the model is unsure, VoxNote
  prefers a language that was already used in the session, as long as the
  model considers it plausible. This avoids random switches to unrelated
  languages, but it cannot make a short utterance reliable.
- The interface language (Settings › General) has no influence on recognition.

## Improving accuracy

Three settings in **Settings › Recognition** have the largest effect.

**Spoken languages.** Press **Choose…** and tick the languages you actually
speak, for example English and Turkish. Without a selection the model picks
from about a hundred languages for every utterance, and a short phrase can
land in an unrelated one (Arabic, Swedish, Portuguese …). With a selection it
decides between the ticked languages for short and unclear phrases, and the
main window shows "· preferring …" next to the detected languages as a
reminder. A sentence that is clearly spoken in another language (the model
is at least 90 % sure and the utterance is longer than 1.5 seconds) is still
recognised and labelled as that language, so nothing is filed under the
wrong heading. Add every language you use regularly anyway: short phrases in
a language that is not ticked are assigned to a ticked one. Leave everything unticked if you
want every language to be possible. With a single language ticked, short and unclear speech is always
transcribed in that language.

**Speech model.** Large v3 Turbo is the default: fast and accurate. Large v3
is the full-size model; published comparisons report it as more accurate for
languages other than English, such as Turkish, at two to three times the
processing time and twice the download. Medium and Small are faster on
computers without a graphics card but make more mistakes. A model is downloaded once when it is first selected.

**Names and special words.** Enter names, places or technical terms,
separated by commas, for example `Gesi, Kayseri, Erhan`. The recogniser is
told about these spellings and prefers them when it hears something similar.
The transcript is not searched and replaced afterwards; the words only
influence recognition. Keep the list short and limited to words you really
use, because listed words can occasionally appear where something similar
was said.

**Speaking one language only.** If a whole session is in one language, tick
only that language. Recognition then never has to guess the language, which
removes the most common error with dialects and accents: a sentence being
mistaken for another language.

Beyond the settings:

- Speak in complete sentences. A single word on its own is the hardest thing
  to recognise.
- Use a headset or a microphone close to your mouth.
- VoxNote does not check pronunciation. A word that is pronounced unclearly is
  written as the nearest word the model knows.

## Changing the save folder

Quick way: press **Change…** next to **Save folder** in the main window and
pick a folder.

In **Settings › General › Save folder** you can also type a path or press
**Browse…**.

- The folder is checked when you confirm. If it does not exist, VoxNote
  offers to create it. If it cannot be written to, you are told and the
  setting is not accepted.
- The folder is remembered between starts.
- The initial folder is `VoxNote` inside your Documents folder, wherever
  Windows keeps it (including a Documents folder moved to OneDrive).
- If the folder becomes unavailable later (for example a removed USB drive),
  VoxNote reports this when you press **Start Recording**, before you speak,
  and offers to choose another folder.

## Changing the file name

**Settings › General › File name** contains a template. Placeholders in curly
brackets are replaced when a file is saved:

| Placeholder | Replaced with | Example |
| --- | --- | --- |
| `{date}` | Date the session started | `2026-10-03` |
| `{time}` | Time the session started | `14-30-00` |
| `{languages}` | Detected language codes, or `none` | `en-tr` |
| `{duration}` | Length of the recording | `00h05m24s` |
| `{session_id}` | Unique identifier of the session | `3f9a1c2e` |

The default template is `{date}_{time}_{languages}`, which produces names
such as `2026-10-03_14-30-00_en-tr.md`.

- You can add your own text: `interview_{date}` gives
  `interview_2026-10-03.md`.
- A **preview** below the field shows the resulting name as you type.
- An unknown placeholder or an unclosed bracket is reported immediately and
  **Save** is disabled until it is fixed.
- Characters that are not allowed in file names (`< > : " / \ | ? *`) are
  replaced with `_`. A template can never place a file outside the save
  folder.
- If a file with the same name already exists, a number is appended
  (`name_2.md`, `name_3.md`, …). Existing files are never overwritten by
  automatic saving.

## Selecting the export format

Choose the format in the **Format** list of the main window or in
**Settings › General › File format**: Markdown, plain text, JSON, Word or
PDF. The choice applies to the next automatic save and is remembered.

To get the same session in another format, use **Save As…** after the
recording: pick the format in the file dialog. You can do this as often as
you like until you start the next recording.

**Settings › General › Documents** offers *Open the document after it has
been saved*, which opens the file with the program Windows associates with
its type.

See [EXPORT_FORMATS.md](EXPORT_FORMATS.md) for what each format looks like.

## Saving automatically or on request

The **Save automatically** box in the Output section decides what happens
when a recording ends.

| Setting | Behaviour |
| --- | --- |
| Ticked (default) | The transcript is saved to the save folder as soon as it has been processed. |
| Not ticked | Nothing is written. A message asks "Do you want to save the transcript?" with three choices: **Save** (to the save folder), **Save As…** (choose place and format) and **Don't Save** (discard the transcript). |

![Save prompt](images/main-save-prompt.png)

The box can be changed at any time, also during a recording. While you have
not decided, the transcript stays in the window; if VoxNote is closed in that
state, it is offered for recovery at the next start. **Don't Save** removes
it permanently.

## Choosing what a document contains

The **Document Content** button in the Output section opens a small panel.
It can be opened at any time, also while a recording is running; the choices
apply to the next document that is saved and are remembered.

![Document content panel](images/content-panel.png)

**Layout**

| Option | Result |
| --- | --- |
| One line per sentence | Each recognised sentence on its own line (default) |
| One continuous paragraph | The whole transcript as a single paragraph, sentences separated by a space |
| Time at the start of each line | `[00:01:23]` in front of every line (line layout only) |
| Language headings | A heading whenever the language changes (line layout only) |

**Include**

| Option | What is written |
| --- | --- |
| Title and section headings | "Speaking Session" and "Transcript" |
| Date | Start of the recording |
| Languages | Detected languages |
| Duration | Length of the recording |
| Session ID | Random identifier of the session |
| Speech model | Model that produced the transcript |

To get a file that contains nothing but your words as one paragraph, choose
*One continuous paragraph* and untick everything under *Include*.

Notes:

- The words themselves are never changed, whatever you choose.
- The transcript preview in the window always shows one line per sentence; it
  follows only the timestamp option.
- JSON files always contain everything, because they are meant for programs.
- **Save As…** uses the same choices, so you can change them after a recording
  and save the same session again.

## The edge bar

The edge bar is a small bar that waits at the left or right edge of the
screen, on top of other windows. Only a thin strip is visible. Move
the pointer onto the strip and the bar slides out; move away and it slides
back after a moment.

![Edge bar](images/edge-bar.png)

| Element | Function |
| --- | --- |
| Large button | Starts a recording; while recording it stops it |
| Time | Elapsed recording time |
| Window button | Brings the VoxNote window to the front |
| Strip | Grey normally, red while a recording is running, so you can see the state without opening the bar |

If a recording cannot start, or ends because the microphone fails, the
VoxNote window comes to the front and says why. This also applies to the
shortcut `Ctrl+Alt+R`.

Choose the edge, or switch the bar off, in **Settings › General › Edge bar**.
The bar exists while VoxNote is running; closing the main window ends
VoxNote and removes the bar. Minimise the window instead if you want to keep
working with the bar only.

## Shortcuts that work everywhere

| Shortcut | Works | Action |
| --- | --- | --- |
| `Ctrl+Alt+R` | In any application, while VoxNote is running | Start a recording, or stop the running one and save it |
| `Ctrl+Alt+V` | In Windows, also when VoxNote is not running | Start VoxNote, or bring its window to the front if it is already running |

- `Ctrl+Alt+R` can be switched off in **Settings › General › Shortcuts**. If
  another program already uses this combination, VoxNote says so and works
  without it.
- `Ctrl+Alt+V` is a property of the VoxNote shortcut in the Start menu and on
  the desktop, set by the installer and by `tools\install_local.ps1`. To
  change it, right-click the shortcut, choose **Properties** and edit
  **Shortcut key**. Windows only honours it while the shortcut file exists.
- Only one VoxNote runs at a time: starting it again shows the existing
  window.

## Finding and opening exported files

After a successful save, the Output section shows the full path of the
file.

- **Open File** (beside the path) opens it with the default program for
  its type.
- **Open Folder** (beside the path, the folder button next to the save
  folder, or `Ctrl+O`) opens the folder in File Explorer with the file
  selected. Before any file was saved, it opens the save folder.
- **Copy Text** (`Ctrl+Shift+C`) copies the transcript text, without
  timestamps and headings, to the clipboard.

## If saving fails

If the file cannot be written (folder removed, no permission, disk full), the
status changes to **Error** and a message explains the reason. **Your
transcript is not lost:**

- it stays visible in the window,
- **Save** tries the configured folder again (after you fixed the problem or
  chose another folder with **Change…**),
- **Save As…** lets you choose any other place and format.

VoxNote never reports a file as saved unless it was written completely.

## Recovering a session after a crash

While you record, each recognised utterance is also written to a small
recovery file on your computer. If VoxNote or the computer stops
unexpectedly, the next start shows:

> *1 session(s) were not saved the last time the application ran. Do you want
> to recover and save them now?*

- **Recover and Save** loads the transcript and saves it using your current
  folder, file name and format settings.
- **Discard** deletes the recovery data permanently.
- **Decide Later** keeps it and asks again at the next start.

Speech that had been captured but not yet recognised at the moment of the
crash cannot be recovered, because audio is only kept in memory. The recovery
file is deleted automatically as soon as a session has been saved.

## Settings reference

Open with the **Settings** button or `Ctrl+,`. Changes take effect when you
press **Save**. **Cancel** discards them. **Restore Defaults** fills the form
with the default values but still needs **Save** to apply. The window is only
as tall as the selected tab needs.

### General

![Settings, General](images/settings-general.png)

| Setting | Description | Default |
| --- | --- | --- |
| Interface language | Language of menus and messages | English |
| Appearance | Same as system, Light or Dark | Same as system |
| Save folder | Where transcripts are saved automatically | `Documents\VoxNote` |
| File format | Format used for automatic saving | Markdown |
| File name | File name template | `{date}_{time}_{languages}` |
| Open the document after it has been saved | Opens the file automatically | Off |
| Edge bar | Off, left screen edge or right screen edge | Right screen edge |
| Shortcuts | Start and stop recording with `Ctrl+Alt+R` from any application | On |

### Recognition

![Settings, Recognition](images/settings-recognition.png)

| Setting | Description | Default |
| --- | --- | --- |
| Speech model | Large v3 Turbo, Large v3, Medium or Small. The line below shows whether the model is already on this computer. | Large v3 Turbo |
| Spoken languages | Languages recognition is limited to; **Choose…** opens a searchable list | All languages |
| Names and special words | Comma-separated words that should be recognised reliably | empty |
| Write down unclear speech as well | On: everything that was heard is written, even text the recogniser is unsure about. Off: uncertain and repetitive parts are left out, which can remove real speech. | On |
| Processing device | Automatic (GPU if it works, otherwise CPU), graphics card, or processor. The line below shows what is in use and why. | Automatic |
| Folders | **Open Model Folder** and **Open Log Folder** | |

Changing the model or the processing device reloads the model after you
save, which takes a few seconds, or longer if the model has to be downloaded
first.

### Recording

![Settings, Recording](images/settings-recording.png)

| Setting | Description | Default | Range |
| --- | --- | --- | --- |
| Pause that ends a segment | Silence needed to finish an utterance | 1200 ms | 200–5000 ms |
| Speech sensitivity | Probability above which sound counts as speech. Lower = more sensitive. | 0.50 | 0.10–0.95 |
| Keep the raw audio of each session | Stores a WAV file per session for troubleshooting | Off | |

**Advanced options** unfolds four settings that rarely need changing:

![Settings, Recording with advanced options](images/settings-recording-advanced.png)

| Setting | Description | Default | Range |
| --- | --- | --- | --- |
| Shortest speech | Utterances with less speech than this are ignored | 250 ms | 50–2000 ms |
| Longest segment | Length at which continuous speech is cut | 28 s | 5–30 s |
| Lead-in | Audio kept before detected speech | 300 ms | 0–1000 ms |
| Lead-out | Audio kept after speech ends | 300 ms | 0–1000 ms |

## Appearance: light, dark or system

VoxNote has three appearance modes:

| Mode | Behaviour |
| --- | --- |
| Same as system | Follows the Windows setting (*Settings › Personalisation › Colours*), also while VoxNote is running |
| Light | Always light |
| Dark | Always dark |

Switch in any of these ways:

- press `Ctrl+T`,
- click the appearance button at the top right, which names the current mode
  (in a narrow window: a monitor, a sun or a moon),
- choose it under **Settings › General › Appearance**.

Each press moves to the next mode: system, light, dark, and back to system.
The choice is remembered, takes effect immediately and works during a
recording. The current mode is shown in the button's tooltip.

## Help inside the application

The **Help** button (`F1`) opens a window with three tabs:

- **Getting Started** – five steps from choosing the microphone to improving
  accuracy, followed by the list of keyboard shortcuts. This tab is shown
  automatically the first time VoxNote starts, and never again unasked.

- **Questions and Answers** – short answers to the most common questions:
  internet use, privacy, languages, accuracy, delays, file locations, the
  graphics card and crash recovery.
- **About** – version, a summary of what the application does, the privacy
  statement, the components it is built with, the license, a button to the
  project website and a button that opens the log folder.

![Help, Getting Started](images/help-start.png)

![Help, Questions and Answers](images/help-questions.png)

![Help, About](images/help-about.png)

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl+R` | Start recording |
| `Ctrl+E` | Stop recording and save |
| `Ctrl+Shift+S` | Save As… |
| `Ctrl+Shift+C` | Copy transcript text |
| `Ctrl+O` | Open the folder of the saved file |
| `Ctrl+,` | Open Settings |
| `F1` | Open Help |
| `Ctrl+T` | Switch appearance: system, light, dark |
| `Ctrl+Alt+R` | Start or stop recording from any application |
| `Ctrl+Alt+V` | Start VoxNote or bring it to the front (shortcut key of the installed icon) |
| `Tab` / `Shift+Tab` | Move between controls |
| `Space` / `Enter` | Activate the focused button |

## Working offline

After the model has been downloaded once, VoxNote needs no internet
connection. You can disconnect the computer from the network and record,
transcribe and export as usual. On start, VoxNote looks for the model on
disk first and does not contact any server when it is found.

## Tips for good results

- Use a headset or a microphone close to your mouth. Laptop microphones pick
  up room noise and fan noise.
- Speak in complete sentences and pause briefly between them.
- Pause when you change language.
- Avoid very short, isolated words when the language matters.
- Tick your languages in **Settings › Recognition › Spoken languages**.
- In a noisy room, raise **Speech sensitivity** (for example to 0.6–0.7) so
  that noise is not mistaken for speech.
- If first or last syllables are missing, increase **Lead-in** or
  **Lead-out** (**Settings › Recording › Advanced options**).
