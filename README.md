# SumoServe

SumoServe runs the AI model behind Sumo's assistant on your own computer: a PC with an NVIDIA, AMD Radeon or Intel Arc graphics card, or a Mac
with an Apple chip (AMD, Intel and Mac: beta). Your chats are answered on your computer. SumoServe has no account and no tracking, and it sends
nothing about you anywhere.

Made by [Amplified Architect](https://amplifiedarchitect.com/sumo/serve).

## Installation

### Windows

1. Download **`SumoServe-Setup-<version>.exe`** from [Releases](../../releases/latest). It's the only file you need.
2. Run it. The setup downloads the engine for your graphics card (about 0.5 GB) automatically.
3. Select a model. SumoServe downloads it from Hugging Face and prepares it. This is required once per model.

### Mac (beta)

1. Download **`SumoServe-<version>-arm64.dmg`** from [Releases](../../releases/latest). It's signed, and checked by Apple.
2. Open it, and drag SumoServe to Applications. Start it from there. Its icon is in the menu bar.
3. Select a model. SumoServe downloads it from Hugging Face and prepares it. This is required once per model.

SumoServe updates itself. To remove it, quit it from the menu bar and move it to the Trash. Models and settings are in
`~/Library/Application Support/SumoServe`.

### Linux (Ubuntu, Debian)

```sh
curl -fsSL https://amplifiedarchitect.com/sumo/linux/sumo-archive-keyring.gpg \
  | sudo tee /usr/share/keyrings/sumo-archive-keyring.gpg > /dev/null
sudo curl -fsSL -o /etc/apt/sources.list.d/sumo.sources https://amplifiedarchitect.com/sumo/linux/sumo.sources
sudo apt update && sudo apt install sumoserve
```

Open SumoServe from the menu, or run `sumoserve`. Updates come through apt. The package is also in
[Releases](../../releases/latest): `sudo apt install ./SumoServe-<version>-amd64.deb`.

On a server without a desktop, run it as a service that starts with the machine:

```sh
systemctl --user enable --now sumoserve
sudo loginctl enable-linger $USER
```

Its page is at `http://127.0.0.1:8790` on the server. To open it from your own computer, run
`ssh -L 8790:127.0.0.1:8790 you@your-server` there and go to the same address.

### System requirements

- PC: Windows 10 or 11, 64-bit; or Ubuntu 22.04, Debian 12 or newer, 64-bit, with NVIDIA's driver 580 or newer. An NVIDIA graphics card
  from the GeForce GTX 10 series or newer, with at least 8 GB of graphics memory
- The Tesla V100 works too (beta). NVIDIA's driver 580 is the last one for the V100 and the GTX 10 series: on Linux install 580, not a newer
  one; on Windows the V100 needs [582.99](https://us.download.nvidia.com/tesla/582.99/582.99-data-center-tesla-desktop-win10-win11-64bit-dch-international.exe)
- Intel Arc B-series cards work too (beta): B580, B570, B50, B60, B65 and B70, with Intel's newest graphics driver. On Linux that is
  `libze-intel-gpu1` and `intel-opencl-icd`, and your user in the `render` group. They run the Qwen4 models
- AMD Radeon cards with at least 8 GB work too (beta): RX 6600 to 6950 XT, RX 7600 to 7900 and RX 9060 XT to 9070, with AMD's newest
  graphics driver. On Linux the kernel's own driver is enough: install SumoServe, then `sudo apt install sumoserve-radeon`, with your user
  in the `render` and `video` groups. They run the Qwen4 models
- Mac: an Apple chip (M1 or newer) and macOS 15 or newer
- at least 16 GB of memory
- disk space for the model you select (the list in SumoServe shows each model's size)

## Models

SumoServe does not include a model: you select one, and it downloads from its publisher's page on Hugging Face.
Every model in the list has been tested on SumoServe, except the ones marked Beta. Every one can read pictures and use tools. The current list is
on [the SumoServe page](https://amplifiedarchitect.com/sumo/serve) and in
[`sumorun/app/sumorun/catalog.json`](sumorun/app/sumorun/catalog.json).

## Downloads

| File | Source | Verification |
|---|---|---|
| The setup, about 26 MB | this repository's [Releases](../../releases/latest) | you can compare its SHA-256 with the release notes |
| The Mac app, about 53 MB, with its engine in it | this repository's [Releases](../../releases/latest) | Apple's check of our signature; its SHA-256 is in the release notes |
| The Linux package, 1.3 GB, with all three engines in it | apt, or this repository's [Releases](../../releases/latest) | apt checks its signature; its SHA-256 is in the release notes |
| One engine archive for your card, 0.5 to 0.6 GB | [SumoComponents](https://github.com/amplifiedarchitect/SumoComponents/releases), through `amplifiedarchitect.com/sumo/serve/download/` | its SHA-256, written into the setup: a file that doesn't match is refused |
| The model's files | the model's page on Hugging Face | the SHA-256 of every file |

There are four engine archives: one for NVIDIA cards from the RTX 20 and GTX 16 series on (CUDA 13), one for older NVIDIA
cards (CUDA 12), one for Intel Arc B-series cards, and one for AMD Radeon cards. The setup selects the right one for your card.

**Archive contents:** each release's notes list every file in it, with its size, its SHA-256 and where it
comes from. In short:

- **NVIDIA's libraries** (cuBLAS, and for older cards the CUDA runtime): NVIDIA's own files, unchanged. The notes give
  the version and link to NVIDIA's own download, so you can compare the bytes yourself.
- **Intel's libraries** (the runtime of Intel's compiler): Intel's own files, unchanged.
- **AMD's libraries** (the HIP runtime, rocBLAS and hipBLASLt from AMD's ROCm): AMD's own files, unchanged.
- **SumoServe's engine programs** (`sumoserve-engine*.exe`): built from this repository's [`engine/`](engine/) folder, and
  [`engine-intel/`](engine-intel/) for Intel cards and [`engine-amd/`](engine-amd/) for AMD cards.

## Network access

- **Its page and API** are at `http://127.0.0.1:8790`, which only this PC can reach. The setting "Who can connect >
  Devices on my network" opens it to your network, and it requires an API key first.
- **The internet**, only when:
  - you download a model (Hugging Face);
  - a request asks it to read a picture from a web address;
  - you add a tool server (MCP) to its settings;
  - it checks for updates and new models, about once an hour (amplifiedarchitect.com). The request holds SumoServe's version
    number and nothing about you or your PC. A new SumoServe downloads (GitHub) only when you click Download; a newer
    server part or engine for the model you use downloads (GitHub) in the background. Turn "Check for updates" off in
    Advanced settings and none of it happens by itself: "Check now" in the About tab looks once, and only what you click
    downloads.
- **Nothing else.** It sends no usage data and requires no account.

## API

Sumo's assistant talks to SumoServe, and any other app that speaks one of these APIs can too:

- the OpenAI API: `POST /v1/chat/completions`
- the Anthropic API: `POST /v1/messages`

Both are at `http://127.0.0.1:8790`.

## Building from source

The engine and the setup are built on Windows; the staging and packing scripts run in WSL (Ubuntu). Requirements:

- the CUDA 13 toolkit, plus NVIDIA's CUDA 12.9 archives for the older-card engine
- Intel's DPC++ compiler 2026.2 and `ocloc`, for the Intel engine (`engine_build.bat` names the packages)
- AMD's ROCm 10.2 Python packages, for the AMD engine (`linux_root.sh` names them)
- Visual Studio Build Tools 2026 with the C++ tools, plus the 14.44 (Visual Studio 2022) toolset for the CUDA 12 builds
- CMake and Ninja
- Python 3.12
- Inno Setup 7
- 7-Zip in WSL

The scripts expect the tools in `D:\sumo-serve-tools`. If your tools are in another location, change the paths at the top of each script.

1. Build the engines: `sumorun\scripts\engine_build.bat configure`, then `engine_build.bat build`. Do both again with
   `cuda12`, `fn` and `fn12` as the second word (`engine_build.bat build cuda12`), then run `engine_build.bat vision`
   and `engine_build.bat build intel`. For AMD: `engine_build.bat configure amd`, then `engine_build.bat build amd`.
2. Stage the app: `python3 sumorun/scripts/stage.py`
3. Make the setup's pictures: `python3 sumorun/installer/make_art.py`
4. Pack the engine archives: `python3 sumorun/scripts/engine_pack.py`
5. Build the setup: `sumorun\installer\build.cmd /DSumoTerms=<file> /DSumoRunTerms=<file>` (the two terms texts)
6. List the release's files: `python3 sumorun/scripts/release_files.py`

Your build won't match the released files byte for byte, because the compilers write build times into their output.

## License

SumoServe is **source-available, not open source.** Its own parts are under the PolyForm Shield License 1.0.0: you
may use SumoServe for anything, at home or at work, but not to build a product that competes with it. The
open-source code it is built on is under the MIT license. NVIDIA's libraries are under NVIDIA's CUDA license, Intel's under Intel's, AMD's under AMD's. The details are in
[`LICENSE.md`](LICENSE.md).
