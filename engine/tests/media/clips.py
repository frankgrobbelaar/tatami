"""Made-up videos for the tests that run ffmpeg: lavfi's test pictures and tones, small and short,
with every kind of track Tatami must keep. Their sources are MPEG-4 Part 2 at a high bit rate (an
encoder every ffmpeg build has), so a copy always comes out smaller."""

import subprocess
from pathlib import Path

from tatami.ffmpeg import Programs
from tatami.pc_check import HDR10_FRAMES

SECONDS = 6
SRT = """1
00:00:01,000 --> 00:00:03,000
Hello there.

2
00:00:04,000 --> 00:00:05,500
A made-up line.
"""
ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 320
PlayResY: 180

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, \
Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, \
Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Made Up Sans,16,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,\
1,2,0,2,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:02.00,0:00:04.00,Default,,0,0,0,,Konnichiwa.
"""
METADATA = """;FFMETADATA1
title=Concert 2018
comment=A made-up concert

[CHAPTER]
TIMEBASE=1/1000
START=0
END=2500
title=Opening

[CHAPTER]
TIMEBASE=1/1000
START=2500
END=6000
title=Encore
"""
THREE_CHAPTERS = """;FFMETADATA1

[CHAPTER]
TIMEBASE=1/1000
START=0
END=2000
title=One

[CHAPTER]
TIMEBASE=1/1000
START=2000
END=4000
title=Two

[CHAPTER]
TIMEBASE=1/1000
START=4000
END=6000
title=Three
"""
_CHAPTER_ID = bytes.fromhex("73c481")  # Matroska's ChapterUID, one byte long: its value follows
# HDR10's details as a mastering display and content light level (SVT-AV1's words).
HDR10 = (
    "mastering-display=G(0.265,0.69)B(0.15,0.06)R(0.68,0.32)WP(0.3127,0.329)L(1000,0.0001):"
    "content-light=1000,400"
)


class Clips:
    """Makes each made-up video the first time it's asked for, in `folder`."""

    def __init__(self, programs: Programs, folder: Path) -> None:
        self._programs = programs
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def holiday(self) -> Path:
        """An MP4 at 29.97 frames a second with B-frames, and AAC sound."""
        return self._make(
            "Holiday 2019.mp4",
            *_picture("30000/1001"),
            *_tone(440),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "15", "-bf", "2", "-c:a", "aac"),
        )

    def phone(self) -> Path:
        """An MKV whose frame rate varies (frames dropped in a pattern), with FLAC sound."""
        return self._make(
            "Phone 2021.mkv",
            *_picture("30"),
            *_tone(440),
            *("-vf", "select='not(mod(n\\,3))+not(mod(n\\,7))'", "-fps_mode", "vfr"),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "10", "-c:a", "flac"),
        )

    def by_the_millisecond(self) -> Path:
        """An MKV whose frames come a shade over 30 a second, timed to the millisecond (33 and
        34 ms apart), with B-frames, as the owner's 480p episodes were (theirs 30.02 a second,
        this 30.2 so it shows within seconds). Its rate rounds to 30, and read at 30 a second,
        two of its frames fall on one tick now and then."""
        return self._make(
            "Cartoon 1998.mkv",
            *_picture("30"),
            *_tone(440),
            *("-vf", "settb=1/1000,setpts=round(N*1000/30.2)", "-fps_mode", "passthrough"),
            *("-enc_time_base:v", "1/1000"),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "15", "-bf", "2", "-c:a", "aac"),
        )

    def concert(self) -> Path:
        """An MKV with everything: two sounds (one 24-bit PCM), SRT and ASS subtitles, a font,
        chapters, languages, titles, default and forced tracks, and the file's own tags."""
        srt, ass, meta, font = self._sidecars()
        return self._make(
            "Concert 2018.mkv",
            *_picture("24000/1001"),
            *_tone(440),
            *_tone(660),
            *("-i", str(srt), "-i", str(ass), "-i", str(meta)),
            *("-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s", "-map", "4:s"),
            *("-map_metadata", "5", "-map_chapters", "5"),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-bf", "2"),
            *("-c:a:0", "aac", "-c:a:1", "pcm_s24le", "-c:s:0", "srt", "-c:s:1", "ass"),
            *("-attach", str(font), "-metadata:s:t:0", "mimetype=application/x-truetype-font"),
            *("-metadata:s:t:0", "filename=Made Up Sans.ttf"),
            *("-metadata:s:v:0", "title=Main picture", "-metadata:s:v:0", "language=eng"),
            *("-metadata:s:a:0", "language=eng", "-metadata:s:a:0", "title=Stereo"),
            *("-metadata:s:a:1", "language=jpn", "-metadata:s:a:1", "title=Commentary"),
            *("-metadata:s:s:0", "language=eng", "-metadata:s:s:1", "language=jpn"),
            *("-metadata:s:s:1", "title=Signs"),
            *("-disposition:a:0", "default", "-disposition:a:1", "0"),
            *("-disposition:s:0", "forced", "-disposition:s:1", "0"),
        )

    def talking(self, container: str = "mkv") -> Path:
        """A film in three languages: English and Spanish sound (Spanish the default) and sound
        that doesn't say its language, with English, Spanish (the default) and French
        subtitles."""
        srt, _, _, _ = self._sidecars()
        subtitles = "mov_text" if container == "mp4" else "srt"
        return self._make(
            f"Talking 2017.{container}",
            *_picture("25"),
            *_tone(440),
            *_tone(550),
            *_tone(660),
            *("-i", str(srt), "-i", str(srt), "-i", str(srt)),
            *("-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:a"),
            *("-map", "4:s", "-map", "5:s", "-map", "6:s"),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "aac", "-c:s", subtitles),
            *("-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=spa"),
            *("-metadata:s:a:2", "language=und", "-metadata:s:s:0", "language=eng"),
            *("-metadata:s:s:1", "language=spa", "-metadata:s:s:2", "language=fre"),
            *("-disposition:a:0", "0", "-disposition:a:1", "default", "-disposition:a:2", "0"),
            *("-disposition:s:0", "0", "-disposition:s:1", "default", "-disposition:s:2", "0"),
        )

    def turned(self) -> Path:
        """An MP4 filmed upright: turned 90 degrees, with a cover picture, mov_text subtitles,
        24-bit PCM and chapters."""
        srt, _, meta, _ = self._sidecars()
        cover = self._make("cover.png", *_picture("1"), "-frames:v", "1")
        flat = self._make(
            "flat.mp4",
            *_picture("30000/1001"),
            *_tone(440),
            *_tone(550),
            *("-i", str(srt), "-i", str(cover), "-i", str(meta)),
            *("-map", "0:v", "-map", "1:a", "-map", "2:a", "-map", "3:s", "-map", "4:v"),
            *("-map_metadata", "5", "-map_chapters", "5"),
            *("-c:v:0", "mpeg4", "-q:v", "2", "-g", "15", "-bf", "2"),
            *("-c:v:1", "png", "-disposition:v:1", "attached_pic"),
            *("-c:a:0", "aac", "-c:a:1", "pcm_s24le", "-c:s", "mov_text"),
            *("-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=jpn"),
            *("-metadata:s:s:0", "language=eng"),
        )
        return self._make(
            "Upright 2022.mp4",
            *("-display_rotation:v:0", "90", "-i", str(flat)),
            *("-map", "0", "-c", "copy", "-map_metadata", "0", "-map_chapters", "0"),
        )

    def garden(self) -> Path:
        """A MOV with 24-bit PCM, which a MOV keeps as it is."""
        return self._make(
            "Garden 2020.mov",
            *_picture("25"),
            *_tone(440),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "pcm_s24le"),
        )

    def floating(self) -> Path:
        """An MKV whose sound is 32-bit floating-point PCM, which is copied as it is."""
        return self._make(
            "Studio 2015.mkv",
            *_picture("25"),
            *_tone(440),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "pcm_f32le"),
        )

    def fireworks(self) -> Path:
        """HDR10 AV1: 10-bit BT.2020 PQ with a mastering display and content light level, with
        some grain, so it's not already small (about 3 Mbps)."""
        return self._make(
            "Fireworks 2016.mkv",
            *_picture("24", seconds=2),
            *("-vf", f"noise=alls=10:allf=t,{HDR10_FRAMES}"),
            *("-c:v", "libsvtav1", "-preset", "10", "-crf", "20", "-svtav1-params", HDR10),
        )

    def woven(self) -> Path:
        """Interlaced MPEG-2 in an MKV, which says so: two fields woven into each frame."""
        return self._make(
            "Broadcast 1999.mkv",
            *_picture("50", size="320x120"),
            *("-vf", "weave=first_field=top", "-c:v", "mpeg2video", "-q:v", "2"),
            *("-flags", "+ilme+ildct"),
        )

    def woven_quietly(self) -> Path:
        """Woven fields in an MP4 that doesn't say they are (MPEG-4 Part 2 coded as frames):
        idet has to tell."""
        return self._make(
            "Broadcast 2001.mp4",
            *_picture("50", size="320x120"),
            *("-vf", "weave=first_field=top", "-c:v", "mpeg4", "-q:v", "2"),
        )

    def program_stream(self) -> Path:
        """An MPEG program stream (.mpg), which can't hold HEVC or AV1."""
        return self._make(
            "Wedding 2001.mpg",
            *_picture("25"),
            *_tone(440),
            *("-c:v", "mpeg2video", "-q:v", "2", "-c:a", "mp2"),
        )

    def two_views(self) -> Path:
        """An MKV with two pictures (angles), neither a cover."""
        return self._make(
            "Stage 2012.mkv",
            *_picture("25"),
            *_picture("25"),
            *("-map", "0:v", "-map", "1:v", "-c:v", "mpeg4", "-q:v", "2"),
        )

    def shared_chapter_id(self) -> Path:
        """An MKV two of whose three chapters share an ID, as some programs write them: ffmpeg
        reads the third over the first, so it lists two, out of the order they play."""
        path = self._folder / "Recital 2016.mkv"
        if not path.exists():
            meta = self._folder / "three chapters.txt"
            meta.write_text(THREE_CHAPTERS, encoding="utf-8")
            whole = self._make(
                "Recital 2016 as made.mkv",
                *_picture("25"),
                *("-i", str(meta), "-map", "0:v", "-map_chapters", "1"),
                *("-c:v", "mpeg4", "-q:v", "2"),
            )
            made = whole.read_bytes()
            first, third = made.index(_CHAPTER_ID + b"\x01"), made.index(_CHAPTER_ID + b"\x03")
            at = third + len(_CHAPTER_ID)
            path.write_bytes(made[:at] + made[first + len(_CHAPTER_ID) :][:1] + made[at + 1 :])
        return path

    def covered(self) -> Path:
        """An MKV with a cover picture inside."""
        cover = self._make("cover.png", *_picture("1"), "-frames:v", "1")
        return self._make(
            "Recital 2019.mkv",
            *("-i", str(self.phone()), "-map", "0", "-c", "copy"),
            *("-attach", str(cover), "-metadata:s:t:0", "mimetype=image/png"),
            *("-metadata:s:t:0", "filename=cover.png"),
        )

    def misnamed(self) -> Path:
        """An MP4 whose name says it's an MKV."""
        return self._make(
            "Lecture 2014.mkv", *("-i", str(self.holiday()), "-c", "copy", "-f", "mp4")
        )

    def quiet_subtitles(self) -> Path:
        """An MP4 whose subtitles (Spanish) are off, so nothing shows them unless they're chosen,
        as many programs write them. ffmpeg only writes them on: their mark is taken off after."""
        path = self._folder / "Interview 2020.mp4"
        if not path.exists():
            srt, _, _, _ = self._sidecars()
            made = bytearray(
                self._make(
                    "Interview 2020 as made.mp4",
                    *_picture("25"),
                    *_tone(440),
                    *("-i", str(srt), "-map", "0:v", "-map", "1:a", "-map", "2:s"),
                    *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "aac", "-c:s", "mov_text"),
                    *("-metadata:s:a:0", "language=eng", "-metadata:s:s:0", "language=spa"),
                ).read_bytes()
            )
            header = made.rindex(b"tkhd", 0, made.rindex(b"sbtl"))  # the subtitles' own
            made[header + 7] &= ~1  # the last of its flags' three bytes: "track enabled"
            path.write_bytes(made)
        return path

    def chapters_together(self) -> Path:
        """An MP4 with Nero's chapters only (a list of starts and titles, as some programs write
        them), the last two starting together. ffmpeg writes QuickTime's beside them, as a track:
        it and what points to it are struck out."""
        path = self._folder / "Play 2018.mp4"
        if not path.exists():
            meta = self._folder / "three chapters.txt"
            meta.write_text(THREE_CHAPTERS, encoding="utf-8")
            made = bytearray(
                self._make(
                    "Play 2018 as made.mp4",
                    *_picture("25"),
                    *_tone(440),
                    *("-i", str(meta), "-map", "0:v", "-map", "1:a", "-map_chapters", "2"),
                    *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "aac"),
                ).read_bytes()
            )
            moov = made.rindex(b"moov")
            track = made.rindex(b"trak", 0, made.rindex(b"hdlr" + bytes(8) + b"text"))
            made[track : track + 4] = b"free"
            made[moov:] = made[moov:].replace(b"tref", b"free")
            two, three = (made.rindex(title) - 9 for title in (b"\x03Two", b"\x05Three"))
            made[three + 1 : three + 9] = made[two + 1 : two + 9]  # each start is 8 bytes
            path.write_bytes(made)
        return path

    def short_commentary(self) -> Path:
        """An MP4 whose second sound (PCM) ends halfway: nothing of it is in the last second."""
        return self._make(
            "Documentary 2013.mp4",
            *_picture("25"),
            *_tone(440),
            *_tone(550, seconds=3),
            *("-map", "0:v", "-map", "1:a", "-map", "2:a"),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a:0", "aac", "-c:a:1", "pcm_s24le"),
        )

    def cinema(self) -> Path:
        """An MP4 with Dolby TrueHD sound, which ffmpeg writes into one only when it's pressed."""
        return self._make(
            "Premiere 2015.mp4",
            *_picture("25"),
            *_tone(440),
            *("-c:v", "mpeg4", "-q:v", "2", "-g", "12", "-c:a", "truehd", "-strict", "-2"),
        )

    def small_hevc(self, made: Path) -> Path:
        """A video already HEVC at a small bit rate: `made` remuxed under another name."""
        return self._make("Lecture 2023.mkv", "-i", str(made), "-map", "0", "-c", "copy")

    def _sidecars(self) -> tuple[Path, Path, Path, Path]:
        srt, ass = self._folder / "subs.srt", self._folder / "subs.ass"
        meta, font = self._folder / "meta.txt", self._folder / "Made Up Sans.ttf"
        if not font.exists():
            srt.write_text(SRT, encoding="utf-8")
            ass.write_text(ASS, encoding="utf-8")
            meta.write_text(METADATA, encoding="utf-8")
            font.write_bytes(bytes(range(256)) * 8)
        return srt, ass, meta, font

    def _make(self, name: str, *options: str) -> Path:
        path = self._folder / name
        if not path.exists():
            command = [*self._programs.ffmpeg, "-nostdin", "-v", "error", "-y", *options]
            subprocess.run([*command, str(path)], check=True, timeout=120, capture_output=True)
        return path


def _picture(rate: str, *, seconds: int = SECONDS, size: str = "320x180") -> tuple[str, ...]:
    """lavfi's test picture, drawn twice as big and brought down: drawn at its size, its lines a
    pixel apart fool idet into calling it interlaced (144 frames of 150 at 25 a second)."""
    width, height = (int(side) for side in size.split("x"))
    drawn = f"testsrc2=size={width * 2}x{height * 2}:rate={rate}:duration={seconds}"
    return ("-f", "lavfi", "-i", f"{drawn},scale={width}:{height}")


def _tone(frequency: int, *, seconds: int = SECONDS) -> tuple[str, ...]:
    source = f"sine=frequency={frequency}:sample_rate=48000:duration={seconds}"
    return ("-f", "lavfi", "-i", source)
