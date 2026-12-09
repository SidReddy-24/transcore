# TransCore system architecture

## End-to-end workflow

```mermaid
flowchart LR
    A[Operator] -->|Launch TransCore.exe| B[Native Windows window]
    B -->|Embedded Edge WebView2| C[TransCore dashboard]
    C <-->|Local HTTP API<br/>127.0.0.1:8080| D[Flask control service]
    C -->|Input URL + Find programs| D
    D -->|Probe transport stream| E[ffprobe]
    E -->|Programs, names, PIDs, codecs| D
    D -->|Program list| C
    C -->|Selected services + per-service profile| D
    D --> F[Supervisor]
    F -->|One process per input/output pair| G[FFmpeg MPTS pipeline]
    H[Input MPTS over IP] -->|UDP / SRT / supported URL| G
    G --> I[Select video/audio streams per service]
    I --> J[Decode H.264]
    J --> K[Scale / deinterlace / frame-rate conversion]
    K --> L[Encode MPEG-2 per selected service]
    L --> M[Build program tables and multiplex services]
    M -->|One UDP output URL| N[Public distribution network]
    F -->|Progress, state, restarts, logs| D
    D --> C
```

## Operator workflow

1. Launch the packaged Windows app. It opens in a native window. The local Flask service runs behind that window; the operator does not need to open a browser.
2. Enter the source transport stream URL and the destination URL for the combined MPEG-2 MPTS.
3. Choose the input and output Ethernet IPv4 interfaces independently, or leave either set to **Automatic** for Windows routing. The input selection binds FFmpeg when it joins the source multicast group; the output selection binds the interface used to send the output multicast.
4. Select **Find programs**. `ffprobe` listens to the source and returns services that contain video. The app proposes the service name and source program ID.
5. Select the services to convert. For each one, choose its output service ID, SD or HD profile, CBR or VBR, and target bitrate.
6. TransCore writes the selected service configuration and starts one FFmpeg process for that source/destination pair.
7. The process maps the selected source PIDs, decodes and transforms each video, encodes MPEG-2, and writes a single MPEG-TS output with a separate program table entry for each selected service.
8. The dashboard displays per-service settings and the shared output process state. Editing a service or changing the selected set restarts the shared process briefly to apply a consistent output program table.

## Runtime components

| Component | Responsibility |
| --- | --- |
| Native window | Hosts the dashboard using Windows WebView2 Runtime. |
| Flask API | Probes inputs, validates settings, persists `channels.yaml`, and exposes start/stop/edit/status endpoints. It binds to localhost by default. |
| ffprobe | Reads MPEG-TS program metadata and stream indexes before selection. |
| Supervisor | Groups selected services by input and output, controls process restart and health state, and maintains logs. |
| FFmpeg | Runs one coordinated encode/mux process per MPTS destination. It writes all selected services into one output stream. |
| FFmpeg progress pipe | Feeds progress and aggregate MPTS bitrate to the dashboard. |

## Windows build and delivery

```mermaid
flowchart LR
    A[Source on GitHub main] -->|push| B[GitHub Actions Windows runner]
    B --> C[Install Python build dependencies]
    C --> D[PyInstaller desktop app bundle]
    B --> E[Download FFmpeg + ffprobe]
    B --> F[Download WebView2 bootstrapper]
    D --> G[Assemble TransCore folder]
    E --> G
    F --> G
    G --> H[Upload TransCore-windows artifact]
    H --> I[Download ZIP and extract on Windows laptop]
```

The laptop does not need Python. It does need WebView2 Runtime; the package includes a helper installer for machines where it is absent. The GitHub Actions artifact is separate from source files in the repository.

## Resource and capacity notes

- Video transcoding currently uses FFmpeg's software `mpeg2video` encoder. It does not automatically use an NVIDIA GPU. CPU load depends on source resolution, frame rate, deinterlacing, scaling, and number of selected programs.
- Each output video encoder is capped at one FFmpeg thread by default to avoid one service spawning a full set of worker threads. This can reduce throughput; measure real-time speed on the target hardware.
- One FFmpeg process per input/output group reduces duplicate input handling and gives FFmpeg one muxer to build a valid MPTS. It does not make many simultaneous software encodes inexpensive.
- A channel mix is supported only after measuring the target Windows laptop or server. Check that FFmpeg speed remains at or above `1.0x`, and monitor CPU, memory and temperature. The 40–50 service target needs a representative load benchmark before quoting capacity.
- The first output packet rate for an all-CBR group is based on the sum of video and audio rates plus transport overhead. Mixed CBR/VBR groups do not force a single fixed mux rate.
- Input probing can fail if the stream is encrypted, the multicast route/interface is wrong, the service table is missing, or the firewall blocks UDP reception.
