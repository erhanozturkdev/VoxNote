# Design Rationale

This document explains **why the VoxNote interface looks the way it does**.
Each decision is tied to a finding or guideline from the human-computer
interaction literature, listed under [References](#references).

Two things should be said first:

- **There is no single "most pleasing" interface in the literature.** Research
  does not hand out a finished layout. What it offers is a set of
  well-replicated regularities about how people read, aim, group and judge
  what they see. The interface was designed to respect those regularities.
- **The design has not been tested with users.** The principles below are
  evidence-based; whether this particular application of them works well for
  VoxNote's users still has to be shown by observation. See
  [UI_DESIGN_REVIEW.md](UI_DESIGN_REVIEW.md) for a self-assessment against
  Shneiderman's Eight Golden Rules.

- [The problem: a window that became too wide](#the-problem-a-window-that-became-too-wide)
- [Decision 1: a centred column with a maximum width](#decision-1-a-centred-column-with-a-maximum-width)
- [Decision 2: a limited line length in the transcript](#decision-2-a-limited-line-length-in-the-transcript)
- [Decision 3: related controls stay together](#decision-3-related-controls-stay-together)
- [Decision 4: low visual complexity and a familiar structure](#decision-4-low-visual-complexity-and-a-familiar-structure)
- [Decision 5: one colour, and neutrals](#decision-5-one-colour-and-neutrals)
- [Decision 6: an icon that shows what the application does](#decision-6-an-icon-that-shows-what-the-application-does)
- [Decision 7: few choices on the surface](#decision-7-few-choices-on-the-surface)
- [Decision 8: appearance is the user's choice](#decision-8-appearance-is-the-users-choice)
- [Decision 9: the transcript stands beside its sound](#decision-9-the-transcript-stands-beside-its-sound)
- [What was deliberately not done](#what-was-deliberately-not-done)
- [References](#references)

## The problem: a window that became too wide

In version 0.2.0 every element stretched to the full width of the window. At
the default window size that looked fine. Maximised on a 1920-pixel screen it
did not:

- the microphone list became about 1,400 pixels wide for a text of 25
  characters,
- the *Start Recording* button sat at the far left and the timer and status
  at the far right, more than 1,500 pixels apart,
- *Copy Text* and *Save As…* were a full screen width away from the
  transcript heading they belong to,
- a long transcript line could run across the whole screen,
- the model information sat alone in the bottom-right corner.

The window looked "stretched" because the *content* did not need that much
room; only the *empty space between* things grew. Three separate findings
explain why this is unpleasant and slower to use.

| Finding | What it predicts for a stretched window |
| --- | --- |
| **Fitts's law** (Fitts, 1954): the time to reach a target grows with its distance and shrinks with its size. | Moving between *Start*, the status and the output buttons takes longer the further apart they are. Wider controls do not compensate, because the buttons themselves did not grow. |
| **Gestalt principle of proximity** (Wertheimer, 1923): elements that are close together are perceived as belonging together. | Controls that belong together but are far apart stop reading as a group. The eye has to search for the status instead of finding it next to the button that changes it. |
| **Line length and reading** (Dyson & Haselgrove, 2001; WCAG 2.2, criterion 1.4.8): comprehension was best at about 55 characters per line and worse at 100; the accessibility guideline sets 80 characters as the maximum. | A transcript line spanning a full-HD screen is far beyond what is comfortable to read; the eye loses its place when returning to the start of the next line. |

## Decision 1: a centred column with a maximum width

**What.** All content sits in a column that grows with the window up to
1124 pixels and is then centred, with empty margins on both sides
(`MAX_CONTENT_WIDTH` in `app/main_window.py`). Extra *height* is still given
to the transcript, because more visible lines are useful.

![The window at 1920 pixels width](images/main-maximised.png)

**Why.** The maximum width keeps pointer travel short (Fitts) and keeps
related controls visibly together (proximity), whatever the screen size. It is
the same approach that platform guidelines recommend for large screens, where
content is given a maximum width and margins instead of being stretched
(Material Design 3, "Applying layout"; Apple Human Interface Guidelines,
"Layout"). Centring, rather than left-aligning, keeps the content in the
middle of the user's field of view on wide monitors.

**Why 1124 pixels.** It is the sum of its parts: the time labels, the strip
and a text column with the longest comfortable line. The button, the strip and
the text keep their distances to each other, so maximising the window changes
the surroundings but not the arrangement the user has learned.

## Decision 2: a limited line length in the transcript

**What.** Transcript lines wrap at about 80 characters at the latest, even when the
text area is wider (`MAX_TEXT_WIDTH` in `app/strip.py`). In narrower
windows the text simply follows the window width.

**Why.** Dyson and Haselgrove (2001) measured reading from screen at 25, 55
and 100 characters per line: the medium length gave the best comprehension,
and 100 characters the worst. WCAG 2.2 criterion 1.4.8 (level AAA) asks for
no more than 80 characters per line. Typographic practice gives a similar
range of 45 to 75 characters (Bringhurst, 2004). Eighty is the upper end of
what these sources accept; it was chosen over 55 because transcript entries
are short, timestamped units rather than continuous prose, and wrapping them
early would waste vertical space.

## Decision 3: related controls stay together

**What.**

- One button starts and stops, with the timer on its left and the status on
  its right: the action and its feedback are seen together. Starting and
  stopping are never possible at the same time, so a second button would
  always be a disabled one.
- *Copy Text* and *Save As…* sit directly below the transcript they act on.
- *Open File* and *Open Folder* appear beside the "Saved" path, at the
  moment and place where they are needed, instead of as permanently disabled
  buttons elsewhere.
- Explanations sit directly under the setting they explain.
- Each setting exists in one place only.

**Why.** Proximity (Wertheimer, 1923) lets the layout itself communicate what
belongs together, without lines or labels. Placing a follow-up action where
the result appears also shortens the path to it (Fitts, 1954). Removing
permanently disabled controls follows the "aesthetic and minimalist design"
heuristic: every extra element competes with the relevant ones for attention
(Nielsen, 1994).

## Decision 4: low visual complexity and a familiar structure

**What.** Two areas separated by one line: what has been heard above, the
controls and the destination of the file below. One typeface family (Fira
Sans, whose even figures keep the times and the timer steady); no cards,
shadows, gradients or illustrations; settings at the top right. The name of
the application is left to the title bar.

**Why.** People form a stable aesthetic judgement of an interface within
about 50 milliseconds (Lindgaard et al., 2006). Those first impressions are
most favourable for designs with **low visual complexity** and **high
prototypicality**, that is, designs that look the way people expect this kind
of thing to look (Tuch et al., 2012; Reinecke et al., 2013). The judgement
matters beyond looks: interfaces that are perceived as attractive are also
perceived as easier to use, the "aesthetic-usability effect" (Kurosu &
Kashimura, 1995; Tractinsky, Katz & Ikar, 2000).

## Decision 5: one colour, and neutrals

**What.** One colour family, red, on neutral greys. Red has one meaning,
*sound that is being recorded*: the button that starts a recording, the
recording state, and the part of the strip that has been heard but not yet
written. Everything else is ink on grey, including *Stop Recording*, *Save*,
the selected tab and the focus ring. There is no secondary colour.

- **Errors** use the same red and always say so in words, with the message
  beside them.
- **Success, warnings and notices** are neutral and stated in words. A green
  "saved" would add a colour but no information.
- Differences between surfaces are made with tones of the same grey.

**Why.** Colourfulness is, next to complexity, the second measurable driver
of first impressions; moderate colourfulness is rated better than high
colourfulness (Reinecke et al., 2013). Earlier versions used violet, red,
amber and green together. With one colour left, red on the screen can only
mean one thing, and it is visible from across the room. Because no state is
expressed by colour alone, nothing is lost for people who cannot tell the
colours apart (WCAG 2.2, criterion 1.4.1).

**Why red.** It is the colour recording equipment has always used, so it does
not have to be learned.

Contrast ratios of the theme colours, calculated with the WCAG formula:

| Pair | Light | Dark |
| --- | --- | --- |
| Text on window | 12.0 : 1 | 13.4 : 1 |
| Secondary text on window | 5.9 : 1 | 7.1 : 1 |
| Secondary text on paper | 7.6 : 1 | 8.4 : 1 |
| Secondary text on a grey button | 4.9 : 1 | 5.2 : 1 |
| Label of a grey button | 10.1 : 1 | 9.8 : 1 |
| Label of the start button | 6.6 : 1 | 6.3 : 1 |
| Label of the stop button | 12.0 : 1 | 13.4 : 1 |
| Recording and error text on window | 4.8 : 1 | 5.4 : 1 |
| Error text on paper | 6.3 : 1 | 6.4 : 1 |

All are above the 4.5 : 1 that WCAG 2.2 criterion 1.4.3 requires for normal
text; `tests/test_strip.py` checks this for every combination in use.

## Decision 6: an icon that shows what the application does

**What.** The icon is a V made of the strokes a voice leaves on the strip: two
columns of sound that run together into one line, on a red tile.

![Application icon](../assets/voxnote.png)

**Why.** A microphone would say "audio" but not "transcription", and looks
like the icon of any recording tool. The strokes are the part of the window
people look at while they speak, so the icon and the window recognise each
other, and the letter gives the program a mark of its own. An earlier version
showed the whole strip, with paper, trace and line; below 48 pixels, which is
where a taskbar shows it, nothing of that could be made out.

How it was made usable at every size:

- it is drawn as vectors on a 256-unit grid and rendered separately for nine
  sizes from 16 to 256 pixels, not scaled down from one bitmap;
- small sizes use fewer and thicker strokes, and all edges lie on whole
  pixels, because fine strokes merge into a blur at 16 pixels;
- it uses red and paper only, so it stays legible on light and dark
  taskbars.

The drawing code is `paint_logo` in `tools/make_icon.py`.

## Decision 7: few choices on the surface

**What.** The main window offers one primary action. Settings are split
into three tabs with at most five visible items; four rarely used
speech-detection values are folded away under "Advanced options".

**Why.** The time needed to choose grows with the number of alternatives
(Hick, 1952). Showing only what most people need, and keeping the rest one
step away ("progressive disclosure"), makes the common path fast without
removing control from experienced users, which is also what Shneiderman's
rules on universal usability and reducing memory load ask for.

## Decision 8: appearance is the user's choice

**What.** Three modes, same as system, light and dark, switchable with one
key (`Ctrl+T`), one click or in Settings. The default follows the system.

**Why.** Neither polarity is best for everyone. Experiments on display
polarity found that dark text on a light background gives better legibility
for most readers in normal lighting (Piepenbrock, Mayr, Mund & Buchner,
2013), which is why light is what an unconfigured light-mode system gets.
Many people nevertheless prefer a dark interface in dim surroundings or for
comfort. Following the system by default respects a choice the user has
already made once for the whole computer, and offering an override keeps the
user in control (Shneiderman's seventh rule) without forcing a decision on
anyone.

## Decision 9: the transcript stands beside its sound

**What.** The left side of the window is a strip of paper, as in a chart
recorder. It moves up while you speak; the line above the button is *now*.
Every stroke is a fifth of a second of sound. Each sentence stands beside the
moment it was spoken (`app/strip.py`, geometry in `app/strip_model.py`).

**Why.** Text appears only after a sentence has ended and been recognised.
A level meter answers "am I being heard?" but not "has this been written
down?". On the strip both are visible in one place: red strokes are waiting,
dark strokes have become words, grey strokes were not speech. A gap in the
text can be compared with the sound that belongs to it.

Consequences and how they are handled:

- **Silence costs no space.** A pause longer than about twelve seconds is cut
  out; torn edges and the length of the silence mark the place.
- **Fast speech.** When a sentence needs more lines than its duration offers,
  the paper runs faster there, and a short line connects a sentence that had
  to move with its place on the strip. Sentences never overlap.
- **Reading back.** The view follows *now* until you scroll up, and follows
  again when you return to the end.
- **Privacy.** The strip needs five loudness values per second. They are kept
  in memory for the current session only.

## What was deliberately not done

- **No golden-ratio proportions.** There is no reliable evidence that
  golden-ratio layouts are preferred; the proportions follow content and
  measure instead.
- **No decorative motion.** The strip moves because time passes. When Windows
  is set to show no animations, it advances once per second and the edge bar
  appears without sliding.
- **No custom window chrome or non-standard controls.** Familiar platform
  controls support prototypicality and keyboard and assistive-technology
  behaviour.
- **No claim of optimality.** Width, line length and colour values are
  reasoned choices inside ranges the literature supports, not measured optima
  for this application.

## References

- Bringhurst, R. (2004). *The Elements of Typographic Style* (3rd ed.).
  Hartley & Marks.
- Dyson, M. C., & Haselgrove, M. (2001). The influence of reading speed and
  line length on the effectiveness of reading from screen. *International
  Journal of Human-Computer Studies, 54*(4), 585–612.
- Fitts, P. M. (1954). The information capacity of the human motor system in
  controlling the amplitude of movement. *Journal of Experimental Psychology,
  47*(6), 381–391.
- Hick, W. E. (1952). On the rate of gain of information. *Quarterly Journal
  of Experimental Psychology, 4*(1), 11–26.
- Kurosu, M., & Kashimura, K. (1995). Apparent usability vs. inherent
  usability. *CHI '95 Conference Companion*, 292–293.
- Lindgaard, G., Fernandes, G., Dudek, C., & Brown, J. (2006). Attention web
  designers: You have 50 milliseconds to make a good first impression!
  *Behaviour & Information Technology, 25*(2), 115–126.
- Nielsen, J. (1994). Enhancing the explanatory power of usability
  heuristics. *CHI '94 Proceedings*, 152–158.
- Palmer, S. E., & Schloss, K. B. (2010). An ecological valence theory of
  human color preference. *Proceedings of the National Academy of Sciences,
  107*(19), 8877–8882.
- Piepenbrock, C., Mayr, S., Mund, I., & Buchner, A. (2013). Positive display
  polarity is advantageous for both younger and older adults. *Ergonomics,
  56*(7), 1116–1124.
- Reinecke, K., Yeh, T., Miratrix, L., Mardiko, R., Zhao, Y., Liu, J., &
  Gajos, K. Z. (2013). Predicting users' first impressions of website
  aesthetics with a quantification of perceived visual complexity and
  colorfulness. *CHI '13 Proceedings*, 2049–2058.
- Shneiderman, B., Plaisant, C., Cohen, M., Jacobs, S., Elmqvist, N., &
  Diakopoulos, N. (2016). *Designing the User Interface* (6th ed.). Pearson.
- Tractinsky, N., Katz, A. S., & Ikar, D. (2000). What is beautiful is
  usable. *Interacting with Computers, 13*(2), 127–145.
- Tuch, A. N., Presslaber, E. E., Stöcklin, M., Opwis, K., & Bargas-Avila,
  J. A. (2012). The role of visual complexity and prototypicality regarding
  first impression of websites. *International Journal of Human-Computer
  Studies, 70*(11), 794–811.
- Wertheimer, M. (1923). Untersuchungen zur Lehre von der Gestalt II.
  *Psychologische Forschung, 4*, 301–350.
- W3C (2023). *Web Content Accessibility Guidelines (WCAG) 2.2*, success
  criteria 1.4.3 (Contrast, Minimum) and 1.4.8 (Visual Presentation).
- Google. *Material Design 3: Applying layout.* Apple. *Human Interface
  Guidelines: Layout.*
