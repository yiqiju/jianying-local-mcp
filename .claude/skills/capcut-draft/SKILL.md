---
name: capcut-draft
description: Build or revise an editable CapCut (or Jianying) video draft from local photos and videos with this repo's jianying MCP server. Covers reviewing the footage, planning shots, smooth dissolves that don't go black in CapCut, 60 fps for high-frame-rate sources, original generated music, then building and publishing the draft into CapCut. Use this whenever the user wants to make, extend, re-cut or republish a CapCut/Jianying edit, turn trip, ski, family or GoPro footage into a video, add new clips or people to an existing edit, fix transitions, or change length, frame rate or music, even if they don't say "draft".
---

# CapCut draft

Turn a folder of photos and clips into a CapCut draft the user can open, tweak and export.
The jianying MCP server (`mcp__jianying__*`) writes the draft. This skill covers the
editing judgment around it and the CapCut quirks that are easy to get wrong.

The bundled scripts live in `.claude/skills/capcut-draft/scripts/`:

| Script | Run with | Does |
| --- | --- | --- |
| `contact_sheet.sh` | bash | Tiled frame grids plus fps/duration/colour range for each video |
| `build_draft.py` | `python3` (needs numpy only for generated music) | Spec → `plan.json` plus pre-rendered dissolve clips and music |
| `make_music.py` | `python3` + numpy | Original synthesized lo-fi track of any length |
| `create_project.py` | repo `.venv/bin/python` | `plan.json` → managed project (dry run unless `--write`) |

## 1. Check the setup

- Run `mcp__jianying__check_environment` once. Load the MCP tools with ToolSearch if they're
  deferred. If the server isn't connected, say so: the user needs it registered (see
  `docs/quickstart.md`).
- Find the draft root. For CapCut international on a Mac it's
  `~/Movies/CapCut/User Data/Projects/com.lveditor.draft`. For Jianying, use `check_environment`'s answer.
- Keep working files (prepared media, spec, scripts) in one folder outside the repo, for example
  `~/Movies/<trip>-edit/`. Managed projects go to `<repo>/projects/` (gitignored).

## 2. Review the footage before planning

Look at the footage itself. File names say nothing about content, and the user will ask
for things like "make sure both kids are in it".

```bash
.claude/skills/capcut-draft/scripts/contact_sheet.sh <scratch>/sheets 2 -- <folder>/*.mp4
```

Read each sheet image. Tile k is at about k × interval seconds, counting left to right and
top to bottom. Then zoom in on promising stretches with 1-second tiles
(`contact_sheet.sh <out> 1 <start> <length> -- clip.mp4`), or grab single frames with
`ffmpeg -ss T -i clip -frames:v 1 -vf scale=640:-1 out.png`.

Write down what matters:
- **People:** tell them apart by clothing, size and helmet, and note where each one appears.
  If the user names people ("my sister", "the kids") and you can't tell who's who, say how
  you're telling them apart so the user can correct you.
- **Light and day:** overcast versus sunrise, and which clips are from the same day. Grouping by
  day keeps the look consistent and makes dissolves blend.
- **Usable stretches:** subject close and in frame, steady camera. Skip poles or gloves in
  frame, falls (unless wanted), long empty snow and dark frames, especially at cut points.
- **Frame rate:** GoPro footage is often 120 fps, phones 30 or 60. See step 3.

## 3. Choose the frame rate and slow motion

- If any source is 50 fps or more, use a **60 fps** timeline. A 30 fps timeline throws away
  half the frames of 60/120 fps footage, and slow motion looks choppier.
- 120 fps sources slow down cleanly to 0.5× (every frame used at 60 fps). 0.4–0.75× works
  well for action. Keep 30 fps phone clips at 1×.
- CapCut sets export frame rate separately from the project frame rate. Remind the user to
  pick 60 fps when exporting.

## 4. Plan the shots

Shape: an opener (photo or scenic shot, with a title), sections grouped by day or place, the best
action in the middle, and a calm shot to close on with an end caption.

- **Lengths:** stills 6–8 s with a slow push-in (`zoom`). Video shots 6–12 s on screen.
  If the user says "double it", double every shot, don't just add more shots.
- **Handles:** every video shot except the last needs `(dissolve + 0.1) × speed` seconds of
  footage after its out-point for its dissolve clip. `build_draft.py` stops and tells you
  if one doesn't.
- **Small subjects:** a far-away subject can get a static `scale` of 1.2–1.3. Check they stay
  inside the middle ~80% of the frame for the whole shot.
- **Captions:** a few short lines (title + date, one per section, end line). Overlapping
  captions need different `track` names.
- **Music:** `{"generate": true}` makes an original track at exactly the right length. It's
  synthesized from scratch, with no samples, so there are no rights issues. Or point at the
  user's own file.

Write the spec as JSON. The format is in the docstring of `build_draft.py`. A complete
example is in `references/example-spec.json`.

## 5. Build, check, create

```bash
python3 .claude/skills/capcut-draft/scripts/build_draft.py <work>/spec.json --verify
.venv/bin/python .claude/skills/capcut-draft/scripts/create_project.py <work>/v1/plan.json           # dry run
.venv/bin/python .claude/skills/capcut-draft/scripts/create_project.py <work>/v1/plan.json --write
```

`--verify` compares each dissolve clip's first frame with the source at the cut. Around
50 dB means it continues seamlessly. Anything flagged under 40 dB needs a look. Rendered
files are cached in `work_dir`, so after changing a shot's in/out/speed, delete its
`<id>_tail.mp4` (or use a fresh `work_dir`) before rebuilding.

For small changes to an existing managed project (trim, retime, swap text), the MCP edit
tools (`batch_edit`, `edit_draft`, `set_clip_features`) are fine. They always save under a
new name. They can't change frame rate, and they don't know about the dissolve layout, so
for structural changes edit the spec and rebuild under a new name.

## 6. Publish into CapCut

1. **CapCut must be fully quit.** Check with `pgrep -x CapCut` (Jianying: `pgrep -x VideoFusion-macOS`).
   If it's running, ask the user to save and quit with ⌘Q. Don't kill it yourself, because they may
   have unsaved edits in another draft.
2. `mcp__jianying__publish_draft` with `dry_run: true`, then `dry_run: false`. Each version is
   a new draft next to the old ones. Nothing gets overwritten, and the draft list is backed up first.
3. Tell the user what to check when they open it: transitions, the people they asked
   for, captions, music, and the export frame rate. Edits made inside CapCut don't sync back to
   the managed project.

Name versions `<project>-v1`, `-v2`, … and bump the number for every rebuild.

## Why the dissolves are built this way

The obvious crossfade is two alternating tracks, with the upper clip faded in and out by opacity
keyframes. In CapCut that came out as long black gaps between shots. The likely cause is that
CapCut anchors keyframe times to the source file, not the clip. An upper clip trimmed to start
at, say, 18 s of its file, or played at a changed speed, never reaches its fade-in, so it stays
invisible, and the gap underneath it on the lower track shows black.

`build_draft.py` sidesteps this whatever CapCut's rule turns out to be:
- Opacity keyframes only go on clips that start at 0 of their own file at 1× speed. Those are
  the pre-rendered dissolve clips, the pre-rendered last shot, stills and captions.
- The main track has no gaps, so the worst possible failure is a hard cut.
- Static `scale` and the photo push-ins are unaffected.

If you hand-build plans, follow the same rule. Don't put opacity keyframes on trimmed or
speed-changed clips, and don't leave gaps on the main track under overlays. CapCut's own
transition effects usually aren't in the local effect cache, so `apply_native_resource`
transitions generally aren't an option.

## Other CapCut notes

- **Known issue: music can block export in CapCut International.** The draft writer
  (`jianying_local_mcp/native.py`) tags every audio file as `extract_music`, the type CapCut uses
  for audio pulled out of a video. CapCut International counts that as the Pro "Extract audio"
  feature and refuses to export without Pro. The type CapCut writes for an imported audio file
  hasn't been confirmed yet. Warn the user before they export. Until the writer is fixed, the
  workaround is to delete the music track in CapCut and import the audio file again there.
  Check that the old track is gone, not just muted.

- If CapCut says a draft is "from an unusual path", the version markers are stale.
  `publish_draft` copies them from the newest app-made draft in the store
  (`version_markers_from` in its result). Make sure the user has created at least one draft
  in CapCut itself.
- Large source files get copied twice (managed project, then CapCut draft). Mention disk use
  when it reaches several GB.
