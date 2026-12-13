# Device sync over Matrix

Folder Clear can exchange files and activity with another device through a
Matrix room. The implementation uses the Matrix client-server API directly
(`urllib`), so there is nothing extra to install.

## What "sync" means here

- **Activity feed**: notes such as "Shared folder /home/me/project" are sent to
  the room and appear on other connected devices.
- **File sharing**: selected files are uploaded to the Matrix media repository,
  announced with a `com.folderclear.file` event, downloaded by other devices,
  and verified with SHA-256 before being saved.
- **Live updates**: the app long-polls `/sync`, so events arrive as soon as the
  homeserver pushes them. There is no polling interval to tune and no simulated
  peer.

It is *not* a two-way folder mirror. There is no automatic overwrite, merge or
conflict resolution beyond "never overwrite a local file - add a number".
Folders are sent as a `.tar.gz` archive.

## Setup

1. Create a Matrix account (any homeserver).
2. Create a **private room without encryption** and join it from every device.
   E2EE is not supported - encrypted rooms would silently fail, so use a plain
   room.
3. Get an access token:
   - Element: Settings -> Help & About -> Access token (expand "Advanced").
   - Or `POST /_matrix/client/v3/login` with your credentials.
4. In Folder Clear: Menu -> Tools -> Device Sync.
5. Fill in:
   - Homeserver: `https://matrix.example.org`
   - Access token
   - Room: `!abcdef:matrix.example.org` or `#my-room:matrix.example.org`
6. Press **Connect**. The status line shows the connected user and device.
7. Select files in the main window and press **Send Selected Files**, or
   **Share This Folder** to send an activity note.

The token, room and sync position are stored in
`~/.config/folder-clear/matrix.json` with permissions `600`. The token is never
logged.

## Receiving

Incoming files are saved to the download folder (default
`~/Downloads/FolderClearSync`, configurable). Name conflicts get ` (2)`,
` (3)` suffixes. A file whose SHA-256 does not match the announced digest is
discarded. Your own uploads coming back through the room are ignored by
matching the sending device ID.

## Event format

```json
{
  "type": "com.folderclear.file",
  "content": {
    "filename": "report.pdf",
    "size": 123456,
    "sha256": "…",
    "mxc": "mxc://server/mediaid",
    "sender": "@user:server",
    "device_id": "ABCDEFGHIJ",
    "ts": 1780000000
  }
}
```

```json
{
  "type": "com.folderclear.activity",
  "content": {
    "action": "Shared folder",
    "path": "/home/me/project",
    "sender": "@user:server",
    "device_id": "ABCDEFGHIJ",
    "ts": 1780000000
  }
}
```

## Honest limitations

| Limitation | Why |
| --- | --- |
| No end-to-end encryption | Requires a crypto implementation; this app has none. Use a private unencrypted room. |
| Latency depends on the server | Long-polling delivers events as fast as the homeserver does. The UI is instant, the network is not. "Faster than light" is not possible - no fake speed claims. |
| Media size limits | Most homeservers cap uploads (often 50 MB). |
| Files are in memory during upload/download | Matrix media is small by nature; multi-GB transfers need a streaming implementation. |
| No automatic folder mirror | Conflict resolution and partial transfers are complex and dangerous; this version shares files explicitly. |
| Room must be joined | The app does not auto-join rooms. Join from your Matrix client first. |
| Experimental | The transport code is unit-tested at the pure level but must be validated against your homeserver. |

## Troubleshooting

- **401 / M_UNKNOWN_TOKEN**: the token expired; generate a new one.
- **M_FORBIDDEN**: you are not in the room, or the room requires encryption.
- **Sync error, retrying**: network or homeserver issue; the service retries
  every 5 seconds until you disconnect.
- **Nothing arrives**: check that both devices use the same room ID and that
  the other device is connected (the sync token is per device config).
- **Upload failed**: file too large for the server or the media endpoint is
  blocked.

## Privacy

Matrix stores your messages and media on your homeserver. Folder Clear sends
only what you explicitly share. The access token gives full account access -
treat it like a password and revoke it when done (Element: Sessions -> sign out
of that device).
