# Themes

A page is one **skeleton** dressed in one **theme**.

- `templates/base.html` is the skeleton, shared by every theme: the sections and their order, the text table `L` (both languages), the numbers, charts, scrolling, counters and tap interactions, plus the layout and typography CSS.
- `templates/themes/<name>/` is a theme: colors, fonts, background shapes and decorative animation. Nothing else.

`scripts/build.py` puts the two together into a single self-contained HTML file. Pick a theme with `--theme <name>` or `"theme": "<name>"` in `config.json` (the flag wins). The default is `classic`; `terminal` and `neon` also ship with the project.

## Files of a theme

| File | Required | What it holds |
|---|---|---|
| `theme.css` | yes | Palette, the tokens below, section color classes, shape classes and their `@keyframes`. Inserted after the skeleton CSS, so it can override any skeleton rule. |
| `sections.html` | no | Per section: a color class and the background decoration. |
| `theme.json` | no | Settings the page script reads (see below), plus `label` and `description` for people. |
| `theme.js` | no | Extra script for effects CSS cannot do. Runs after the skeleton script. |

The folder name is the theme name. Use lowercase letters, digits and hyphens.

## Tokens `theme.css` must define

The skeleton CSS reads only these variables, never a named color. Define all of them, usually in `:root`.

| Token | Used for |
|---|---|
| `--font`, `--num` | body text; big numbers |
| `--page-bg` | page background behind the sections |
| `--bg`, `--fg`, `--a`, `--b` | per section: background, text, accent, second accent. Set defaults on `section` and change them in your section classes. |
| `--on-src` | text on a tool's color bar (sidekicks section) |
| `--on-a`, `--on-b` | text on catchphrase bubbles filled with `--a` / `--b` |
| `--card-bg`, `--card-fg`, `--card-num` | the final title card |
| `--clock-day`, `--clock-night`, `--clock-peak`, `--clock-hi`, `--clock-label` | 24-hour clock bars (normal, 0–4 am, peak hour, tapped) and its hour labels |

## `sections.html`

One marker per section, followed by the decoration for that section. Text before the first marker is ignored.

```html
<!-- @section cover t-ink -->
  <div class="shape ring" style="width:78vmin;height:78vmin;right:-22vmin;top:-20vmin"></div>
  <div class="marq"><span id="marq"></span></div>
<!-- @section total t-red -->
  <div class="shape disc" style="width:60vmin;height:60vmin;right:-18vmin;bottom:-22vmin"></div>
```

- The words after the section id become the section's `class`.
- Section ids: `cover total months streak clockS srcs auto tok habitS modelsS phrS man topicsS maraS firstS final`. An unknown id stops the build with an error.
- Give decoration the class `shape` to get parallax and mouse drift for free (the 2nd and 3rd shape in a section move at different speeds). Draw the shape itself with your own classes in `theme.css`.
- `<span id="marq">` is optional: if a theme has one, the skeleton fills it with the catchphrases.

## `theme.json`

```json
{
  "label": "Classic",
  "description": "One line for people choosing a theme.",
  "confetti": ["#ff4a2e", "#ffdf3d"],
  "sourceColors": {"claude": "#ff6a3d"},
  "extraColors": ["#9be564", "#ffa94d"]
}
```

`confetti` colors the confetti. `sourceColors` overrides the color of a tool (keys: `claude codex cursor hermes openclaw opencode antigravity`); `extraColors` is used for tools without a color. All keys are optional.

## Rules

1. **Do not copy the skeleton.** A theme never contains page logic, the text table, or section markup. If a theme needs something the skeleton cannot do, change `base.html` so every theme gets it.
2. **Self-contained.** No web fonts, images or scripts from the network, no extra files at view time. Use system fonts, CSS, inline SVG or `data:` URLs.
3. **Respect reduced motion.** The skeleton turns off animations and transitions under `prefers-reduced-motion`; do not fight it with `!important`.
4. **Readable in both languages.** Check `en` and `zh-TW`, on a phone width and a desktop width.
5. **Same facts.** A theme changes how the page looks, never what it says.

## Adding a theme, step by step

1. Copy `templates/themes/classic/` to `templates/themes/<name>/`.
2. Change the palette, tokens, section classes and shapes in `theme.css`; move or replace decoration in `sections.html`; update `theme.json`.
3. Preview with fake data: `python3 scripts/wrapped.py demo --theme <name> --config config.example.json` (add `--lang zh-TW` for Chinese), then open `docs/demo/<name>/index.html` (`classic` writes to `docs/demo/` itself). Add `?shot=3` to the URL to see one section without animation.
4. Some text uses `--bg` as a color (catchphrase and topic bubbles), so keep `--bg` a plain color. For a gradient, paint it with `background` on the section class, as `neon` does.
5. List the theme in both READMEs and commit its demo pages.
