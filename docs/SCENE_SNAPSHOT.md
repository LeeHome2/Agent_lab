# Core scene snapshot v1

The left gallery and the right 3D scene use the same read-only snapshot at
`GET /scene/snapshot`. Docker Compose serves both builds on the same loopback
origin as the API. A client restarts or reconnects from a full snapshot.
While connected, it can use an event cursor to check for subsequent changes.

## Run locally

1. Start the project with `docker compose up -d --build` and create an approved
   project through the existing console or `POST /projects`.
2. Add an entry to `SCENE_PROJECTS` in the Compose `.env` file. Replace the
   example UUID with the registered project ID.

   ```dotenv
   SCENE_PROJECTS='[{"project_id":"00000000-0000-0000-0000-000000000000","label":"Display name","room_id":"workspace","gallery_id":"iso"}]'
   ```

3. Run `docker compose up -d api` to apply the configuration. Open
   `http://127.0.0.1:8000/wallpaper/gallery/?status=live` and
   `http://127.0.0.1:8000/wallpaper/live/?status=live`.
4. Enqueue a Mock task for the mapped project to see a real Core status
   transition in each view. The visual slot shows activity for the project.
   The existing worker still executes the Mock task.

The default allowlist is empty. Up to 12 distinct projects can have curated
display labels, with room IDs `control`, `workspace`, `server` and `lounge`.
The optional `gallery_id` matches the manifest lab ID and lets more than one
project contribute to a gallery lab. A project without a configured gallery ID
only appears in the 3D scene unless the gallery manifest explicitly maps its
project ID. Missing projects are omitted. Leave off `?status=live` to use the
packaged gallery art and right-side mock. The gallery also accepts
`?status=mock` for its fixture overlay.

## Contract and reconnect

A successful response has `schemaVersion: 1`, `source: "live"`,
`connection: "connected"`, `observedAt`, `cursor` and an `agents` array. Each slot has
`id` (the project UUID prefixed with `project:`), `projectId`, `label`,
`roomId`, `status`, and `updatedAt`. Configured or available values add
`galleryId`, `taskId` and `runId`. The endpoint limits output to approved slot
metadata and opaque IDs. The Compose host port is published only on
127.0.0.1, and the route accepts loopback HTTP hostnames. Serve both views
from that origin. The endpoint returns `Cache-Control: no-store` on success
and does not grant cross-origin browser access.

Each project uses one activity slot until a durable worker registry exists.
The SQL statement prefers running tasks, then queued tasks, then the most
recent terminal task. It breaks ties by updated time and task ID. A slot
without tasks is idle. An existing run is included for running and terminal
tasks. A queued retry hides the prior run. `observedAt` is the PostgreSQL
statement timestamp for the full read. The same read captures an opaque
cursor at the most recent visible event. [Replay](EVENT_CONTRACT.md) uses
that cursor and supports paginated history.

Each visible, active renderer polls independently every three seconds after
a successful response. Requests time out after five seconds, and failures
back off up to one minute. On failure, a previously accepted scene remains
visible and is labeled stale, then disconnected once 15 seconds have passed
since its last accepted snapshot. A fresh snapshot restores connected state.
Pausing or hiding stops timers and aborts the active request. Resuming fetches
immediately. Malformed and older responses do not replace accepted state.
While connected, the renderer checks the replay endpoint and only fetches a
full snapshot when activity or scope changes, or at least every 30 seconds.
Renderers can skip intermediate transitions. History consumers can retrieve
those transitions through replay.

## Wallpaper Engine live mode

Keep the imported art and Mock packages for local offline use. For an
opt-in live wallpaper, put a small launcher HTML in its own directory and
import it as a separate Wallpaper Engine web project. Choose the matching
path for the screen:

```html
<!doctype html>
<meta charset="utf-8">
<meta http-equiv="refresh"
      content="0; url=http://127.0.0.1:8000/wallpaper/gallery/?status=live">
```

Use `/wallpaper/live/?status=live` in the right-side launcher. The initial
navigation requires the Compose API to be running. Once the view loads, it
holds the last scene if the API goes offline and reconnects in the same page.
The launcher keeps the page, assets and data on one loopback HTTP origin
inside the host. See the [web project import guide](https://docs.wallpaperengine.io/en/web/first/gettingstarted.html)
and [pop-out controls](https://help.wallpaperengine.io/en/functionality/cli.html)
for importing and testing a separate project.
