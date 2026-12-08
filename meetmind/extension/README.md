# MeetMind Capture (Chrome extension)

Records the audio of a Google Meet tab plus your microphone and sends it to your local MeetMind backend. Speaker names come from hints read off Meet's live captions; the transcript text itself comes from local Whisper, so it does not depend on Meet's page markup.

## Install (developer mode)

1. Start the backend (`uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`, see `meetmind/README.md`). FFmpeg must be on PATH.
2. Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select this `extension` folder.
3. Sign in to MeetMind as an **organizer**, open **Account → Capture tokens** and create a token. It is shown once.
4. Join a Google Meet in a tab. **Use headphones**: speaker output re-enters your microphone and gets transcribed twice.
5. Click the MeetMind Capture toolbar icon and paste the token. The popup shows which account it belongs to. The first time, a tab asks for microphone access; grant it and press Start again.
6. Check the title and enter your name to replace Meet's "You" label. Press **Start recording**. A red banner appears on the Meet page and the badge shows REC. The extension tries to turn on live captions. If they stay off, click **CC** in Meet and leave captions on for the recording.
7. When the meeting ends, press **Stop and transcribe**. Progress is shown in the popup; the meeting then appears in the token owner's MeetMind workspace, with them as its organizer.

After updating MeetMind, open `chrome://extensions` and click **Reload** for MeetMind Capture, then refresh the Meet tab. Version 0.1.2 shows a speaker count in the popup while recording.

Version 0.1.3 requests English transcription for extension recordings so it can be tested with an English-only Whisper model.

The token can only upload Meet captures and poll their transcription; it cannot read meetings or approve anything. Revoke it from **Account** if the browser profile is lost.

## How it works

- `offscreen.js` mixes tab audio (everyone else) with the mic, records WebM/Opus in 10 s chunks and uploads them in order with retries. Tab audio is played back so you still hear the call.
- `content.js` reads the speaker name and caption fields within each Meet caption row and tracks when the text changes. It sends only `{t, speaker, active}` events. Whisper still produces the transcript from the recording.
- The backend aligns Whisper segments with those speaker intervals (`app/connectors/alignment.py`). Segments with no clear speaker stay "Unknown speaker" instead of guessing.
- If the backend has the optional `diarization` extra and a Hugging Face token (see `meetmind/README.md`), pyannote is used as a fallback when the caption hints are missing or leave too many segments unattributed (it separates the voices and the hints name them). Otherwise the hints label segments directly.

## Limits

- Chrome only; one capture at a time; the Meet tab must stay open.
- Transcription runs after you stop (local Whisper on CPU, up to 2 hours per meeting).
- Speaker labels are best effort. Overlapping speech and caption lag cause mislabels or unknown speakers; tune `MEETMIND_MEET_LAG_MS`.
- If Google changes Meet's markup, speaker hints may stop working (the transcript still works, with unknown speakers). Fix `selectors.js` (and `hints_core.js` if the caption block layout changes); check the selectors on a live meeting with DevTools.
- Changing the backend URL asks Chrome for permission to reach it. Only use a backend you trust.

## Tests

`powershell -File test/run.ps1` runs the speaker-tracking tests in headless Chrome (open `test/hints.test.html` in Chrome to see failures). Backend: `uv run pytest` from `meetmind/backend`.

For a live check, take turns speaking with another participant and pause briefly between turns. Confirm that Meet displays both names in its captions and that the popup reports **2 speakers detected**. Stop the extension recording, then open the new transcript in MeetMind. Check for each name next to what that person said.
