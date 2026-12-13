# Security policy

## Supported versions

The latest release on the `main` branch receives fixes.

## Reporting a vulnerability

Please **do not open a public issue** for anything that could destroy data,
execute commands or leak credentials. Instead:

1. Use GitHub's private vulnerability reporting on the repository
   (Security -> Report a vulnerability), or
2. Contact the maintainer through the GitHub profile
   [@Ahmedbakr78](https://github.com/Ahmedbakr78) if private reporting is not
   available.

Include a description, affected version, reproduction steps and impact. You
will get an acknowledgement as soon as possible, and a fix or mitigation will
be discussed with you.

## Scope

In scope:

- path traversal or symlink tricks in deletion/extraction
- bypassing protected paths, the confirmation gates or Dry Run
- command injection through file names, paths or Matrix content
- leaking the Matrix access token or other credentials
- arbitrary code execution through archive contents or previews

Out of scope by design:

- deleting system files after you confirm and authenticate with `pkexec`
- the absence of end-to-end encryption in Matrix sync (documented)
- running the app as root (not supported)
- social engineering

## Security model

The app runs as your user. Privileged actions are individual `pkexec`
invocations. User data is deleted as your user. Archive extraction rejects
path traversal and special files. Matrix downloads are SHA-256 verified and
stored with `600` permissions for the token file.

See [docs/SAFETY.md](docs/SAFETY.md) for the full model.
