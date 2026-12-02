# Video Tools MCP

[![tests](https://github.com/ZZtopBR/video-tools-mcp/actions/workflows/tests.yml/badge.svg)](https://github.com/ZZtopBR/video-tools-mcp/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

An MCP server that gives Claude the ability to process videos: transcribe with Whisper, cut reels with FFmpeg, remove the silences between phrases, and manage video files.

**New here? Read the [editing guide](docs/EDITING_GUIDE.md):** the whole method from a raw talking-head video to a captioned short, including captions in CapCut through VectCutAPI.

## Tools

| Tool | Description |
|------|-------------|
| `vt_transcribe` | Transcribe video audio using OpenAI Whisper; saves a timestamped `.md` and a `.srt` for captions |
| `vt_cut_reel` | Cut a segment from a video using FFmpeg (fast seek + re-encode or stream copy) |
| `vt_cut_silence` | Remove the silent gaps, measured on the sound; fast preview first, then full quality, plus a time map |
| `vt_rename` | Rename video + transcript following a configurable naming convention |
| `vt_info` | Get video metadata (duration, resolution, codec, fps, size) |
| `vt_list` | List all videos in the working directory with transcript/cut status |

## Prerequisites

- **Python 3.10+**
- **FFmpeg** installed and on PATH (or set `FFMPEG_PATH` env var)
- **Claude Desktop** or **Claude Code**

## Quick Start

Nothing to clone. With [uv](https://docs.astral.sh/uv/) installed, Claude starts the server straight from GitHub (see the config below).

Whisper is optional because it is large (it brings PyTorch). Cutting, info, list and rename work without it. To transcribe, use the `transcribe` extra:

```bash
pip install "video-tools-mcp[transcribe] @ git+https://github.com/ZZtopBR/video-tools-mcp"
```

Without transcription: `pip install git+https://github.com/ZZtopBR/video-tools-mcp`. Both give the `video-tools-mcp` command.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `VT_VIDEOS_DIR` | `~/videos` | Working directory for videos |
| `FFMPEG_PATH` | `ffmpeg` | Path to ffmpeg binary |
| `FFPROBE_PATH` | `ffprobe` | Path to ffprobe binary |
| `VT_PREFIX` | `VT` | Prefix for renamed files |

## Connect to Claude Desktop

```json
{
  "mcpServers": {
    "video-tools": {
      "command": "uvx",
      "args": ["--from", "video-tools-mcp[transcribe] @ git+https://github.com/ZZtopBR/video-tools-mcp", "video-tools-mcp"],
      "env": {
        "VT_VIDEOS_DIR": "/path/to/your/videos",
        "FFMPEG_PATH": "ffmpeg"
      }
    }
  }
}
```

## Workflow

1. **Transcribe** — `vt_transcribe` generates a timestamped `.md` and a `.srt` alongside the video
2. **Analyze** — Claude reads the transcript, identifies key segments, and a person approves them
3. **Cut** — `vt_cut_reel` extracts each segment as a separate file
4. **Tighten** — `vt_cut_silence` removes the pauses (send the preview first)
5. **Caption** — the `.srt` goes into CapCut through VectCutAPI
6. **Organize** — `vt_rename` applies consistent naming conventions

The details and the rules that held up are in the [editing guide](docs/EDITING_GUIDE.md).

Older setups that run `python /path/to/video-tools-mcp/src/server.py` keep working.

## Tests

The tests make short videos with FFmpeg, then check info, cut, silence removal, list, rename, and the transcript and `.srt` files (Whisper is faked):

```bash
pip install .
python -m unittest discover -s tests -v
```

They run on every push in GitHub Actions.

## License

MIT

*Built with [OpenAI Whisper](https://github.com/openai/whisper), [FFmpeg](https://ffmpeg.org), and [MCP](https://modelcontextprotocol.io) by Anthropic.*
