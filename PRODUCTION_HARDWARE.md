# TransCore production hardware and channel capacity

## Current capacity statement

TransCore has **not yet been benchmarked for a certified channel count on
Windows or on a customer's live feed**. Do not quote 50 or 70 channels as a
proven capacity until the 50-channel load and failover tests below pass on the
exact hardware and Windows/FFmpeg build being sold.

The current pipeline starts one FFmpeg process per service. It decodes H.264,
scales/deinterlaces video in software, and encodes MPEG-2 with the software
`mpeg2video` encoder using one encoder thread per service. It normalizes output
audio to stereo 48 kHz MP2. This CPU path is the main capacity limit today.

## The i7-12700K / 32 GB / RTX A4000 system

This is a good **test candidate** because it is already available in the
customer comparison. The i7-12700K has 8 Performance cores plus 4 Efficient
cores (12 cores, 20 threads), and includes UHD 770 graphics and Intel Quick
Sync. The RTX A4000 has 16 GB ECC memory and supports H.264 hardware decoding.
However, the current TransCore FFmpeg command uses neither Quick Sync nor
NVDEC/NVENC, so neither GPU currently removes work from the CPU. NVIDIA lists
NVENC encoding for H.264, HEVC and AV1; it does not list MPEG-2 video encoding.
Intel's 12th-generation media table lists MPEG-2 hardware encoding, and FFmpeg
has an `mpeg2_qsv` encoder, but TransCore must be changed and tested to use it.

**Recommendation:** benchmark TransCore on this machine before buying anything.
Do not treat another vendor's result of 70 services on the same specification
as TransCore capacity; their encoder path may use different hardware or code.
Do not buy an RTX A4000 specifically for TransCore's current software encoder.

## 50-SD network and system baseline

The default SD target is 3,500 kbps video plus 192 kbps MP2 audio. At the
current 9% transport overhead allowance, that is approximately **4.0 Mbps per
service**, or **201 Mbps for 50 CBR services**. At 4,000 kbps video plus audio,
the estimate is approximately **229 Mbps for 50 services**. These figures cover
TransCore's generated outputs; confirm the customer's actual MPTS input rate
and leave room for bursts and other network traffic.

| Component | Evaluation starting point | Production guidance |
| --- | --- | --- |
| CPU | Existing i7-12700K, non-F model | Benchmark first; keep the same proven CPU class on both HA nodes. The software encoder is CPU-bound today. |
| Memory | 32 GB | 64 GB recommended for OS, 50 FFmpeg processes and headroom. The corrected 32,768-packet UDP FIFO is about 5.9 MiB per process, about 300 MiB across 50 inputs. |
| Graphics | Existing RTX A4000 may remain for the test | Not needed by the current TransCore path. Investigate Intel Quick Sync MPEG-2 encoding as a separate optimization before purchasing a GPU. |
| Network | Two independent 1 GbE ports | One for input multicast and one for output multicast; confirm actual input MPTS rate and switch/multicast configuration. The estimated 50-SD output load is under 250 Mbps. |
| Storage | SSD | 1 TB NVMe is a sensible system/log/config drive; live outputs are sent over UDP, not recorded locally. |
| OS | Windows 11 Pro | Use an actively supported Windows edition. Windows 10 support ended on 14 October 2025. |
| Resilience | UPS and adequate cooling | Each node must be able to carry the entire service set by itself. |

For a primary/standby deployment, plan for **two complete servers**, each able to
run all 50 services. The standby is not a half-capacity second half of the
system; it must take over the full load after a node failure.

## Acceptance benchmark before quoting capacity

Run the exact customer stream, bitrate profiles, audio formats, network cards,
and Windows build on the proposed server. Increase load in steps (for example
10, 20, 30, 40, then 50 services), then run the full target for at least 72
hours. Record:

- Every FFmpeg process stays at or above 1.0x real-time speed, without restart
  loops or sustained stalls.
- CPU has operating headroom rather than staying pinned; RAM and temperatures
  remain stable for the full soak.
- Output probes show the expected MPEG-2 video, MP2 audio, one selected service
  per SPTS, and matching audio/video service identities.
- No continuing input UDP overrun, corrupt PES, or audio continuity problems.
- Pulling the active node causes the standby to take the full set on air within
  the agreed recovery time; failback does not create duplicate multicast
  senders.

If the software-encoder build misses 50 channels, evaluate a QSV MPEG-2 encoder
path on the i7-12700K system and repeat the same benchmark before changing the
hardware recommendation. The current build does not claim a 50-channel maximum
or minimum hardware configuration.

## Hardware references

- [Intel Core i7-12700K specifications](https://www.intel.com/content/www/us/en/products/sku/134594/intel-core-i712700k-processor-25m-cache-up-to-5-00-ghz/specifications.html)
- [Intel media capabilities for 12th-generation processors](https://www.intel.com/content/www/us/en/docs/onevpl/developer-reference-media-intel-hardware/1-1/overview.html)
- [FFmpeg MPEG-2 Quick Sync encoder](https://ffmpeg.org/doxygen/7.0/qsvenc__mpeg2_8c.html)
- [NVIDIA Video Codec SDK encode/decode capabilities](https://developer.nvidia.com/video-codec-sdk)
- [NVIDIA RTX A4000 specifications](https://www.nvidia.com/en-us/products/workstations/rtx-a4000/)
- [Microsoft Windows 10 support lifecycle](https://support.microsoft.com/en-us/windows/deployment/updates-lifecycle/windows-10-support-has-ended-on-october-14-2025)
