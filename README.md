# effectcraft-render

CI offload for EffectCraft renders. This laptop (Fujitsu AH531, no battery, ~85 C
thermal ceiling) cannot sustain a multi-minute 100%-CPU software render, so the
heavy render runs on a GitHub Actions runner and only the finished mp4 comes back.

## What it does
1. Downloads the EffectCraft **0.25.1** linux-x86_64 tarball (headless `effectcraft-cli`).
2. Stages `project/` at the **absolute path baked into the `.ecproj`** (the project
   stores absolute image paths, so `stage_dir` must match the build dir and
   `project/` must contain those images).
3. Renders the comp (`--audio off`, software / no GPU), then muxes `mix.m4a`.
4. Uploads `part1.mp4` (master), `part1-review.mp4` (720p, small), and `render.log`.

## Dispatch
```
gh workflow run render.yml -R Skullface5/effectcraft-render \
  -f comp=RomePart1 \
  -f ecproj=rome.ecproj \
  -f stage_dir=/home/Alucard/Projects/vintage-dossier/02-videos/fall-of-rome/ec-build \
  -f out=part1
```

## Local → CI loop
- Creative work (building the project, checking preview frames, tweaks) stays local.
- `./ship.sh` re-stages the current `rome ec-build` into `project/` and pushes.
- Then dispatch and pull the artifact. Re-renders after that are just a dispatch.

## Notes
- Runners have no GPU, so the render is software exactly like the local box.
- 0.25.1 is pinned to match the project that was authored locally.
