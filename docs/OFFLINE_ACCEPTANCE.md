# Offline acceptance

Filmtool's ordinary project operations are local-first: project persistence, media registration, timeline editing, screenplay/storyboard data, subtitle editing, and FFmpeg rendering use local files and installed tools. AI assistance is disabled by default. The default inference endpoint is loopback; remote endpoints require explicit `allow_remote=True` and HTTPS. Filmtool does not download models automatically.

## Automated offline guard

Run:

```bash
pytest -q tests/test_offline_workflows.py
```

The test blocks Python socket connection APIs while creating/reopening a project, ingesting local media, editing the timeline, saving screenplay/storyboard data, persisting subtitles, checking recorded media checksums, and confirming that the default LLM client is disabled.

**Limit:** the CI test blocks Python process socket calls; it is not a physical network disconnection and does not constrain arbitrary child processes. Its FFmpeg subprocesses receive only local file paths.

## Manual no-network acceptance

For a stronger Linux test, run the installed desktop entry point inside a network namespace (where unprivileged network namespaces are permitted):

```bash
unshare --net --map-root-user sh -c 'filmtool-ui'
```

Then verify project creation, local media import, timeline editing, screenplay/storyboard save/reopen, subtitle import/export, and local rendering. Do not enable remote inference. For Windows/macOS, disable network interfaces or apply an outbound-deny firewall rule before launch.

Local model inference is only available when a compatible runtime and model are already installed locally. Filmtool does not fetch models or upload media automatically.
