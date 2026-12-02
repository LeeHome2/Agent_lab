# ADR 001 — Wallpaper-first sequence

Date: 2026-12-02
Status: Accepted

## Context
The core already has enough mock task and run data to support early visualization. The user's primary goal is an ambient architectural 3D office across PCs. Earlier roadmap put Data Science Lab before visualization.

## Decision
Build a standalone mock-driven Wallpaper Foundation next, then animation and Wallpaper Engine compatibility. Keep /console/ as the control surface and existing backend unchanged. Use Vite + React + TypeScript + R3F, primitive geometry and adapter boundary; original Blender assets later. Connect real backend only after visual base; harden streaming, lease and verification before actual long-running agents. GCP and additional hardware are deferred.

## Consequences
Earlier visible feedback and a testable presentation contract; possible later adapter revisions. Mock is explicitly labeled and never presented as live. Existing execution correctness takes priority over animation. Static frontend avoids backend dependency but host compatibility needs actual Windows tests. No rewrite of Agent Core.
