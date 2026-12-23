# Dolby Vision and HDR10+ (keeping the extra layer)

Some HDR videos carry, beside their picture, metadata for every frame that tells a TV how to show
each scene: Dolby Vision's (an RPU, a unit of its own in each frame) and HDR10+'s (an SEI message
in each frame). A re-encode drops both: none of the encoders Tatami drives writes them
(`hevc_nvenc` has no Dolby Vision option, `libsvtav1`'s is for AV1 only, and none passes HDR10+
on). So Tatami carries the layer over itself, with two small tools by quietvoid, both MIT:

| Tool | Version | What Tatami asks of it |
| --- | --- | --- |
| [dovi_tool](https://github.com/quietvoid/dovi_tool) | 2.3.4 | Each frame's RPU out of the original (`extract-rpu`; `-m 2` makes profile 7's profile 8.1's) and into the new picture (`inject-rpu`); a file's frames, profile and kind (`info --summary`) |
| [hdr10plus_tool](https://github.com/quietvoid/hdr10plus_tool) | 1.7.2 | HDR10+'s metadata out (`extract`) and in (`inject`) |

The tools come as ffmpeg does ([ffmpeg.md](ffmpeg.md)): pinned in
[downloads.json](../../engine/src/tatami/downloads.json) with their size and SHA-256, listed on the
installer's first page and in the third-party notices as downloaded, never shipped. Setup fetches
them with ffmpeg, in one click; a PC set up before they were on the list gets them as the engine
starts (`Tools.start_missing` fetches whatever Setup would that isn't there). Their archives hold
the program alone, so each one's licence is fetched beside it from its source at the same version
(the list's `notice`), checked the same way. They live in `%LOCALAPPDATA%\Tatami\tools\dovi-tool`
and `hdr10plus-tool`. In development, `TATAMI_DOVI_TOOL_DIR` and `TATAMI_HDR10PLUS_TOOL_DIR` point
at copies already on the PC, as `TATAMI_FFMPEG_DIR` does.

## The route

`tatami/core/layers.py` says what a video's layers are and builds the tools' commands;
`tatami/layers.py` runs them; `tatami/core/matroska.py` writes the picture with its times.

1. **Read.** The container's Dolby Vision record (ffprobe's "DOVI configuration record": the
   profile, level, compatibility and what the stream holds) and HDR10+ on the picture's first
   frames, as every video is read (`tatami/core/media.py`).
2. **Left alone, with why** (`tatami/core/decide.py`), when a copy couldn't carry the layer: AV1
   chosen (the tools work on HEVC; "choose HEVC for it"), a picture that isn't HEVC, Dolby Vision
   in a `.mov` (ffmpeg writes its record only in the MP4 family's own files) or a `.ts`, `.m2ts` or
   `.mts` (none in a transport stream), a profile other than 5, 7 or 8, a record without an RPU or
   a base layer, or an enhancement layer outside profile 7. Profile 7's kind is dovi_tool's to tell, from the first frame's RPU, as the shrink
   starts: a full enhancement layer (FEL) stays, as a copy would lose it; a minimal one (MEL) is
   dropped, its RPU made profile 8.1's, as the base layer is the whole picture. A PQ picture (8.1,
   HDR10+) needs an encoder that keeps HDR10's details, as plain HDR10 does. Tools not here yet:
   the job waits and fetches them, and tries again in 30 seconds.
3. **Taken out, once.** One reading of the original (ffmpeg `-c:v copy -bsf:v hevc_mp4toannexb -f
   hevc -`) goes to both tools at once, into the work folder (`rpu.bin`, `hdr10plus.json`), where
   it stays till the copy is in place: a stop, the night's end or a crash carries on without
   reading it again. It must hold metadata for each of the picture's frames, or the video stays.
4. **The picture** is made in pieces as any other's, B-frames and all ([shrinking.md](shrinking.md)).
5. **The layer put in.** ffmpeg joins the pieces as one raw HEVC picture with its parameter sets
   before each keyframe (`dump_extra`: an encoder keeps them in a piece's codec data, and the tools
   need them in the picture); `inject-rpu`, then `inject`, put the layer in; ffprobe lists the
   result's frames (each one's place and size), which must be the picture's.
6. **Timed again.** A raw picture has no times, and ffmpeg can't time one whose frames are stored
   out of order: with B-frames it can't write a packet "with unknown timestamp", and `-fflags
   +genpts` doesn't help. So Tatami writes the picture as a Matroska file itself, each frame at the
   time it had in the pieces (ffprobe of the concat list, in the stored order):
   - its clock counts nanoseconds (`TimestampScale` 1), so every time comes back exact in the copy
     whatever the original's time base (1/1000, 1/24000, 1/600, 1/90000), a frame rate that varies
     too;
   - a cluster for each frame (a block's own time is only 16 bits);
   - the parameter sets as its codec data, so ffmpeg knows at once how far frames are reordered and
     works out their decode times right (without them, the first frames' came out wrong);
   - the Dolby Vision record as a block addition mapping (`dvcC` for profiles to 7, `dvvC` from 8):
     the original's, or profile 8.1's for a profile 7 one.
7. **The copy** is put together from that file as from the pieces. An MP4's record needs `-strict
   unofficial` (ffmpeg writes `dvcC` and `dvvC` boxes only so); profile 5's picture is `dvh1` in the
   MP4 family, as it plays only as Dolby Vision, and every other HEVC `hvc1`.
8. **Checked**, as every copy is, and besides: the copy holds the record it was given
   (`tatami/core/checks.py`) and shows HDR10+ on its first frames, and the tools read the copy back:
   its RPUs byte for byte as they went in, its HDR10+ frame by frame as the original's (the scenes
   are worked out again whenever it's read, so they aren't compared).

The steps besides the pieces count in the video's shrinking time, as the join does, so the job's
time left and the nights' timeline stay true.

## Room

While the layer goes in, the raw joined picture and the one with the layer in sit beside the
pieces (each let go as the next is made), and the timed picture beside the copy: a Dolby Vision or
HDR10+ video's work wants 3.1 times its copy's size free, where another's wants 2.1, and 200 MB
more (`LAYERED_SHARE` in `tatami/core/plan.py`). Shrink's room bars count it the same way.

## Why not something else

- **ffmpeg's `dovi_rpu` bitstream filter** makes a record when one's missing ("results may be
  invalid": the profile guessed from the codec, metadata compression "limited" unless told
  otherwise), and writes every RPU anew, in its own order of extension blocks: the copy wouldn't
  hold the original's metadata byte for byte. Tatami writes the record from the original's.
- **IVF** carries a time for each frame but no record, and ffmpeg guessed the first frames'
  decode times wrongly from it. **NUT** keeps times exactly (the pieces are NUT) but has no place
  for the record.
- **No B-frames** in such a copy would let the raw picture be timed by its frame rate, but makes
  copies bigger and can't keep a frame rate that varies (a phone's).
- **mkvmerge and MP4Box** time a raw picture and write the record, but they're GPL or large, and
  Matroska or MP4 only.

## Proven on the owner's PC

On 2026-12-23, GTX 1660 Super, `hevc_nvenc` with B-frames: `tests/media/test_layers.py` shrinks
made-up videos (`tests/media/layered.py`: lavfi's test picture made on the card, RPUs from
dovi_tool's generator, HDR10+ metadata made up) in pieces of a second: profile 8.1 in an MKV,
both layers in an MP4, profile 5 in an MP4 (`dvh1`), HDR10+ alone, a frame rate that varies (every
fifth frame missing), a stop part way that carries on, and the tools not there yet. In each, every
frame kept its time to the millisecond, the copy's RPUs were the original's byte for byte, its
HDR10+ the original's frame by frame, and its record the original's.

Not proven here: a real profile 7 film, as no test material for it can be made by code (dovi_tool's
generator makes profiles 5, 8.1 and 8.4); its kind is read from dovi_tool's summary
("Profile: 7 (FEL)").

Not done yet: Dolby Vision in a `.mov`, as a phone films it. ffmpeg's MOV muxer writes no record
(tried with `-strict unofficial`), so such a video stays as it is; its HDR10+ alone would be kept.
Its copy could be written by the MP4 muxer under the same name, but a phone's MOV carries
QuickTime's own metadata and data tracks that would need checking first.
