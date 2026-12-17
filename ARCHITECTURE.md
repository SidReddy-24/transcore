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
    F -->|One process per selected service| G[FFmpeg SPTS pipeline]
    H[Input MPTS over IP] -->|UDP multicast| G
    G --> I[Select video/audio within input program ID]
    I --> J[Decode H.264]
    J --> K[Scale / deinterlace / frame-rate conversion]
    K --> L[Encode MPEG-2 per selected service]
    L --> M[Build one-program MPEG-2 transport stream]
    M -->|Unique UDP port per service| N[Public distribution network]
    F -->|Progress, state, restarts, logs| D
    D --> C
```

## Operator workflow

1. Launch the packaged Windows app. It opens in a native window. The local Flask service runs behind that window; the operator does not need to open a browser.
2. Enter the source MPTS URL and the output multicast IP with a starting UDP port. TransCore assigns a unique free UDP port to each selected service, using consecutive ports when available.
3. Choose the input and output Ethernet IPv4 interfaces independently, or leave either set to **Automatic** for Windows routing. The input selection binds FFmpeg when it joins the source multicast group; the output selection binds the interface used to send the output multicast.
4. Select **Find programs**. `ffprobe` listens to the source and returns services that contain video. The app proposes the service name and source program ID.
5. Select the services to convert. For each one, choose its output service ID, SD or HD profile, CBR or VBR, and target bitrate.
6. TransCore writes each service with its own output UDP URL and starts one FFmpeg process per service.
7. Each process selects video and audio within that input program ID, decodes and transforms its video, encodes MPEG-2, and writes a one-program MPEG-TS output.
8. The dashboard displays each service's output URL and process state. Editing a service restarts only that service's process.

## Runtime components

| Component | Responsibility |
| --- | --- |
| Native window | Hosts the dashboard using Windows WebView2 Runtime. |
| Flask API | Probes inputs, validates settings, persists `channels.yaml`, and exposes start/stop/edit/status endpoints. It binds to localhost by default. |
| ffprobe | Reads MPEG-TS program metadata and stream indexes before selection. |
| Supervisor | Maintains one worker per service/output port, controls process restart and health state, and maintains logs. Older saved channels that share an MPTS output URL are migrated to distinct UDP ports on startup. |
| FFmpeg | Runs one encode/mux process per service and writes one SPTS to its assigned output URL. |
| FFmpeg progress pipe | Feeds per-service progress and bitrate to the dashboard. |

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

## Customer account and license workflow

```mermaid
sequenceDiagram
    participant Operator
    participant App as TransCore native Windows app
    participant Browser
    participant Portal as Vercel portal
    participant DB as PostgreSQL on Neon
    participant Admin as TransCore admin
    Operator->>App: Launch the EXE
    App-->>Operator: Show locked activation screen and Computer ID
    Operator->>App: Click Login and get activation key
    App->>Browser: Open portal /activate with Computer ID
    Operator->>Browser: Register or log in; verify email
    Browser->>Portal: Request activation key for Computer ID
    Portal->>DB: Check approval and trial expiry
    alt Pending, denied, revoked, or expired
        Portal-->>Browser: Explain why a key cannot be issued
    else Approved and active
        Portal->>Portal: Sign key for this Computer ID and expiry
        Portal-->>Browser: Display copyable activation key
        Operator->>App: Paste key and click Activate
        App->>App: Verify signature, product, Computer ID, and expiry
        App->>App: Save key locally and unlock controls
        App-->>Operator: Start using TransCore
    end
    Admin->>Portal: Approve, deny, revoke; set trial duration
    Portal->>DB: Save customer entitlement and expiry
```

The portal is a separate Next.js app under `portal/`. It uses Better Auth for email/password and verification, PostgreSQL for users and entitlements, and a Resend sender for verification and password reset. Put its directory in a Vercel project, use Neon through the Vercel Marketplace, apply `portal/migrations` with `npm run db:migrate`, and add `portal_url.txt` beside the licensed Windows executable. Configure the `TRANSCORE_PORTAL_URL` GitHub repository variable before producing the customer artifact. The private Ed25519 signing key belongs in Vercel only; the Windows app includes its public key.

New accounts remain pending until the configured admin email approves them and assigns a trial term. The app itself stays native: it opens the system browser only when the operator asks for a key, then the operator copies the signed key from the website and pastes it into the app. The app verifies and saves that machine-bound key locally. It does not automatically sign in, pair devices, or poll the portal. An issued key works until its signed expiry; revoking an account prevents new keys but does not invalidate a key already issued.

The laptop does not need Python. It does need WebView2 Runtime; the package includes a helper installer for machines where it is absent. The GitHub Actions artifact is separate from source files in the repository.

## Resource and capacity notes

- Video transcoding currently uses FFmpeg's software `mpeg2video` encoder. It does not automatically use an NVIDIA GPU. CPU load depends on source resolution, frame rate, deinterlacing, scaling, and number of selected programs.
- Each output video encoder is capped at one FFmpeg thread by default to avoid one service spawning a full set of worker threads. This can reduce throughput; measure real-time speed on the target hardware.
- Each service currently uses its own FFmpeg process and output socket. This supports independent SPTS receivers, but repeats input demuxing and increases CPU and socket load compared with one shared MPTS muxer.
- A channel mix is supported only after measuring the target Windows laptop or server. Check that FFmpeg speed remains at or above `1.0x`, and monitor CPU, memory and temperature. The 40–50 service target needs a representative load benchmark before quoting capacity.
- Each SPTS output has its own packet rate based on that service's video and audio rates plus transport overhead.
- Input probing can fail if the stream is encrypted, the multicast route/interface is wrong, the service table is missing, or the firewall blocks UDP reception.
