# Tekken 8 replay Worker

## Development handoff

The development assignment was to implement the OBS and YouTube adapters,
then prove cancellation and retry behavior with test doubles. The integration
work adds a project-scoped Windows Worker, a console task and links to successful
uploads. Review and deployment follow the code handoff. The recording Worker
runs this reviewed code and accepts recording jobs. Arbitrary development plans
are outside its task contract.

## One replay

1. Configure OBS on the interactive Windows account. Use one program scene named
   `Tekken 8 Replay` with a Game Capture source bound to the specific Tekken 8
   window. For game audio, use the Game Capture source's audio option if it is
   available. Disable or mute global desktop and microphone inputs. Enable the OBS
   WebSocket server with authentication on port 4455. Set OBS to record directly
   to the Worker folder in Hybrid MP4 format.
2. Create a Lab project for Tekken and set `TEKKEN_WORKER_PROJECT` to its UUID
   and `TEKKEN_WORKER_TOKEN` to a dedicated random value in the Compose
   environment. Recreate the API and run the normal Alembic migration. The
   Worker uses the loopback API. PostgreSQL remains on the Docker network.
3. In a Windows virtual environment install `requirements-tekken.txt`. In a
   local PowerShell process set `TEKKEN_WORKER_TOKEN` to the same value and
   `TEKKEN_OBS_PASSWORD` to the password set in OBS.

```powershell
python -m app.tekken_worker run --recordings 'C:\path\to\recordings' --check
python -m app.tekken_worker run --recordings 'C:\path\to\recordings' --watch
```

4. In the Lab console, open the configured project and add a **Tekken 8 replay**
   task. Choose a saved replay in the game's **My Replays & Tips** menu. With
   Tekken in the foreground, press F8 to arm recording. After the Worker
   confirms OBS started recording, start the selected replay in the game.
   Press F9 to finish early, or let the chosen duration stop recording.

The first version leaves replay selection and playback start with the operator.
The Worker verifies the foreground game and automates capture, local persistence
and optional upload. It does not read game memory or replay save files.

## Private uploads

Enable YouTube Data API v3 in the Google project and download a Desktop OAuth
client. Authorize the intended YouTube channel from the Windows session and keep
both JSON files outside version control.

```powershell
python -m app.tekken_worker authorize --client '<desktop-client.json>' --token-file '<local-youtube-token.json>'
python -m app.tekken_worker run --recordings 'C:\path\to\recordings' --watch --youtube-token-file '<local-youtube-token.json>'
```

Select the private-upload option on the Lab task. The result records the MP4
filename and YouTube video ID. OAuth requests the upload scope. A private
upload uses a resumable request and stays private. If the upload outcome is
unclear, the local receipt prevents an automatic duplicate. Check YouTube Studio
before resolving that receipt. Retrying a finished capture reuses the MP4.

- [Bandai Namco replay mode](https://tk8.tekken-official.jp/en/mode/replay.php)
- [OBS Game Capture setup](https://obsproject.com/kb/game-capture-setup-guide)
- [OBS WebSocket protocol](https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md)
- [YouTube upload API](https://developers.google.com/youtube/v3/docs/videos/insert)
- [Google desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app)
