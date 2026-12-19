## CMAT 1.3.3.dev4 for 64-bit Windows

Download **CMAT-v1.3.3.dev4-windows.zip** below. Extract the entire ZIP into a new writable folder and open **CMAT/CMAT.exe**. Keep the _internal folder and config.json beside the executable. Back up existing coding sheets before switching versions. The source archives do not contain the Windows app.

### Hand coding

- Mark the start and end of fades and dissolves. CMAT calculates the midpoint and duration. Hard cuts use a single frame.
- Double-click a transition or choose **Edit time** to correct its timing, then choose **Save Sheet**. Older single-time marks retain their original values until edited.
- **Open Episode** opens the file picker even when a video is loaded.
- Seeking back after the video ends restores playback. The frame and second buttons combine rapid clicks and use the decoded frame timestamp. Wait for **Loading frame** to clear before marking.
- Library scans now pick up files added or renamed in quick succession.

### Verification and limits

The isolated CMAT suite passed 796 tests. Another 13 required unavailable sample media and were skipped. The separate Study Runner and schedule tests were outside the scope of this build.

A fresh Windows extraction passed the packaged checks, including synthetic analysis, bundled VLC decoding, saved coding sheet readback and rapid stepping. Startup and both hand-coding views were checked on the build computer. Independent clean-PC and audible playback tests remain outstanding.

This is a development build. Frame steps use the nominal frame rate. Variable-frame-rate videos may skip or repeat frames. Verify critical timing boundaries.

SHA-256 for the Windows ZIP

`5b98a548294fe0cbe1ff05099ffccc973c73836b3198e2e80b4b5f2e9e956188`
