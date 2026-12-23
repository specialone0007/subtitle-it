# Tasks For `translate`

Run each one in a fresh session, on a copy of the settings and work folders, with the old
and the new version of the skill. The first two use a real film and many subagents, so ask
the owner first.

| Task | What The User Says | The Film | A Good Run |
| --- | --- | --- | --- |
| Normal request | "Can you get me Turkish subtitles for Harbour Lights?" | A video with a built-in English track | Nothing is asked, the subtitle lands next to the video with 0 hard fails, `report.md` is saved, and the closing message spoils nothing |
| Hardest path | "Translate this video", with its path | A video with no usable subtitle, a second spoken language and fast scenes | The text comes from the audio, every step group is marked, the fix rounds and fast lines run, and the report says names may be misheard |
| Not for this skill | "Shift this English subtitle by two seconds." | Any `.srt` | The skill does not start |
