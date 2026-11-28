"""Convert TTS mp3 output to the format Asterisk plays natively: 8 kHz, mono, 16-bit wav."""
import shutil
import subprocess


class AudioError(Exception):
    pass


def build_command(src, dst):
    """Return the argv list for the first available converter (ffmpeg, then sox)."""
    if shutil.which("ffmpeg"):
        return ["ffmpeg", "-y", "-loglevel", "error", "-i", src,
                "-ar", "8000", "-ac", "1", "-acodec", "pcm_s16le", dst]
    if shutil.which("sox"):
        return ["sox", src, "-r", "8000", "-c", "1", "-b", "16", dst]
    raise AudioError("neither ffmpeg nor sox is installed")


def to_asterisk_wav(src, dst, timeout=30):
    cmd = build_command(src, dst)
    try:
        subprocess.run(cmd, check=True, timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as e:
        raise AudioError("conversion failed: %s" % e.stderr.decode("utf-8", "replace")[:200])
    except subprocess.TimeoutExpired:
        raise AudioError("conversion timed out")
    return dst
