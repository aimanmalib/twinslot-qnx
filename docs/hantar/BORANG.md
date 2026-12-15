# Submission form: steps 1 and 2, field by field

This sheet follows the QNX Global Hackathon form on Devpost, steps 1 and 2. Long texts live in
[`HANTAR.md`](HANTAR.md), so each text has one source; this sheet says which file or section goes in which field.
The gallery table is copied from `docs/gallery/devpost/gallery.json`, in the same order.

## Step 1: Project overview

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 1.1 | Project name (required) | 60 characters | `HANTAR.md`, "Project name" |
| 1.2 | Elevator pitch (required) | 200 characters | `HANTAR.md`, "Tagline" |
| 1.3 | Thumbnail | image file | `docs/gallery/devpost/1-qnx-runs.png` |

## Step 2: Project details

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 2.1 | About the project (required) | Markdown | `HANTAR.md`, the text between the two comment markers in "About the project" |
| 2.2 | Built with (required) | 25 tags | `HANTAR.md`, "Built with" |
| 2.3 | "Try it out" links | URLs | `HANTAR.md`, "Links" |
| 2.4 | Image gallery | JPG, PNG or GIF, 5 MB, 3:2, 15 images | The 8 PNG files in `docs/gallery/devpost/` (1500 x 1000), in the order below, captions below |

Gallery captions. Upload the images in this order and paste each caption as it is. Captions over 119 characters do
not fit on the form. The images and captions come from `docs/gallery/devpost/gallery.json` (`scripts/gallery.py`);
each image shows lines from the committed results in `results/` or a committed picture in `docs/media/`.

| Image | Caption |
|---|---|
| 1-qnx-runs.png | 10 of 10 runs on QNX 8.0 match their scenario: attacks rejected, the good update committed, bad versions rolled back. |
| 2-architecture.png | Download, a chain of signed metadata checks, then install into the inactive slot and boot it on trial. |
| 3-attacks.png | Six attacks, refused for six different reasons, and the good update accepted: 7/7 verdicts as expected. |
| 4-kill-9.png | Kill -9 at crash point 4 on QNX: the restart finishes the install and commits version 2. 44/44 cuts recover. |
| 5-rollback.png | A faulty version 2, killed at each of 21 crash points on QNX: every time the car comes back on version 1. |
| 6-attacker.png | 150 broken packages replayed on QNX through ts-verify: 150 rejected, 0 accepted, and 151/151 verdicts match the host. |
| 7-cpu-load.png | The good update played 30 times on QNX while 4 busy loops share its priority: 30 of 30 commit, every loop survives. |
| 8-dashboard.png | The replay dashboard from the host runs: pick any of the 21 crash points, see both slots before the kill and after. |
